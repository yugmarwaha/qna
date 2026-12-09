from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..services.rag_defaults import DEFAULT_GENERATION_MODEL

# ---------------------------------------------------------------------------
# Ingestion profiles — chunking config + embedding model, fixed at creation
# ---------------------------------------------------------------------------

ChunkSize = Annotated[int, Field(ge=20, le=500)]


class SlidingWindowChunking(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["sliding_window"]
    chunk_size: ChunkSize
    chunk_overlap: int = Field(..., ge=0)

    @model_validator(mode="after")
    def overlap_below_size(self) -> SlidingWindowChunking:
        # Otherwise the window never advances.
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class SlidingWindowFallback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_size: ChunkSize
    chunk_overlap: int = Field(..., ge=0)

    @model_validator(mode="after")
    def overlap_below_size(self) -> SlidingWindowFallback:
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class SemanticChunking(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: Literal["semantic"]
    unit: Literal["sentence"] = "sentence"
    # Merge threshold between neighboring sentences; unrelated to retrieval.
    similarity_threshold: float = Field(..., ge=0.0, le=1.0)
    max_size: ChunkSize
    fallback: SlidingWindowFallback


TypeChunking = Annotated[
    SlidingWindowChunking | SemanticChunking, Field(discriminator="method")
]


class ChunkingConfig(BaseModel):
    """One fallback chunker per type; historical Q&A is never chunked."""

    model_config = ConfigDict(extra="forbid")
    web: TypeChunking
    markdown: TypeChunking
    pdf: TypeChunking


class ProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Also a valid ChromaDB collection suffix (`c{course_id}-{name}`).
    name: str = Field(..., pattern=r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$")
    embedding_model: str = Field(..., min_length=1, max_length=200)
    query_prefix: str = Field("", max_length=1000)
    chunking: ChunkingConfig


class EmbeddingModelsOut(BaseModel):
    models: list[str]


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    embedding_model: str
    query_prefix: str
    chunking: dict
    created_at: datetime


# ---------------------------------------------------------------------------
# Resources and their per-profile ingestion status
# ---------------------------------------------------------------------------


class ResourceCreate(BaseModel):
    """A resource registered by URL. Historical Q&A uses /qa-history/sync."""

    model_config = ConfigDict(extra="forbid")
    resource_type: Literal["SYLLABUS", "SCHEDULE", "REPOSITORY"]
    url: str = Field(..., min_length=1, max_length=1000)
    display_name: str = Field(..., min_length=1, max_length=200)


class IngestionOut(BaseModel):
    profile_id: int
    profile_name: str
    status: str
    chunk_count: int
    commit_sha: str | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None


class ResourceOut(BaseModel):
    id: int
    resource_type: str
    origin: str
    url: str | None
    original_location: str | None
    display_name: str
    created_at: datetime
    ingestions: list[IngestionOut]


class SyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_ids: list[int] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Live per-course settings for the auto-answer
# ---------------------------------------------------------------------------


class SettingsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    active_profile_id: int | None
    similarity_threshold: float = Field(..., ge=0.0, le=1.0)
    system_prompt: str = Field(..., min_length=1, max_length=10000)
    generation_model: str = Field(
        DEFAULT_GENERATION_MODEL, min_length=1, max_length=100
    )

    @model_validator(mode="after")
    def enabled_needs_profile(self) -> SettingsIn:
        if self.enabled and self.active_profile_id is None:
            raise ValueError("enabling RAG requires an active profile")
        return self


class SettingsOut(BaseModel):
    enabled: bool
    active_profile_id: int | None
    similarity_threshold: float
    system_prompt: str
    generation_model: str


# ---------------------------------------------------------------------------
# POST /courses/{course_id}/rag/compare — fixed contract (T6); don't change
# ---------------------------------------------------------------------------


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(..., min_length=1, max_length=2000)
    ingestion_profile: str = Field(..., min_length=1, max_length=40)
    similarity_threshold: float = Field(..., ge=0.0, le=1.0)
    system_prompt: str = Field(..., min_length=1, max_length=10000)
    generation_model: str = Field(..., min_length=1, max_length=100)


class RetrievedChunk(BaseModel):
    resource_type: str
    source_url: str
    similarity_score: float
    text: str


class CompareMetrics(BaseModel):
    embedding_time_ms: float
    retrieval_time_ms: float
    generation_time_ms: float
    cpu_percent: float


class CompareResponse(BaseModel):
    matched: bool
    retrieved_chunks: list[RetrievedChunk]
    answer: str | None
    metrics: CompareMetrics


# ---------------------------------------------------------------------------
# Retry AI answer
# ---------------------------------------------------------------------------


class AiAnswerScheduled(BaseModel):
    status: Literal["scheduled"] = "scheduled"
