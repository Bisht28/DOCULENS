import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text

from app.config import settings
from app.database import AsyncSessionLocal, Base, engine
from app.models.document import Document
from app.routers.analytics import router as analytics_router
from app.routers.documents import router as document_router
from app.routers.query import router as query_router
from app.services.document_processor import DocumentProcessor
from app.services.ingestion import chunk_text
from app.services.vector_store import get_vector_store


# Columns added after the first release. SQLite's create_all never alters an
# existing table, so add any that are missing.
_ADDED_COLUMNS = {
    "stored_filename": "VARCHAR",
    "chunk_count": "INTEGER NOT NULL DEFAULT 0",
}


def _add_missing_columns(conn):
    existing = {row[1] for row in conn.execute(text("PRAGMA table_info(documents)"))}
    for name, ddl in _ADDED_COLUMNS.items():
        if name not in existing:
            conn.execute(text(f"ALTER TABLE documents ADD COLUMN {name} {ddl}"))


async def _reindex_stale_documents():
    """Rebuild the index of any document whose chunks are missing from the
    current collection: older uploads, or everything after the embedding model,
    chunk size or extraction changed."""
    store = get_vector_store()
    processor = DocumentProcessor()

    async with AsyncSessionLocal() as session:
        documents = (await session.execute(select(Document))).scalars().all()
        for document in documents:
            indexed = await run_in_threadpool(store.count, document.id)
            if indexed and indexed == document.chunk_count:
                continue

            # Re-read the original file when we still have it, so extraction
            # improvements apply; otherwise fall back to the stored text.
            path = (
                os.path.join(settings.UPLOAD_DIR, document.stored_filename)
                if document.stored_filename
                else None
            )
            if path and os.path.exists(path):
                try:
                    document.content = await run_in_threadpool(
                        processor.extract_text, path
                    )
                except Exception:
                    pass

            chunks = chunk_text(
                document.content or "",
                chunk_size=settings.CHUNK_SIZE,
                overlap=settings.CHUNK_OVERLAP,
            )
            await run_in_threadpool(store.delete_document, document.id)
            await run_in_threadpool(store.add_document, document.id, chunks)
            document.chunk_count = len(chunks)
        await session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.CHROMA_DB_DIR, exist_ok=True)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)

    await _reindex_stale_documents()

    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_origin_regex=settings.CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(document_router)
app.include_router(query_router)
app.include_router(analytics_router)


@app.get("/")
async def root():
    return {
        "message": "DocuLens API running"
    }
