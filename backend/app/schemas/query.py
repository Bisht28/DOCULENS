from typing import Literal, Optional

from pydantic import BaseModel, Field


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class QueryRequest(BaseModel):
    question: str = Field(min_length=1)
    # Omit to search across every uploaded document.
    document_id: Optional[int] = None
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    # Earlier turns of the conversation, oldest first, so follow-up questions
    # ("how many credits does it have?") can be understood.
    history: list[Turn] = []


class Source(BaseModel):
    document_id: int
    filename: Optional[str] = None
    chunk_index: int
    text: str
    score: float


class SearchResponse(BaseModel):
    question: str
    results: list[Source]


class AnswerResponse(BaseModel):
    question: str
    answer: str
    model: str
    sources: list[Source]
