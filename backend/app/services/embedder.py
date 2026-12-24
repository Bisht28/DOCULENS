"""Text embeddings: a local sentence-transformers model, or the Cohere API.

The local model is the default. Hosts too small to hold it in memory set
EMBEDDING_PROVIDER=cohere and COHERE_API_KEY instead.
"""

from functools import lru_cache

import requests

from app.config import settings


class EmbeddingError(RuntimeError):
    """The embedding provider could not embed the text."""


class LocalEmbedder:
    def __init__(self, model_name: str):
        # Imported here so deployments using the API don't need torch installed.
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.model = SentenceTransformer(model_name)
        # E5 models are trained with these prefixes and retrieve noticeably
        # worse without them; other models take the raw text.
        self._is_e5 = "e5" in model_name.lower()

    def _encode(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if self._is_e5:
            texts = [f"passage: {t}" for t in texts]
        return self._encode(texts)

    def embed_query(self, text: str) -> list[float]:
        if self._is_e5:
            text = f"query: {text}"
        return self._encode([text])[0]


class CohereEmbedder:
    URL = "https://api.cohere.com/v2/embed"
    BATCH = 96  # Cohere's maximum number of texts per request

    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self.api_key = api_key

    def _embed(self, texts: list[str], input_type: str) -> list[list[float]]:
        # Checked here rather than at startup, so the server still starts and
        # each request explains what is missing.
        if not self.api_key:
            raise EmbeddingError("EMBEDDING_PROVIDER is 'cohere' but COHERE_API_KEY is not set.")
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.BATCH):
            try:
                response = requests.post(
                    self.URL,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model_name,
                        "texts": texts[start : start + self.BATCH],
                        "input_type": input_type,
                        "embedding_types": ["float"],
                    },
                    timeout=60,
                )
            except (requests.RequestException, ValueError) as exc:
                raise EmbeddingError("Could not reach the Cohere API.") from exc
            if response.status_code == 429:
                raise EmbeddingError("The Cohere trial rate limit was reached. Try again in a minute.")
            if response.status_code != 200:
                raise EmbeddingError(
                    f"Cohere returned {response.status_code}: {response.text[:200]}"
                )
            vectors.extend(response.json()["embeddings"]["float"])
        return vectors

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, "search_document")

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text], "search_query")[0]


@lru_cache(maxsize=1)
def get_embedder():
    if settings.EMBEDDING_PROVIDER == "cohere":
        return CohereEmbedder(settings.COHERE_EMBEDDING_MODEL, settings.COHERE_API_KEY)
    return LocalEmbedder(settings.EMBEDDING_MODEL)
