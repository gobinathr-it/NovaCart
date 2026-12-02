"""Pydantic v2 schemas for AegisRAG ingestion and cited query APIs."""

from pydantic import BaseModel, Field


class IngestTextRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=500_000)
    uploaded_by: str = Field(default="api_user", min_length=1, max_length=120)


class IngestAcceptedResponse(BaseModel):
    job_id: str
    document_id: int
    status: str = "pending"


class QueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=4, ge=1, le=10)


class Citation(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    score: float
    snippet: str


class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
    cached: bool = False
