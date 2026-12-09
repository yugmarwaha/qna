"""Ingestion: fetch a source, chunk it, embed it and write it to ChromaDB.

`ingest_task` is scheduled once per sync call (design doc 4.6.4). It fetches the source
once and ingests it into each selected profile, one after the other.
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import httpx
import structlog
from sqlalchemy import select, update
from starlette.concurrency import run_in_threadpool

from ..config import settings
from ..database import AsyncSessionLocal
from ..models.rag import IngestionProfile, Resource, ResourceIngestion
from . import rag_clients, repo_sources
from .chunking import Unit, chunk_unit, page_unit, split_markdown
from .html_sections import fragment_anchors, split_html
from .qa_threads import select_qa_chunks
from .url_safety import UnsafeUrlError, check_fetch_url

logger = structlog.get_logger()

TASK_TIMEOUT_SECONDS = 1800
FETCH_TIMEOUT_SECONDS = 30
MAX_PAGE_BYTES = 10 * 1024 * 1024
MAX_REDIRECTS = 5
MAX_CHUNKS = 5000
MAX_ERROR_CHARS = 500

# Only one ingestion runs at a time, so they don't compete for CPU. Answer tasks and
# compare calls don't take this lock (design 4.8).
_lock = asyncio.Lock()


class FetchError(Exception):
    """A web page could not be fetched. The message is safe to store."""


@dataclass
class SourceFile:
    """One file (or web page) split into units, with what its chunks need."""

    kind: str  # "web", "markdown" or "pdf": picks the profile's chunking entry
    resource_type: str  # Chroma metadata `resource_type`
    file_path: str
    source_url: str
    units: list[Unit]


@dataclass
class Source:
    files: list[SourceFile]
    commit_sha: str | None = None
    notes: list[str] = field(default_factory=list)


@dataclass
class BuiltChunk:
    id: str
    text: str  # sent to the LLM
    embed_text: str
    metadata: dict


# ---------------------------------------------------------------------------
# Uploads
# ---------------------------------------------------------------------------


def save_upload(resource_id: int, kind: str, data: bytes) -> str:
    """Store an upload under `UPLOAD_DIR/{resource_id}/`. The name is fixed."""
    name = {"html": "source.html", "zip": "source.zip"}[kind]
    directory = Path(settings.UPLOAD_DIR) / str(resource_id)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_bytes(data)
    return str(path)


def remove_upload(resource_id: int) -> None:
    shutil.rmtree(Path(settings.UPLOAD_DIR) / str(resource_id), ignore_errors=True)


# ---------------------------------------------------------------------------
# Fetching
# ---------------------------------------------------------------------------


async def fetch_html(url: str) -> bytes:
    """GET a web page. Redirects are followed by hand and every hop is checked."""
    current = url
    try:
        async with httpx.AsyncClient(
            timeout=FETCH_TIMEOUT_SECONDS, follow_redirects=False
        ) as client:
            for _ in range(MAX_REDIRECTS + 1):
                await run_in_threadpool(check_fetch_url, current)
                async with client.stream("GET", current) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            raise FetchError("Redirect without a location")
                        current = urljoin(current, location)
                        continue
                    if response.status_code != 200:
                        raise FetchError(f"HTTP {response.status_code}")
                    content_type = response.headers.get("content-type", "")
                    if content_type.split(";")[0].strip().lower() != "text/html":
                        raise FetchError("Not an HTML page")
                    data = bytearray()
                    async for part in response.aiter_bytes():
                        data.extend(part)
                        if len(data) > MAX_PAGE_BYTES:
                            raise FetchError("The page is larger than 10 MB")
                    return bytes(data)
    except httpx.HTTPError as exc:
        raise FetchError(f"Could not fetch the page ({type(exc).__name__})") from exc
    raise FetchError("Too many redirects")


def _web_source(resource: Resource, html: bytes) -> Source:
    units = split_html(html)
    resource_type = resource.resource_type.lower()
    if resource.origin == "UPLOAD":
        source_url = resource.original_location or ""
    else:
        source_url = urlsplit(resource.url or "")._replace(fragment="").geturl()
    return Source([SourceFile("web", resource_type, "", source_url, units)])


def _repo_web_url(url: str) -> str:
    base = url.strip().split("#", 1)[0].rstrip("/")
    return base.removesuffix(".git").rstrip("/")


def _repo_source(root: Path, resource: Resource, commit_sha: str | None) -> Source:
    """Read the `.md` and `.pdf` files under `root` and split them into units."""
    files, notes = repo_sources.walk_repo(root)
    out: list[SourceFile] = []
    for repo_file in files:
        encoded = quote(repo_file.path, safe="/")
        if resource.origin == "URL":
            base = _repo_web_url(resource.url or "")
            source_url = f"{base}/-/blob/{commit_sha}/{encoded}"
        else:
            base = (resource.original_location or "").rstrip("/")
            source_url = f"{base}/{encoded}"
        if repo_file.kind == "markdown":
            try:
                text = repo_file.abs_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                notes.append(f"{repo_file.path}: skipped (not UTF-8 text)")
                continue
            units = split_markdown(text)
            out.append(
                SourceFile(
                    "markdown", "repo_markdown", repo_file.path, source_url, units
                )
            )
        else:
            try:
                pages = repo_sources.read_pdf_pages(repo_file.abs_path)
            except repo_sources.IngestionSourceError as exc:
                notes.append(f"{repo_file.path}: skipped ({exc})")
                continue
            units = [page_unit(n, text) for n, text in enumerate(pages, start=1)]
            out.append(SourceFile("pdf", "repo_pdf", repo_file.path, source_url, units))
    return Source(out, commit_sha, notes)


def _read_zip_source(zip_path: str, resource: Resource) -> Source:
    tmpdir = Path(tempfile.mkdtemp(prefix="repo-zip-"))
    try:
        repo_sources.extract_zip(Path(zip_path), tmpdir)
        return _repo_source(tmpdir, resource, None)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _read_clone_source(resource: Resource) -> Source:
    root, sha = repo_sources.clone_repo(resource.url or "", settings.GITLAB_TOKEN)
    try:
        return _repo_source(root, resource, sha)
    finally:
        shutil.rmtree(root, ignore_errors=True)


async def fetch_source(resource: Resource) -> Source:
    """Fetch the resource once and split it into units (the same in every profile)."""
    if resource.resource_type in ("SYLLABUS", "SCHEDULE"):
        if resource.origin == "UPLOAD":
            data = await run_in_threadpool(Path(resource.upload_path or "").read_bytes)
        else:
            data = await fetch_html(resource.url or "")
        return await run_in_threadpool(_web_source, resource, data)
    if resource.origin == "UPLOAD":
        return await run_in_threadpool(
            _read_zip_source, resource.upload_path or "", resource
        )
    return await run_in_threadpool(_read_clone_source, resource)


# ---------------------------------------------------------------------------
# Chunks
# ---------------------------------------------------------------------------


async def build_chunks(
    source: Source, profile: IngestionProfile, resource: Resource
) -> list[BuiltChunk]:
    """Run the profile's fallback chunker on every unit and build the chunk metadata."""

    async def embed(texts: list[str]) -> list[list[float]]:
        return await rag_clients.embed(profile.embedding_model, texts)

    built: list[BuiltChunk] = []
    counters: dict[tuple[str, int], int] = {}
    for src in source.files:
        config = profile.chunking[src.kind]
        for unit in src.units:
            for chunk in await chunk_unit(unit, config, embed):
                key = (src.file_path, chunk.page)
                index = counters.get(key, 0)
                counters[key] = index + 1
                start, end = ("", "")
                if src.kind == "web":
                    start, end = fragment_anchors(chunk)
                built.append(
                    BuiltChunk(
                        id=f"r{resource.id}:{src.file_path}:{chunk.page}:{index}",
                        text=chunk.text,
                        embed_text=chunk.text,
                        metadata={
                            "course_id": resource.course_id,
                            "resource_id": resource.id,
                            "resource_type": src.resource_type,
                            "origin": resource.origin,
                            "source_url": src.source_url,
                            "file_path": src.file_path,
                            "commit_sha": source.commit_sha or "",
                            "heading": chunk.heading,
                            "heading_path": chunk.heading_path,
                            "chunk_index": index,
                            "line_start": chunk.line_start,
                            "line_end": chunk.line_end,
                            "page": chunk.page,
                            "fragment_start": start,
                            "fragment_end": end,
                            "question_id": -1,
                            "title": "",
                        },
                    )
                )
                if len(built) > MAX_CHUNKS:
                    raise IngestionError("Too many chunks")
    return built


