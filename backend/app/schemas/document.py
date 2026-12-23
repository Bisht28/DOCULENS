from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class DocumentSummary(BaseModel):
    """What the list endpoint returns: everything except the full text."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    file_type: str
    language: Optional[str] = None
    chunk_count: int = 0
    created_at: datetime


class DocumentResponse(DocumentSummary):
    content: Optional[str] = None
