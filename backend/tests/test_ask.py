import pytest

from app.services import llm
from tests.conftest import upload


@pytest.fixture(scope="module")
def doc_id(client):
    return upload(
        client,
        "warranty.txt",
        "The warranty on the X200 vacuum cleaner lasts for three years.",
    ).json()["id"]


def test_ask_sends_retrieved_text_to_the_model(client, doc_id, monkeypatch):
    seen = {}

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        seen["prompt"] = prompt
        return "Three years [1]."

    monkeypatch.setattr(llm, "generate", fake_generate)

    response = client.post(
        "/query/ask",
        json={"question": "How long is the X200 warranty?", "document_id": doc_id},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["answer"] == "Three years [1]."
    assert body["sources"][0]["filename"] == "warranty.txt"
    assert "lasts for three years" in seen["prompt"]
    assert "How long is the X200 warranty?" in seen["prompt"]


def test_ask_without_matches_skips_the_model(client, monkeypatch):
    async def must_not_run(prompt, system=llm.SYSTEM_PROMPT):
        raise AssertionError("model was called with no context")

    monkeypatch.setattr(llm, "generate", must_not_run)

    response = client.post(
        "/query/ask", json={"question": "anything", "document_id": 999999}
    )

    assert response.status_code == 200
    assert response.json()["sources"] == []
    assert "could not find" in response.json()["answer"]


def test_ask_reports_unreachable_model_as_503(client, doc_id, monkeypatch):
    async def down(prompt, system=llm.SYSTEM_PROMPT):
        raise llm.LLMError("Could not reach Ollama")

    monkeypatch.setattr(llm, "generate", down)

    response = client.post(
        "/query/ask", json={"question": "warranty?", "document_id": doc_id}
    )

    assert response.status_code == 503
    assert "Ollama" in response.json()["detail"]


def test_prompt_labels_passages_with_their_file():
    prompt = llm.build_prompt("Why?", [("a.txt", "first text"), ("b.pdf", "second text")])
    assert "--- From a.txt ---\nfirst text" in prompt
    assert "--- From b.pdf ---\nsecond text" in prompt
    assert prompt.endswith("Question: Why?")


def test_prompt_names_the_answer_language():
    prompt = llm.build_prompt("Wie lange?", [("a.txt", "It takes 45 minutes.")], answer_language="de")
    assert prompt.endswith("Answer in German.")
    assert llm.build_prompt("x", [("a", "b")], answer_language="unknown").endswith("Question: x")


def _capture_prompt(monkeypatch):
    seen = {}

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        seen["prompt"] = prompt
        return "ok"

    monkeypatch.setattr(llm, "generate", fake_generate)
    return seen


def test_short_document_is_sent_whole(client, monkeypatch):
    """A broad question about a short document must see all of it, not just top-k chunks."""
    text = " ".join(f"Fact number {i} is recorded here." for i in range(150))
    doc = upload(client, "short.txt", text).json()
    assert doc["chunk_count"] > 5  # more chunks than top-k would return

    seen = _capture_prompt(monkeypatch)
    client.post("/query/ask", json={"question": "What is this?", "document_id": doc["id"]})

    assert "Fact number 0 is" in seen["prompt"]
    assert "Fact number 149 is" in seen["prompt"]


def test_long_document_is_sent_as_top_chunks_only(client, monkeypatch):
    text = " ".join(f"Fact number {i} is recorded here." for i in range(900))
    doc = upload(client, "long-for-limit.txt", text).json()
    monkeypatch.setattr(llm.settings, "FULL_CONTEXT_CHARS", 100)

    seen = _capture_prompt(monkeypatch)
    client.post("/query/ask", json={"question": "What is this?", "document_id": doc["id"]})

    assert len(seen["prompt"]) < len(text)


def test_follow_up_question_is_resolved_before_searching(client, doc_id, monkeypatch):
    calls = []

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        calls.append((system, prompt))
        if system == llm.REWRITE_PROMPT:
            return "How long is the X200 vacuum cleaner warranty?"
        return "Three years."

    monkeypatch.setattr(llm, "generate", fake_generate)

    response = client.post(
        "/query/ask",
        json={
            "question": "How long is it?",
            "history": [
                {"role": "user", "text": "Does the X200 vacuum cleaner have a warranty?"},
                {"role": "assistant", "text": "Yes, it does."},
            ],
        },
    )

    assert response.status_code == 200
    rewrite, answer = calls
    assert rewrite[0] == llm.REWRITE_PROMPT
    assert "Does the X200 vacuum cleaner have a warranty?" in rewrite[1]
    # The rewritten question found the right document, and the model saw the conversation.
    assert "warranty.txt" in [s["filename"] for s in response.json()["sources"]]
    assert "Conversation so far:" in answer[1]
    assert "Question: How long is it?" in answer[1]


def test_no_history_means_no_rewrite_call(client, doc_id, monkeypatch):
    systems = []

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        systems.append(system)
        return "ok"

    monkeypatch.setattr(llm, "generate", fake_generate)
    client.post("/query/ask", json={"question": "warranty?", "document_id": doc_id})

    assert systems == [llm.SYSTEM_PROMPT]


def test_new_topic_survives_a_wrong_rewrite(client, doc_id, monkeypatch):
    """If the rewrite drags the old topic into an unrelated question, the
    question as asked must still find its own document."""
    upload(client, "recipe.txt", "Pancakes need flour, two eggs, milk and a pinch of salt.")

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        if system == llm.REWRITE_PROMPT:
            return "What does the X200 vacuum cleaner warranty say about pancakes?"
        return "ok"

    monkeypatch.setattr(llm, "generate", fake_generate)

    response = client.post(
        "/query/ask",
        json={
            "question": "What ingredients do pancakes need?",
            "history": [
                {"role": "user", "text": "How long is the X200 warranty?"},
                {"role": "assistant", "text": "Three years."},
            ],
        },
    )

    assert response.json()["sources"][0]["filename"] == "recipe.txt"


def test_question_is_also_searched_in_the_other_document_language(client, monkeypatch):
    """An English question must reach a German document by keyword too."""
    doc = upload(
        client,
        "pruefung.txt",
        "Das Modul Masterarbeit umfasst 30 Leistungspunkte und wird von zwei Prüfern bewertet.",
    ).json()
    assert doc["language"] == "de"

    calls = []

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        calls.append(system)
        if system.startswith("Translate"):
            assert "German" in system
            return "Wie viele Leistungspunkte hat die Masterarbeit?"
        return "30"

    monkeypatch.setattr(llm, "generate", fake_generate)

    response = client.post(
        "/query/ask",
        json={"question": "How many credits is the master thesis?", "document_id": doc["id"]},
    )

    assert response.status_code == 200
    assert any(system.startswith("Translate") for system in calls)
    assert response.json()["sources"][0]["filename"] == "pruefung.txt"


def test_no_translation_when_languages_match(client, doc_id, monkeypatch):
    systems = []

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        systems.append(system)
        return "ok"

    monkeypatch.setattr(llm, "generate", fake_generate)
    client.post("/query/ask", json={"question": "How long is the warranty?", "document_id": doc_id})

    assert not any(system.startswith("Translate") for system in systems)


@pytest.mark.anyio
async def test_unreachable_ollama_raises_llm_error(monkeypatch):
    monkeypatch.setattr(llm.settings, "OLLAMA_BASE_URL", "http://127.0.0.1:1")
    with pytest.raises(llm.LLMError):
        await llm.generate("hello")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_rewrite_only_sees_the_latest_exchange(monkeypatch):
    """With the whole conversation, small models rewrite an older question instead."""
    seen = {}

    async def fake_generate(prompt, system=llm.SYSTEM_PROMPT):
        seen["prompt"] = prompt
        return "What is the notice period of the rental contract?"

    monkeypatch.setattr(llm, "generate", fake_generate)
    history = [
        ("user", "What is the content of the security module?"),
        ("assistant", "It covers attacks and cryptography."),
        ("user", "How high is the rent?"),
        ("assistant", "The rent is 480 euros."),
    ]

    await llm.standalone_question("and the notice period?", history)

    assert "security module" not in seen["prompt"]
    assert "How high is the rent?" in seen["prompt"]
    assert seen["prompt"].endswith("Question to rewrite: and the notice period?")


@pytest.mark.anyio
async def test_groq_provider_sends_openai_style_request(monkeypatch):
    sent = {}

    class FakeResponse:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": " Thirty credits. "}}]}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers, json):
            sent.update(url=url, headers=headers, body=json)
            return FakeResponse()

    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(llm.httpx, "AsyncClient", FakeClient)

    assert await llm.generate("How many credits?") == "Thirty credits."
    assert sent["url"].endswith("/chat/completions")
    assert sent["headers"]["Authorization"] == "Bearer test-key"
    assert sent["body"]["messages"][0]["role"] == "system"
    assert sent["body"]["messages"][1]["content"] == "How many credits?"
    assert llm.model_name() == "groq/openai/gpt-oss-20b"


@pytest.mark.anyio
async def test_groq_without_key_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "")
    with pytest.raises(llm.LLMError, match="GROQ_API_KEY"):
        await llm.generate("hello")