class IngestionError(Exception):
    """A failure with a message that is safe to store."""


async def _write_chunks(
    profile: IngestionProfile, resource_id: int, chunks: list[BuiltChunk]
) -> None:
    """Embed the chunks, upsert them, then delete the stale IDs (design 4.6.4 step 4)."""
    name = profile.collection_name
    vectors = await rag_clients.embed(
        profile.embedding_model, [c.embed_text for c in chunks]
    )
    old_ids = await rag_clients.list_ids_where(name, {"resource_id": resource_id})
    if chunks:  # ChromaDB rejects an empty upsert
        await rag_clients.upsert_chunks(
            name,
            [c.id for c in chunks],
            vectors,
            [c.text for c in chunks],
            [c.metadata for c in chunks],
        )
    stale = sorted(set(old_ids) - {c.id for c in chunks})
    if stale:
        await rag_clients.delete_ids(name, stale)


# ---------------------------------------------------------------------------
# Status rows
# ---------------------------------------------------------------------------


def safe_error(exc: BaseException) -> str:
    """A short message for the `error` column, without the token."""
    if isinstance(
        exc,
        (
            FetchError,
            IngestionError,
            UnsafeUrlError,
            repo_sources.IngestionSourceError,
        ),
    ):
        message = str(exc)
    else:
        message = f"{type(exc).__name__}: {exc}"
    return repo_sources.scrub_secret(message, settings.GITLAB_TOKEN)[:MAX_ERROR_CHARS]


