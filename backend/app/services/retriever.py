"""Retrieval step of the RAG pipeline: meaning search and keyword search, fused."""

from fastapi.concurrency import run_in_threadpool

from app.config import settings
from app.services.keyword_index import KeywordIndex
from app.services.vector_store import get_vector_store

# Standard constant for reciprocal rank fusion; damps the gap between top ranks.
_RRF_K = 60
_CANDIDATES = 20

_keyword_cache: tuple[int, KeywordIndex] | None = None


def _keyword_index() -> KeywordIndex:
    """Keyword index over all chunks, rebuilt only after the store has changed."""
    global _keyword_cache
    store = get_vector_store()
    if _keyword_cache is None or _keyword_cache[0] != store.version:
        _keyword_cache = (store.version, KeywordIndex(store.all_chunks()))
    return _keyword_cache[1]


def _hybrid_search(question: str, document_id: int | None, top_k: int) -> list[dict]:
    by_meaning = get_vector_store().search(question, document_id, _CANDIDATES)
    by_keyword = _keyword_index().search(question, document_id, _CANDIDATES)

    # Reciprocal rank fusion: a chunk scores by its rank in each list, so a
    # chunk both searches like beats one that only one of them likes.
    fused: dict[tuple[int, int], dict] = {}
    for ranking in (by_meaning, by_keyword):
        for rank, hit in enumerate(ranking):
            key = (hit["document_id"], hit["chunk_index"])
            entry = fused.setdefault(
                key,
                {
                    "document_id": hit["document_id"],
                    "chunk_index": hit["chunk_index"],
                    "text": hit["text"],
                    "score": 0.0,
                },
            )
            entry["score"] += 1 / (_RRF_K + rank + 1)

    # Scale so a chunk ranked first by both searches scores 1.0.
    best_possible = 2 / (_RRF_K + 1)
    results = sorted(fused.values(), key=lambda hit: hit["score"], reverse=True)[:top_k]
    for hit in results:
        hit["score"] = round(hit["score"] / best_possible, 4)
    return results


def _with_following_chunks(hits: list[dict]) -> list[dict]:
    """Append to each hit the chunk that follows it in the document.

    A fact often starts in one chunk (a heading, a module name) and finishes
    in the next (the number that belongs to it).
    """
    have = {(hit["document_id"], hit["chunk_index"]) for hit in hits}
    wanted = [
        (hit["document_id"], hit["chunk_index"] + 1)
        for hit in hits
        if (hit["document_id"], hit["chunk_index"] + 1) not in have
    ]
    following = get_vector_store().get_chunks(wanted)

    expanded = []
    for hit in hits:
        extra = following.get((hit["document_id"], hit["chunk_index"] + 1))
        expanded.append({**hit, "text": f"{hit['text']}\n{extra}"} if extra else hit)
    return expanded


async def retrieve(
    question: str,
    document_id: int | None = None,
    top_k: int | None = None,
    expand: bool = False,
) -> list[dict]:
    """Find the chunks most relevant to a question, best first.

    With `expand`, each chunk also carries the text that follows it, for
    handing to the LLM. Runs in a worker thread because embedding is CPU-bound.
    """

    def run():
        hits = _hybrid_search(question, document_id, top_k or settings.TOP_K)
        return _with_following_chunks(hits) if expand else hits

    return await run_in_threadpool(run)
