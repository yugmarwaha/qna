from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class IngestionProfile(Base):
    """
    A named, immutable chunking config + embedding model for one course.

    Each profile owns one ChromaDB collection, `c{course_id}-{name}`, so several
    configurations of the same content can coexist (T4/T6).
    """

    __tablename__ = "ingestion_profiles"
    __table_args__ = (
        UniqueConstraint("course_id", "name", name="uq_profile_course_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(40), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(200), nullable=False)
    query_prefix: Mapped[str] = mapped_column(Text, default="", nullable=False)
    chunking: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    @property
    def collection_name(self) -> str:
        return f"c{self.course_id}-{self.name}"


class Resource(Base):
    """A syllabus, schedule, repository, or the course's historical Q&A."""

    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )
    resource_type: Mapped[str] = mapped_column(
        Enum(
            "SYLLABUS", "SCHEDULE", "REPOSITORY", "HISTORICAL_QA", name="resource_type"
        ),
        nullable=False,
    )
    origin: Mapped[str] = mapped_column(
        Enum("URL", "UPLOAD", "BOARD", name="resource_origin"), nullable=False
    )
    url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    original_location: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    upload_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    ingestions: Mapped[list[ResourceIngestion]] = relationship(
        "ResourceIngestion", back_populates="resource", cascade="all, delete-orphan"
    )


class ResourceIngestion(Base):
    """Status of one resource in one profile; overwritten on every sync."""

    __tablename__ = "resource_ingestions"
    __table_args__ = (
        UniqueConstraint(
            "resource_id", "profile_id", name="uq_ingestion_resource_profile"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    resource_id: Mapped[int] = mapped_column(
        ForeignKey("resources.id", ondelete="CASCADE"), nullable=False
    )
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("ingestion_profiles.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        Enum("PENDING", "RUNNING", "SUCCEEDED", "FAILED", name="ingestion_status"),
        default="PENDING",
        nullable=False,
    )
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Never contains the GitLab token.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    resource: Mapped[Resource] = relationship("Resource", back_populates="ingestions")
    profile: Mapped[IngestionProfile] = relationship("IngestionProfile")


class CourseRagSettings(Base):
    """
    Live auto-answer settings for one course. No row means RAG is disabled.

    `/rag/compare` never reads these: it takes threshold, prompt and model
    from each request.
    """

    __tablename__ = "course_rag_settings"

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active_profile_id: Mapped[int | None] = mapped_column(
        ForeignKey("ingestion_profiles.id", ondelete="SET NULL"), nullable=True
    )
    similarity_threshold: Mapped[float] = mapped_column(Float, nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    generation_model: Mapped[str] = mapped_column(String(100), nullable=False)
    updated_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    active_profile: Mapped[IngestionProfile | None] = relationship("IngestionProfile")