async def _update_rows(
    resource_id: int, profile_ids: list[int], **fields: object
) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ResourceIngestion)
            .where(
                ResourceIngestion.resource_id == resource_id,
                ResourceIngestion.profile_id.in_(profile_ids),
            )
            .values(**fields)
        )
        await db.commit()


async def _fail_unfinished(
    resource_id: int, profile_ids: list[int], error: str
) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(
            update(ResourceIngestion)
            .where(
                ResourceIngestion.resource_id == resource_id,
                ResourceIngestion.profile_id.in_(profile_ids),
                ResourceIngestion.status.in_(("PENDING", "RUNNING")),
            )
            .values(status="FAILED", error=error[:MAX_ERROR_CHARS], finished_at=_now())
        )
        await db.commit()


def _now() -> datetime:
    return datetime.utcnow()


# ---------------------------------------------------------------------------
# The task
# ---------------------------------------------------------------------------


async def ingest_task(resource_id: int, profile_ids: list[int]) -> None:
    """Ingest one resource into the given profiles (design 4.6.4)."""
    async with _lock:
        try:
            async with asyncio.timeout(TASK_TIMEOUT_SECONDS) as limit:
                await _run(resource_id, profile_ids)
        except TimeoutError:
            # Only our own limit means "Timed out"; an inner TimeoutError is a failure.
            message = "Timed out" if limit.expired() else "A service timed out"
            logger.warning("ingestion_task_timeout", resource_id=resource_id)
            await _fail_unfinished(resource_id, profile_ids, message)
        except Exception as exc:  # the lock must always be released
            logger.exception("ingestion_task_failed", resource_id=resource_id)
            await _fail_unfinished(resource_id, profile_ids, safe_error(exc))


async def _run(resource_id: int, profile_ids: list[int]) -> None:
    async with AsyncSessionLocal() as db:
        resource = await db.get(Resource, resource_id)
        if resource is None:
            return
        found = (
            await db.scalars(
                select(IngestionProfile).where(
                    IngestionProfile.id.in_(profile_ids),
                    IngestionProfile.course_id == resource.course_id,
                )
            )
        ).all()
        by_id = {p.id: p for p in found}
        if len(by_id) != len(set(profile_ids)):
            return  # a profile is gone: stop without writing anything
        profiles = [by_id[i] for i in profile_ids]
        await db.execute(
            update(ResourceIngestion)
            .where(
                ResourceIngestion.resource_id == resource_id,
                ResourceIngestion.profile_id.in_(profile_ids),
            )
            .values(
                status="RUNNING",
                error=None,
                started_at=_now(),
                finished_at=None,
            )
        )
        await db.commit()
        db.expunge_all()  # use the rows as plain data; no session stays open

    is_qa = resource.resource_type == "HISTORICAL_QA"
    source: Source | None = None
    if not is_qa:
        try:
            source = await fetch_source(resource)
        except Exception as exc:
            logger.warning("ingestion_fetch_failed", resource_id=resource_id)
            await _fail_unfinished(resource_id, profile_ids, safe_error(exc))
            return
        if not any(unit.lines for f in source.files for unit in f.units):
            reason = "; ".join(["No text found", *source.notes])
            await _fail_unfinished(resource_id, profile_ids, reason)
            return

    for profile in profiles:
        try:
            if is_qa:
                chunks = await _qa_chunks(resource)
            else:
                assert source is not None
                chunks = await build_chunks(source, profile, resource)
            await _write_chunks(profile, resource_id, chunks)
            await _update_rows(
                resource_id,
                [profile.id],
                status="SUCCEEDED",
                chunk_count=len(chunks),
                commit_sha=source.commit_sha if source else None,
                error="; ".join(source.notes)[:MAX_ERROR_CHARS]
                if source and source.notes
                else None,
                finished_at=_now(),
            )
        except Exception as exc:
            logger.warning(
                "ingestion_profile_failed",
                resource_id=resource_id,
                profile=profile.name,
            )
            await _update_rows(
                resource_id,
                [profile.id],
                status="FAILED",
                error=safe_error(exc),
                finished_at=_now(),
            )


async def _qa_chunks(resource: Resource) -> list[BuiltChunk]:
    async with AsyncSessionLocal() as db:
        threads = await select_qa_chunks(db, resource.course_id, resource.id)
    return [BuiltChunk(t.id, t.document, t.embed_text, t.metadata) for t in threads]
