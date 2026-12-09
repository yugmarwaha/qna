from __future__ import annotations

from typing import Annotated, Literal
from urllib.parse import urldefrag

import structlog
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    UploadFile,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..common.dependencies import CourseMember, require_course_staff
from ..common.exceptions import ConflictError, NotFoundError, QnaError
from ..common.uploads import read_upload_capped
from ..database import get_db
from ..models.rag import (
    CourseRagSettings,
    IngestionProfile,
    Resource,
    ResourceIngestion,
)
from ..schemas.rag import (
    AiAnswerScheduled,
    CompareRequest,
    CompareResponse,
    EmbeddingModelsOut,
    IngestionOut,
    ProfileCreate,
    ProfileOut,
    ResourceCreate,
    ResourceOut,
    SettingsIn,
    SettingsOut,
    SyncRequest,
)
from ..services import ai_answer_service, ingestion_service, qa_service, rag_clients
from ..services.rag_defaults import (
    BASELINE_GUARDRAIL,
    DEFAULT_GENERATION_MODEL,
    DEFAULT_SIMILARITY_THRESHOLD,
)
from ..services.rag_pipeline import run_pipeline
from ..services.url_safety import (
    UnsafeUrlError,
    check_fetch_url,
    check_repo_url,
    is_http_url,
)

# No prefix: mounted at /api like qa.py, because it holds both the
# /courses/{course_id}/rag/... endpoints and the per-question AI answer retry.
router = APIRouter(tags=["rag"])
logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Retry AI answer (staff)
# ---------------------------------------------------------------------------


@router.post(
    "/courses/{course_id}/questions/{question_id}/ai-answer",
    response_model=AiAnswerScheduled,
    status_code=202,
)
async def retry_ai_answer(
    course_id: int,
    question_id: int,
    _: Annotated[CourseMember, Depends(require_course_staff)],
    db: Annotated[AsyncSession, Depends(get_db)],
    background_tasks: BackgroundTasks,
):
    rag_settings = await db.get(CourseRagSettings, course_id)
    if (
        rag_settings is None
        or not rag_settings.enabled
        or rag_settings.active_profile_id is None
    ):
        raise ConflictError("RAG is disabled for this course")

    question = await qa_service.get_question(db, course_id, question_id)
    if question.status == "CLOSED":
        raise ConflictError("Question is closed")
    if any(post.author_role == "AI" for post in question.posts):
        raise ConflictError("Question already has an AI answer")
    if question_id in ai_answer_service.ANSWERS_IN_FLIGHT:
        raise ConflictError("An AI answer is already being generated")
    if ai_answer_service.answers_busy():
        raise ConflictError("Too many AI answers are being generated; try again later")

    ai_answer_service.schedule_answer(background_tasks, course_id, question_id)
    logger.info("ai_answer_retry_scheduled", question_id=question_id)
    return AiAnswerScheduled()


# ---------------------------------------------------------------------------
# Compare (staff dry run, design doc 4.5)
# ---------------------------------------------------------------------------


