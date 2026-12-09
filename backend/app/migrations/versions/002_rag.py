"""RAG schema — profiles, resources, ingestions, course settings, AI posts

Revision ID: 002
Revises: 001
Create Date: 2026-10-19
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "posts",
        "author_role",
        existing_type=sa.Enum("STUDENT", "STAFF", name="post_author_role"),
        type_=sa.Enum("STUDENT", "STAFF", "AI", name="post_author_role"),
        existing_nullable=False,
    )
    op.add_column("posts", sa.Column("citations", sa.JSON, nullable=True))

    op.create_table(
        "ingestion_profiles",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "course_id",
            sa.Integer,
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("embedding_model", sa.String(200), nullable=False),
        sa.Column("query_prefix", sa.Text, nullable=False),
        sa.Column("chunking", sa.JSON, nullable=False),
        sa.Column(
            "created_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime, nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("course_id", "name", name="uq_profile_course_name"),
    )

    op.create_table(
        "resources",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "course_id",
            sa.Integer,
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "resource_type",
            sa.Enum(
                "SYLLABUS",
                "SCHEDULE",
                "REPOSITORY",
                "HISTORICAL_QA",
                name="resource_type",
            ),
            nullable=False,
        ),
        sa.Column(
            "origin",
            sa.Enum("URL", "UPLOAD", "BOARD", name="resource_origin"),
            nullable=False,
        ),
        sa.Column("url", sa.String(1000), nullable=True),
        sa.Column("original_location", sa.String(1000), nullable=True),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("upload_path", sa.String(500), nullable=True),
        sa.Column(
            "created_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at", sa.DateTime, nullable=False, server_default=sa.func.now()
        ),
    )

    op.create_table(
        "resource_ingestions",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "resource_id",
            sa.Integer,
            sa.ForeignKey("resources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "profile_id",
            sa.Integer,
            sa.ForeignKey("ingestion_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING", "RUNNING", "SUCCEEDED", "FAILED", name="ingestion_status"
            ),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("chunk_count", sa.Integer, nullable=False, server_default="0"),
        sa.Column("commit_sha", sa.String(40), nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("started_at", sa.DateTime, nullable=True),
        sa.Column("finished_at", sa.DateTime, nullable=True),
        sa.UniqueConstraint(
            "resource_id", "profile_id", name="uq_ingestion_resource_profile"
        ),
    )

    op.create_table(
        "course_rag_settings",
        sa.Column(
            "course_id",
            sa.Integer,
            sa.ForeignKey("courses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("enabled", sa.Boolean, nullable=False, server_default="0"),
        sa.Column(
            "active_profile_id",
            sa.Integer,
            sa.ForeignKey("ingestion_profiles.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("similarity_threshold", sa.Float, nullable=False),
        sa.Column("system_prompt", sa.Text, nullable=False),
        sa.Column("generation_model", sa.String(100), nullable=False),
        sa.Column(
            "updated_by_user_id",
            sa.String(36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()
        ),
    )


def downgrade() -> None:
    op.drop_table("course_rag_settings")
    op.drop_table("resource_ingestions")
    op.drop_table("resources")
    op.drop_table("ingestion_profiles")
    op.drop_column("posts", "citations")
    # MySQL refuses to drop an enum value that rows still use.
    op.execute("DELETE FROM posts WHERE author_role = 'AI'")
    op.alter_column(
        "posts",
        "author_role",
        existing_type=sa.Enum("STUDENT", "STAFF", "AI", name="post_author_role"),
        type_=sa.Enum("STUDENT", "STAFF", name="post_author_role"),
        existing_nullable=False,
    )
