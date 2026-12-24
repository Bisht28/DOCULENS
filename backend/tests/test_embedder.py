import pytest

from app.services import embedder


class FakeResponse:
    def __init__(self, status_code, vectors=None):
        self.status_code = status_code
        self._vectors = vectors or []
        self.text = "error"

    def json(self):
        return {"embeddings": {"float": self._vectors}}


def test_cohere_batches_and_sets_input_type(monkeypatch):
    calls = []

    def fake_post(url, headers, json, timeout):
        calls.append(json)
        return FakeResponse(200, [[0.1, 0.2]] * len(json["texts"]))

    monkeypatch.setattr(embedder.requests, "post", fake_post)
    cohere = embedder.CohereEmbedder("embed-multilingual-v3.0", "key")

    vectors = cohere.embed_passages([f"chunk {i}" for i in range(100)])
    assert len(vectors) == 100
    assert [len(c["texts"]) for c in calls] == [96, 4]
    assert calls[0]["input_type"] == "search_document"

    cohere.embed_query("question")
    assert calls[-1]["input_type"] == "search_query"


def test_cohere_rate_limit_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(embedder.requests, "post", lambda *a, **k: FakeResponse(429))
    with pytest.raises(embedder.EmbeddingError, match="rate limit"):
        embedder.CohereEmbedder("m", "key").embed_query("q")


def test_cohere_without_key_is_a_clear_error():
    with pytest.raises(embedder.EmbeddingError, match="COHERE_API_KEY"):
        embedder.CohereEmbedder("m", "").embed_query("q")


def test_api_keys_are_stripped_of_whitespace():
    from app.config import Settings

    settings = Settings(COHERE_API_KEY="abc\n", GROQ_API_KEY="  xyz \n")
    assert settings.COHERE_API_KEY == "abc"
    assert settings.GROQ_API_KEY == "xyz"
