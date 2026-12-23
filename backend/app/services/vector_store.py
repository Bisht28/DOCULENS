"""ChromaDB storage: one embedding per document chunk."""

from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import settings
from app.services.embedder import get_embedder


def chunk_id(document_id: int, chunk_index: int) -> str:
    return f"{document_id}:{chunk_index}"


class VectorStore:
    def __init__(self):
        self.client = chromadb.PersistentClient(
            path=settings.CHROMA_DB_DIR,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name=settings.chroma_collection,
            metadata={"hnsw:space": "cosine"},
        )
        self.embedder = get_embedder()
        # Bumped on every write so caches built from the chunks know to rebuild.
        self.version = 0

    def add_document(self, document_id: int, chunks: list[str]) -> int:
        """Embed and store chunks; returns how many were stored."""
        if not chunks:
            return 0
        self.collection.add(
            ids=[chunk_id(document_id, i) for i in range(len(chunks))],
            embeddings=self.embedder.embed_passages(chunks),
            documents=chunks,
            metadatas=[
                {"document_id": document_id, "chunk_index": i}
                for i in range(len(chunks))
            ],
        )
        self.version += 1
        return len(chunks)

    def delete_document(self, document_id: int) -> None:
        self.collection.delete(where={"document_id": document_id})
        self.version += 1

    def count(self, document_id: int | None = None) -> int:
        if document_id is None:
            return self.collection.count()
        return len(
            self.collection.get(where={"document_id": document_id}, include=[])["ids"]
        )

    def all_chunks(self) -> list[dict]:
        """Every stored chunk, for building the keyword index."""
        data = self.collection.get(include=["documents", "metadatas"])
        return [
            {**meta, "text": text}
            for text, meta in zip(data["documents"], data["metadatas"])
        ]

    def get_chunks(self, keys: list[tuple[int, int]]) -> dict[tuple[int, int], str]:
        """Text of specific chunks, keyed by (document_id, chunk_index). Missing ones are omitted."""
        if not keys:
            return {}
        data = self.collection.get(
            ids=[chunk_id(*key) for key in keys],
            include=["documents", "metadatas"],
        )
        return {
            (meta["document_id"], meta["chunk_index"]): text
            for text, meta in zip(data["documents"], data["metadatas"])
        }

    def search(
        self,
        query: str,
        document_id: int | None = None,
        n_results: int | None = None,
    ) -> list[dict]:
        """Chunks closest in meaning to the query, most similar first."""
        total = self.collection.count()
        if total == 0:
            return []

        results = self.collection.query(
            query_embeddings=[self.embedder.embed_query(query)],
            n_results=min(n_results or settings.TOP_K, total),
            where={"document_id": document_id} if document_id is not None else None,
            include=["documents", "metadatas", "distances"],
        )

        return [
            {
                "document_id": meta["document_id"],
                "chunk_index": meta["chunk_index"],
                "text": text,
                # Cosine distance -> similarity in [-1, 1].
                "score": round(1 - distance, 4),
            }
            for text, meta, distance in zip(
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ]


@lru_cache(maxsize=1)
def get_vector_store() -> VectorStore:
    return VectorStore()
