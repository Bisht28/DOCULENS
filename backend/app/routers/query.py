import re

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.config import settings
from app.services.embedder import EmbeddingError
from app.database import AsyncSessionLocal
from app.models.document import Document
from app.schemas.query import AnswerResponse, QueryRequest, SearchResponse, Source
from app.services import llm
from app.services.document_processor import detect_language
from app.services.retriever import retrieve


router = APIRouter(
    prefix="/query",
    tags=["Query"],
)


RRF_K = 60


async def find_sources(
    request: QueryRequest,
    questions: list[str] | None = None,
    expand: bool = False,
) -> list[Source]:
    """Retrieve matching chunks and label each with its document's filename.

    With several `questions`, each is searched and the rankings are fused.
    """
    try:
        rankings = [
            await retrieve(
                question,
                document_id=request.document_id,
                top_k=request.top_k,
                expand=expand,
            )
            for question in (questions or [request.question])
        ]
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    # Merge the rankings with reciprocal rank fusion: a passage that several
    # phrasings agree on rises above one that only a single phrasing found.
    scores: dict[tuple[int, int], float] = {}
    best: dict[tuple[int, int], dict] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking):
            key = (hit["document_id"], hit["chunk_index"])
            scores[key] = scores.get(key, 0.0) + 1.0 / (RRF_K + rank + 1)
            best.setdefault(key, hit)
    order = sorted(scores, key=scores.get, reverse=True)
    hits = [best[key] for key in order]
    hits = hits[: (request.top_k or settings.TOP_K) + 2 * (len(rankings) - 1)]

    if not hits:
        return []

    ids = {hit["document_id"] for hit in hits}
    async with AsyncSessionLocal() as session:
        rows = await session.execute(
            select(Document.id, Document.filename).where(Document.id.in_(ids))
        )
        filenames = dict(rows.all())

    return [
        Source(filename=filenames.get(hit["document_id"]), **hit)
        for hit in hits
    ]


# A new clause that starts with a question word, after "and"/"und" or a
# comma or semicolon, marks a second question inside the same sentence.
_QUESTION_WORDS = (
    r"how|what|when|where|who|which|why|is|are|do|does|can|"
    r"wie|was|wann|wo|wer|welche[rsmn]?|warum|ist|sind|gibt|kann|muss"
)
_SECOND_QUESTION = re.compile(
    rf"\s*(?:,|;|\?)?\s*\b(?:and|und|,|;)\s+(?=(?:{_QUESTION_WORDS})\b)"
    rf"|\?\s+(?=\S)",
    re.IGNORECASE,
)


def split_question(question: str) -> list[str]:
    """The separate questions inside a multi-part question; [] if it has one."""
    parts = [p.strip(" ,;?") for p in _SECOND_QUESTION.split(question)]
    parts = [p + "?" for p in parts if len(p.split()) >= 3]
    return parts if len(parts) > 1 else []


@router.post("/", response_model=SearchResponse)
async def semantic_search(request: QueryRequest):
    """Return the chunks most relevant to the question, best first."""
    return SearchResponse(
        question=request.question,
        results=await find_sources(request),
    )


async def whole_documents(document_id: int | None) -> list[tuple[str, str]] | None:
    """Full text of the documents in scope, if together they are short enough."""
    query = select(Document.filename, Document.content).where(Document.chunk_count > 0)
    if document_id is not None:
        query = query.where(Document.id == document_id)

    async with AsyncSessionLocal() as session:
        documents = (await session.execute(query)).all()

    if sum(len(content or "") for _, content in documents) > settings.FULL_CONTEXT_CHARS:
        return None
    return [(filename, content) for filename, content in documents]


async def document_languages(document_id: int | None) -> list[str]:
    """Detected languages of the documents a question is asked about."""
    query = select(Document.language).where(Document.chunk_count > 0).distinct()
    if document_id is not None:
        query = query.where(Document.id == document_id)
    async with AsyncSessionLocal() as session:
        rows = (await session.execute(query)).scalars().all()
    return sorted(language for language in rows if language and language != "unknown")


NO_CONTEXT_ANSWER = "I could not find anything relevant in the uploaded documents."


@router.post("/ask", response_model=AnswerResponse)
async def ask_question(request: QueryRequest):
    """Answer the question from the most relevant chunks, with sources."""
    # Keep the last few turns only; older ones rarely matter and cost context.
    history = [(turn.role, turn.text) for turn in request.history[-6:]]
    rewritten = await llm.standalone_question(request.question, history)

    # Search with the question as asked and, for follow-ups, the rewritten
    # form too. If the rewrite wrongly dragged in the earlier topic, the
    # original wording still brings back the right passages.
    questions = [request.question]
    if rewritten.strip().lower() != request.question.strip().lower():
        questions.append(rewritten)

    # Documents in another language than the question are matched well by
    # meaning but not by keyword, so also search with the question translated
    # into each other language present.
    question_language = detect_language(rewritten)
    for language in await document_languages(request.document_id):
        if language != question_language:
            translated = await llm.translate_query(rewritten, language)
            if translated and translated.strip().lower() not in {q.strip().lower() for q in questions}:
                questions.append(translated)

    # A question asking two things ("how many credits, and how long?") has
    # one embedding that sits between both topics and can miss either, so
    # each part is searched on its own as well.
    for question in list(questions):
        for part in split_question(question):
            if part.lower() not in {q.strip().lower() for q in questions}:
                questions.append(part)

    sources = await find_sources(request, questions=questions, expand=True)

    if not sources:
        return AnswerResponse(
            question=request.question,
            answer=NO_CONTEXT_ANSWER,
            model=llm.model_name(),
            sources=[],
        )

    try:
        passages = await whole_documents(request.document_id) or [
            (s.filename or f"document {s.document_id}", s.text) for s in sources
        ]
        answer = await llm.generate(
            llm.build_prompt(
                request.question,
                passages,
                history,
                answer_language=detect_language(request.question),
            )
        )
    except llm.LLMError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return AnswerResponse(
        question=request.question,
        answer=answer,
        model=llm.model_name(),
        sources=sources,
    )
