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
    assert answer[1].endswith("Question: How long is it?")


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


@pytest.mark.anyio
async def test_unreachable_ollama_raises_llm_error(monkeypatch):
    monkeypatch.setattr(llm.settings, "OLLAMA_BASE_URL", "http://127.0.0.1:1")
    with pytest.raises(llm.LLMError):
        await llm.generate("hello")


@pytest.fixture
def anyio_backend():
    return "asyncio"