@router.post("/courses/{course_id}/rag/compare", response_model=CompareResponse)
async def compare(
    course_id: int,
    body: CompareRequest,
    _: Annotated[CourseMember, Depends(require_course_staff)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Run the pipeline with the request's settings. Writes nothing."""
    profile = await db.scalar(
        select(IngestionProfile).where(
            IngestionProfile.course_id == course_id,
            IngestionProfile.name == body.ingestion_profile,
        )
    )
    if profile is None:
        raise NotFoundError(f"Profile '{body.ingestion_profile}' not found")
    # Detach the profile so the rollback doesn't expire it, then end the read
    # transaction: no MySQL transaction stays open during embedding or generation.
    db.expunge(profile)
    await db.rollback()

    result = await run_pipeline(
        course_id,
        profile,
        body.question,
        body.similarity_threshold,
        body.system_prompt,
        body.generation_model,
    )
    return CompareResponse(
        matched=result.matched,
        retrieved_chunks=[
            {
                "resource_type": chunk["metadata"]["resource_type"],
                "source_url": chunk["metadata"]["source_url"],
                "similarity_score": chunk["similarity_score"],
                "text": chunk["text"],
            }
            for chunk in result.chunks
        ],
        answer=result.answer,
        metrics=result.metrics,
    )


# ---------------------------------------------------------------------------
# Ingestion: models, profiles, resources, sync, settings (design doc 4.6.2)
# ---------------------------------------------------------------------------

Staff = Annotated[CourseMember, Depends(require_course_staff)]
Db = Annotated[AsyncSession, Depends(get_db)]

MAX_RESOURCE_UPLOAD_BYTES = 50 * 1024 * 1024
BUSY = ("PENDING", "RUNNING")


def _invalid(message: str) -> QnaError:
    return QnaError("VALIDATION_ERROR", message, 422)


def _clean_http_url(value: str, what: str) -> str:
    """Trim the value, require http(s), and drop any fragment."""
    value = value.strip()
    if not is_http_url(value):
        raise _invalid(f"{what} must start with http:// or https://")
    return urldefrag(value)[0]


async def _check_url(resource_type: str, url: str) -> None:
    check = check_repo_url if resource_type == "REPOSITORY" else check_fetch_url
    try:
        await run_in_threadpool(check, url)
    except UnsafeUrlError as exc:
        raise _invalid(str(exc)) from exc


async def _get_profile(db: AsyncSession, course_id: int, profile_id: int):
    profile = await db.scalar(
        select(IngestionProfile).where(
            IngestionProfile.id == profile_id, IngestionProfile.course_id == course_id
        )
    )
    if profile is None:
        raise NotFoundError(f"Profile {profile_id} not found")
    return profile


async def _get_resource(db: AsyncSession, course_id: int, resource_id: int):
    resource = await db.scalar(
        select(Resource)
        .where(Resource.id == resource_id, Resource.course_id == course_id)
        .options(selectinload(Resource.ingestions))
    )
    if resource is None:
        raise NotFoundError(f"Resource {resource_id} not found")
    return resource


def _ingestion_out(row: ResourceIngestion, profile_name: str) -> IngestionOut:
    return IngestionOut(
        profile_id=row.profile_id,
        profile_name=profile_name,
        status=row.status,
        chunk_count=row.chunk_count,
        commit_sha=row.commit_sha,
        error=row.error,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


async def _resource_out(db: AsyncSession, resource: Resource) -> ResourceOut:
    names = {
        profile.id: profile.name
        for profile in await db.scalars(
            select(IngestionProfile).where(
                IngestionProfile.course_id == resource.course_id
            )
        )
    }
    rows = sorted(resource.ingestions, key=lambda r: r.profile_id)
    return ResourceOut(
        id=resource.id,
        resource_type=resource.resource_type,
        origin=resource.origin,
        url=resource.url,
        original_location=resource.original_location,
        display_name=resource.display_name,
        created_at=resource.created_at,
        ingestions=[_ingestion_out(r, names.get(r.profile_id, "?")) for r in rows],
    )


# --- Embedding models and profiles ------------------------------------------


@router.get(
    "/courses/{course_id}/rag/embedding-models", response_model=EmbeddingModelsOut
)
async def embedding_models(course_id: int, _: Staff):
    return EmbeddingModelsOut(models=await rag_clients.list_embedding_models())


@router.get("/courses/{course_id}/rag/profiles", response_model=list[ProfileOut])
async def list_profiles(course_id: int, _: Staff, db: Db):
    result = await db.scalars(
        select(IngestionProfile)
        .where(IngestionProfile.course_id == course_id)
        .order_by(IngestionProfile.id)
    )
    return list(result)


@router.post(
    "/courses/{course_id}/rag/profiles", response_model=ProfileOut, status_code=201
)
async def create_profile(course_id: int, body: ProfileCreate, member: Staff, db: Db):
    exists = await db.scalar(
        select(IngestionProfile.id).where(
            IngestionProfile.course_id == course_id, IngestionProfile.name == body.name
        )
    )
    if exists is not None:
        raise ConflictError(f"Profile '{body.name}' already exists")

    models = await rag_clients.list_embedding_models()
    if body.embedding_model not in models:
        raise _invalid(f"Unknown embedding model '{body.embedding_model}'")

    profile = IngestionProfile(
        course_id=course_id,
        name=body.name,
        embedding_model=body.embedding_model,
        query_prefix=body.query_prefix,
        chunking=body.chunking.model_dump(),
        created_by_user_id=member.user.id,
    )
    db.add(profile)
    try:
        await db.flush()
    except IntegrityError as exc:  # a concurrent request took the name
        raise ConflictError(f"Profile '{body.name}' already exists") from exc
    # The collection is created before the commit: if ChromaDB fails, the row rolls back.
    await rag_clients.create_collection(
        profile.collection_name, profile.embedding_model, profile.id
    )
    await db.commit()
    await db.refresh(profile)
    return profile


@router.delete("/courses/{course_id}/rag/profiles/{profile_id}", status_code=204)
async def delete_profile(course_id: int, profile_id: int, _: Staff, db: Db):
    profile = await _get_profile(db, course_id, profile_id)
    settings_row = await db.get(CourseRagSettings, course_id)
    if settings_row is not None and settings_row.active_profile_id == profile_id:
        raise ConflictError("The active profile cannot be deleted")
    busy = await db.scalar(
        select(ResourceIngestion.id).where(
            ResourceIngestion.profile_id == profile_id,
            ResourceIngestion.status.in_(BUSY),
        )
    )
    if busy is not None:
        raise ConflictError("The profile has an ingestion in progress")

    await rag_clients.delete_collection(profile.collection_name)
    await db.delete(profile)  # the database cascade removes its ingestion rows
    await db.commit()


# --- Resources --------------------------------------------------------------


@router.get("/courses/{course_id}/rag/resources", response_model=list[ResourceOut])
async def list_resources(course_id: int, _: Staff, db: Db):
    resources = await db.scalars(
        select(Resource)
        .where(Resource.course_id == course_id)
        .options(selectinload(Resource.ingestions))
        .order_by(Resource.id)
    )
    return [await _resource_out(db, resource) for resource in resources]


@router.post(
    "/courses/{course_id}/rag/resources", response_model=ResourceOut, status_code=201
)
async def create_resource(course_id: int, body: ResourceCreate, member: Staff, db: Db):
    url = _clean_http_url(body.url, "The URL")
    await _check_url(body.resource_type, url)
    duplicate = await db.scalar(
        select(Resource.id).where(
            Resource.course_id == course_id,
            Resource.resource_type == body.resource_type,
            Resource.url == url,
        )
    )
    if duplicate is not None:
        raise ConflictError("This course already has a resource with this type and URL")

    resource = Resource(
        course_id=course_id,
        resource_type=body.resource_type,
        origin="URL",
        url=url,
        display_name=body.display_name.strip(),
        created_by_user_id=member.user.id,
    )
    db.add(resource)
    await db.commit()
    resource = await _get_resource(db, course_id, resource.id)
    return await _resource_out(db, resource)


@router.post(
    "/courses/{course_id}/rag/resources/upload",
    response_model=ResourceOut,
    status_code=201,
)
async def upload_resource(
    course_id: int,
    member: Staff,
    db: Db,
    resource_type: Annotated[Literal["SYLLABUS", "SCHEDULE", "REPOSITORY"], Form()],
    display_name: Annotated[str, Form(min_length=1, max_length=200)],
    original_location: Annotated[str, Form(max_length=1000)],
    file: Annotated[UploadFile, File()],
):
    # The extension decides the file type. The client's file name is never stored.
    name = (file.filename or "").lower()
    if resource_type == "REPOSITORY":
        if not name.endswith(".zip"):
            raise _invalid("A repository upload must be a .zip file")
        kind = "zip"
    else:
        if not name.endswith((".html", ".htm")):
            raise _invalid("A syllabus or schedule upload must be an .html file")
        kind = "html"
    location = _clean_http_url(original_location, "The original location")

    data = await read_upload_capped(file, max_bytes=MAX_RESOURCE_UPLOAD_BYTES)
    resource = Resource(
        course_id=course_id,
        resource_type=resource_type,
        origin="UPLOAD",
        original_location=location,
        display_name=display_name.strip(),
        created_by_user_id=member.user.id,
    )
    db.add(resource)
    await db.flush()  # the id names the upload directory
    resource.upload_path = await run_in_threadpool(
        ingestion_service.save_upload, resource.id, kind, data
    )
    try:
        await db.commit()
    except Exception:
        await run_in_threadpool(ingestion_service.remove_upload, resource.id)
        raise
    resource = await _get_resource(db, course_id, resource.id)
    return await _resource_out(db, resource)


@router.delete("/courses/{course_id}/rag/resources/{resource_id}", status_code=204)
async def delete_resource(course_id: int, resource_id: int, _: Staff, db: Db):
    resource = await _get_resource(db, course_id, resource_id)
    if any(row.status in BUSY for row in resource.ingestions):
        raise ConflictError("The resource has an ingestion in progress")

    profiles = await db.scalars(
        select(IngestionProfile).where(IngestionProfile.course_id == course_id)
    )
    for profile in profiles:
        await rag_clients.delete_where(
            profile.collection_name, {"resource_id": resource_id}
        )
    await db.delete(resource)
    await db.commit()
    await run_in_threadpool(ingestion_service.remove_upload, resource_id)


# --- Sync -------------------------------------------------------------------


async def _start_sync(
    db: AsyncSession,
    background_tasks: BackgroundTasks,
    course_id: int,
    resource: Resource,
    profile_ids: list[int],
) -> list[IngestionOut]:
    if len(set(profile_ids)) != len(profile_ids):
        raise _invalid("profile_ids must not contain a duplicate")
    profiles = [await _get_profile(db, course_id, pid) for pid in profile_ids]
    existing = {row.profile_id: row for row in resource.ingestions}
    if any(pid in existing and existing[pid].status in BUSY for pid in profile_ids):
        raise ConflictError("An ingestion is already in progress for this resource")

    rows = []
    for profile in profiles:
        row = existing.get(profile.id)
        if row is None:
            row = ResourceIngestion(resource_id=resource.id, profile_id=profile.id)
            db.add(row)
        # chunk_count and commit_sha describe what is stored, so they stay until the
        # new run replaces them.
        row.status = "PENDING"
        row.error = None
        row.started_at = None
        row.finished_at = None
        rows.append(row)
    await db.commit()

    background_tasks.add_task(ingestion_service.ingest_task, resource.id, profile_ids)
    return [_ingestion_out(row, profile.name) for row, profile in zip(rows, profiles)]


@router.post(
    "/courses/{course_id}/rag/resources/{resource_id}/sync",
    response_model=list[IngestionOut],
    status_code=202,
)
async def sync_resource(
    course_id: int,
    resource_id: int,
    body: SyncRequest,
    _: Staff,
    db: Db,
    background_tasks: BackgroundTasks,
):
    resource = await _get_resource(db, course_id, resource_id)
    return await _start_sync(
        db, background_tasks, course_id, resource, body.profile_ids
    )


@router.post(
    "/courses/{course_id}/rag/qa-history/sync",
    response_model=list[IngestionOut],
    status_code=202,
)
async def sync_qa_history(
    course_id: int,
    body: SyncRequest,
    member: Staff,
    db: Db,
    background_tasks: BackgroundTasks,
):
    resource = await db.scalar(
        select(Resource)
        .where(
            Resource.course_id == course_id,
            Resource.resource_type == "HISTORICAL_QA",
        )
        .options(selectinload(Resource.ingestions))
        .order_by(Resource.id)
        .limit(1)  # two racing first calls could create two rows; use the oldest
    )
    if resource is None:
        resource = Resource(
            course_id=course_id,
            resource_type="HISTORICAL_QA",
            origin="BOARD",
            display_name="Course Q&A history",
            created_by_user_id=member.user.id,
        )
        db.add(resource)
        await db.commit()
        resource = await _get_resource(db, course_id, resource.id)
    return await _start_sync(
        db, background_tasks, course_id, resource, body.profile_ids
    )


# --- Settings ---------------------------------------------------------------


@router.get("/courses/{course_id}/rag/settings", response_model=SettingsOut)
async def get_settings(course_id: int, _: Staff, db: Db):
    row = await db.get(CourseRagSettings, course_id)
    if row is None:
        return SettingsOut(
            enabled=False,
            active_profile_id=None,
            similarity_threshold=DEFAULT_SIMILARITY_THRESHOLD,
            system_prompt=BASELINE_GUARDRAIL,
            generation_model=DEFAULT_GENERATION_MODEL,
        )
    return SettingsOut(
        enabled=row.enabled,
        active_profile_id=row.active_profile_id,
        similarity_threshold=row.similarity_threshold,
        system_prompt=row.system_prompt,
        generation_model=row.generation_model,
    )


@router.put("/courses/{course_id}/rag/settings", response_model=SettingsOut)
async def put_settings(course_id: int, body: SettingsIn, member: Staff, db: Db):
    if body.active_profile_id is not None:
        owned = await db.scalar(
            select(IngestionProfile.id).where(
                IngestionProfile.id == body.active_profile_id,
                IngestionProfile.course_id == course_id,
            )
        )
        if owned is None:
            raise _invalid("active_profile_id is not a profile of this course")
    if body.generation_model not in await rag_clients.list_generation_models():
        raise _invalid(f"Unknown generation model '{body.generation_model}'")

    row = await db.get(CourseRagSettings, course_id)
    if row is None:
        row = CourseRagSettings(course_id=course_id)
        db.add(row)
    row.enabled = body.enabled
    row.active_profile_id = body.active_profile_id
    row.similarity_threshold = body.similarity_threshold
    row.system_prompt = body.system_prompt
    row.generation_model = body.generation_model
    row.updated_by_user_id = member.user.id
    await db.commit()
    return SettingsOut(
        enabled=body.enabled,
        active_profile_id=body.active_profile_id,
        similarity_threshold=body.similarity_threshold,
        system_prompt=body.system_prompt,
        generation_model=body.generation_model,
    )
