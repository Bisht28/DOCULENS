import os
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal
from app.models.document import Document
from app.schemas.document import DocumentResponse, DocumentSummary
from app.services.document_processor import (
    SUPPORTED_EXTENSIONS,
    DocumentProcessor,
    OCRUnavailableError,
)
from app.services.embedder import EmbeddingError
from app.services.ingestion import chunk_text
from app.services.vector_store import get_vector_store


router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)

processor = DocumentProcessor()


async def get_or_404(document_id: int) -> Document:
    async with AsyncSessionLocal() as session:
        document = await session.get(Document, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def stored_path(document: Document) -> str | None:
    if not document.stored_filename:
        return None
    return os.path.join(settings.UPLOAD_DIR, document.stored_filename)


@router.post("/upload", response_model=DocumentResponse)
async def upload_document(file: UploadFile = File(...)):
    extension = os.path.splitext(file.filename or "")[1].lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported file type '{extension or 'none'}'. "
                f"Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
            ),
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File is larger than {settings.MAX_UPLOAD_SIZE_MB} MB",
        )
    if not content:
        raise HTTPException(status_code=400, detail="File is empty")

    stored_filename = f"{uuid4()}{extension}"
    file_path = os.path.join(settings.UPLOAD_DIR, stored_filename)
    with open(file_path, "wb") as buffer:
        buffer.write(content)

    try:
        extracted_text = await run_in_threadpool(processor.extract_text, file_path)
    except OCRUnavailableError as exc:
        os.remove(file_path)
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        os.remove(file_path)
        raise HTTPException(
            status_code=422,
            detail=f"Could not read '{file.filename}': it may be corrupt",
        ) from exc

    chunks = chunk_text(
        extracted_text,
        chunk_size=settings.CHUNK_SIZE,
        overlap=settings.CHUNK_OVERLAP,
    )

    document = Document(
        filename=file.filename,
        stored_filename=stored_filename,
        file_type=file.content_type or "application/octet-stream",
        language=processor.detect_language(extracted_text[:2000]),
        content=extracted_text,
        chunk_count=len(chunks),
    )

    async with AsyncSessionLocal() as session:
        session.add(document)
        await session.commit()
        await session.refresh(document)

    if chunks:
        try:
            await run_in_threadpool(
                get_vector_store().add_document,
                document.id,
                chunks,
            )
        except EmbeddingError as exc:
            # Don't keep a document that can never be found by search.
            async with AsyncSessionLocal() as session:
                await session.delete(await session.get(Document, document.id))
                await session.commit()
            os.remove(file_path)
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return document


@router.get("/", response_model=list[DocumentSummary])
async def get_documents():
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(Document).order_by(Document.created_at.desc())
        )
        return result.scalars().all()


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: int):
    return await get_or_404(document_id)


@router.get("/{document_id}/download")
async def download_document(document_id: int):
    document = await get_or_404(document_id)
    path = stored_path(document)
    if not path or not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Original file is not available")
    return FileResponse(path, media_type=document.file_type, filename=document.filename)


@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: int):
    document = await get_or_404(document_id)

    await run_in_threadpool(get_vector_store().delete_document, document_id)

    path = stored_path(document)
    if path and os.path.exists(path):
        os.remove(path)

    async with AsyncSessionLocal() as session:
        await session.delete(await session.get(Document, document_id))
        await session.commit()
