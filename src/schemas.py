from typing import List
from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1)
    top_k: int = Field(5, ge=1, le=50)
    max_context_chunks: int = Field(4, ge=1, le=10)


class SourceChunk(BaseModel):
    doc_id: str
    chunk_id: int
    text: str
    score: float


class AskResponse(BaseModel):
    answer: str
    confidence: float
    sources: List[SourceChunk]


class MindmapRequest(BaseModel):
    doc_id: str = Field(..., min_length=1)
    top_k: int = Field(12, ge=1, le=100)
    max_context_chunks: int = Field(8, ge=1, le=20)


class MindmapResponse(BaseModel):
    mermaid: str
    sources: List[SourceChunk]
