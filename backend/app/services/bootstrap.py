"""
On first startup, create the initial admin user if ADMIN_USERNAME and
ADMIN_PASSWORD are set and no ADMIN account exists yet.

This runs once inside the lifespan startup hook. After the first admin
exists the env vars are ignored — remove them from .env if you like,
or leave them (they simply become a no-op).

It also makes sure the `qna-assistant` system user (author of AI posts)
exists, and marks ingestions that a restart interrupted as FAILED.

On a fresh database the schema doesn't exist until `alembic upgrade head`
has been run, so this retries instead of crashing: startup blocks (with a
log line every few seconds) until migrations land, then completes on its
own.
"""

from __future__ import annotations

import asyncio
import uuid

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError, ProgrammingError

from ..config import settings
from ..database import AsyncSessionLocal
from ..models.rag import ResourceIngestion
from ..models.user import User
from .auth_service import hash_password
from .rag_defaults import AI_DISPLAY_NAME, AI_USERNAME

logger = structlog.get_logger()

RETRY_SECONDS = 5


async def bootstrap_admin() -> None:
    create_admin = bool(settings.ADMIN_USERNAME and settings.ADMIN_PASSWORD)

    while True:
        try:
            if create_admin:
                await _create_admin_if_missing()
            await _ensure_ai_user()
            await _fail_interrupted_ingestions()
            return
        except ProgrammingError:
            # Fresh database: the schema doesn't exist yet.
            logger.warning(
                "admin_bootstrap_waiting_for_schema",
                hint="run `docker compose run --rm backend alembic upgrade head` "
                "to create the schema; startup will finish on its own",
            )
        except OperationalError as exc:
            logger.warning("admin_bootstrap_retrying", error=str(exc.orig))
        await asyncio.sleep(RETRY_SECONDS)


async def _create_admin_if_missing() -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(User).where(User.role == "ADMIN").limit(1))
        if result.scalars().first() is not None:
            return  # admin already exists

        admin = User(
            id=str(uuid.uuid4()),
            username=settings.ADMIN_USERNAME.lower(),
            display_name="Admin",
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            role="ADMIN",
        )
        db.add(admin)
        await db.commit()
        logger.info("admin_bootstrapped", username=settings.ADMIN_USERNAME.lower())


async def _ensure_ai_user() -> None:
    """
    The author of every AI post. It has no password hash and no course
    access, so nobody can log in as it (authenticate_local rejects it).
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(User).where(User.username == AI_USERNAME).limit(1)
        )
        if result.scalars().first() is not None:
            return
        db.add(
            User(
                id=str(uuid.uuid4()),
                username=AI_USERNAME,
                display_name=AI_DISPLAY_NAME,
                password_hash=None,
                role="USER",
            )
        )
        await db.commit()
        logger.info("ai_user_created", username=AI_USERNAME)


async def _fail_interrupted_ingestions() -> None:
    """
    Ingestion runs as an in-process background task, so a restart kills it
    and leaves its row PENDING/RUNNING forever. Mark those FAILED so staff
    see the truth and can re-sync.
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(ResourceIngestion)
            .where(ResourceIngestion.status.in_(("PENDING", "RUNNING")))
            .values(
                status="FAILED",
                error="Interrupted by restart",
                finished_at=func.now(),
            )
        )
        await db.commit()
        if result.rowcount:
            logger.warning("ingestions_marked_failed", count=result.rowcount)