@pytest.mark.anyio
async def test_groq_falls_back_to_next_model_when_rate_limited(monkeypatch):
    tried = []

    class FakeResponse:
        def __init__(self, status_code):
            self.status_code = status_code
            self.text = ""

        def json(self):
            return {"choices": [{"message": {"content": "Thirty."}}]}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers, json):
            tried.append(json["model"])
            return FakeResponse(429 if json["model"] == "first" else 200)

    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "key")
    monkeypatch.setattr(llm.settings, "GROQ_MODEL", "first, second")
    monkeypatch.setattr(llm.httpx, "AsyncClient", FakeClient)

    assert await llm.generate("q") == "Thirty."
    assert tried == ["first", "second"]


@pytest.mark.anyio
async def test_groq_all_models_rate_limited_is_a_clear_error(monkeypatch):
    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, headers, json):
            return type("R", (), {"status_code": 429, "text": ""})()

    monkeypatch.setattr(llm.settings, "LLM_PROVIDER", "groq")
    monkeypatch.setattr(llm.settings, "GROQ_API_KEY", "key")
    monkeypatch.setattr(llm.settings, "GROQ_MODEL", "a,b")
    monkeypatch.setattr(llm.httpx, "AsyncClient", FakeClient)

    with pytest.raises(llm.LLMError, match="quota"):
        await llm.generate("q")
