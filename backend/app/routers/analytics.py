from fastapi import APIRouter
from sqlalchemy import func, select

from app.database import AsyncSessionLocal
from app.models.document import Document


router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
)


async def _count_by(session, column) -> list[dict]:
    rows = await session.execute(
        select(column, func.count()).group_by(column).order_by(func.count().desc())
    )
    return [{"name": name or "unknown", "count": count} for name, count in rows]


@router.get("/summary")
async def summary():
    """Totals and breakdowns for the dashboard."""
    async with AsyncSessionLocal() as session:
        totals = (
            await session.execute(
                select(
                    func.count(Document.id),
                    func.coalesce(func.sum(Document.chunk_count), 0),
                    func.coalesce(func.sum(func.length(Document.content)), 0),
                )
            )
        ).one()

        return {
            "documents": totals[0],
            "chunks": totals[1],
            "characters": totals[2],
            "by_language": await _count_by(session, Document.language),
            "by_file_type": await _count_by(session, Document.file_type),
        }
