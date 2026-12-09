"""Thin clients for the RAG services: Infinity (embeddings), Ollama (generation)
and ChromaDB (vector store).

Infinity and Ollama use `httpx.AsyncClient`. The ChromaDB client is synchronous,
so every call to it runs in the threadpool (design doc 4.3.3).

Unreachable services raise `ServiceUnavailableError` (503). A generation model
that Ollama doesn't have raises `ModelNotAvailableError` (422).
"""

from __future__ import annotations

import threading
from typing import Any

import chromadb
import httpx
import structlog
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings as ChromaSettings
from chromadb.errors import NotFoundError as ChromaNotFoundError
from starlette.concurrency import run_in_threadpool

from ..common.exceptions import ModelNotAvailableError, ServiceUnavailableError
from ..config import settings

logger = structlog.get_logger()

EMBED_BATCH_SIZE = 16
INGEST_EMBED_TIMEOUT = 300.0
QUERY_EMBED_TIMEOUT = 60.0
CHAT_TIMEOUT = 150.0
LIST_TIMEOUT = 10.0


def _client(base_url: str, timeout: float) -> httpx.AsyncClient:
    # One client per call. Tests replace this function to inject a mock transport.
    return httpx.AsyncClient(base_url=base_url, timeout=timeout)


async def _request(
    service: str, base_url: str, method: str, path: str, timeout: float, **kwargs
) -> httpx.Response:
    try:
        async with _client(base_url, timeout) as client:
            response = await client.request(method, path, **kwargs)
    except httpx.TransportError as exc:
        logger.warning("rag_service_unreachable", service=service, error=repr(exc))
        raise ServiceUnavailableError(f"{service} is not reachable") from exc
    if response.status_code >= 500:
        logger.warning(
            "rag_service_error",
            service=service,
            status=response.status_code,
            body=response.text[:500],
        )
        raise ServiceUnavailableError(f"{service} returned {response.status_code}")
    return response


# --- Infinity ---------------------------------------------------------------


async def list_embedding_models() -> list[str]:
    """Model IDs Infinity serves (`GET /models`)."""
    response = await _request(
        "Infinity", settings.INFINITY_URL, "GET", "/models", LIST_TIMEOUT
    )
    response.raise_for_status()
    return [m["id"] for m in response.json()["data"]]


async def embed(
    model: str, texts: list[str], *, timeout: float = INGEST_EMBED_TIMEOUT
) -> list[list[float]]:
    """Embed `texts` with `model`, in batches of EMBED_BATCH_SIZE, in input order.

    Use `timeout=QUERY_EMBED_TIMEOUT` for a single query text.
    """
    vectors: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start : start + EMBED_BATCH_SIZE]
        response = await _request(
            "Infinity",
            settings.INFINITY_URL,
            "POST",
            "/embeddings",
            timeout,
            json={"model": model, "input": batch},
        )
        if response.status_code in (400, 404, 422):
            raise ModelNotAvailableError(
                f"Infinity rejected embedding model '{model}': {response.text[:200]}"
            )
        response.raise_for_status()
        data = sorted(response.json()["data"], key=lambda d: d["index"])
        vectors.extend(d["embedding"] for d in data)
    return vectors


# --- Ollama -----------------------------------------------------------------


async def list_generation_models() -> list[str]:
    """Model tags pulled into Ollama (`GET /api/tags`), e.g. `qwen2.5:1.5b`."""
    response = await _request(
        "Ollama", settings.OLLAMA_URL, "GET", "/api/tags", LIST_TIMEOUT
    )
    response.raise_for_status()
    return [m["name"] for m in response.json()["models"]]


async def chat(model: str, system: str, user: str) -> str:
    """One non-streaming chat turn. Returns the reply text, trimmed.

    Never pulls a model: a model Ollama doesn't have raises ModelNotAvailableError.
    """
    response = await _request(
        "Ollama",
        settings.OLLAMA_URL,
        "POST",
        "/api/chat",
        CHAT_TIMEOUT,
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            # Ollama silently cuts an over-long prompt from the start, where the
            # guardrail is, so the context size is set explicitly (doc 4.3.2).
            "options": {
                "temperature": 0,
                "seed": 42,
                "num_ctx": 8192,
                "num_predict": 512,
            },
        },
    )
    if response.status_code == 404:
        raise ModelNotAvailableError(f"Ollama has no model '{model}'")
    response.raise_for_status()
    return response.json()["message"]["content"].strip()


# --- ChromaDB ---------------------------------------------------------------

_chroma: ClientAPI | None = None
_chroma_lock = threading.Lock()


def collection_name(course_id: int, profile_name: str) -> str:
    return f"c{course_id}-{profile_name}"


def _get_chroma() -> ClientAPI:
    # HttpClient connects when it is created, so build it on first use and
    # retry on the next call if ChromaDB was down.
    global _chroma
    with _chroma_lock:
        if _chroma is None:
            try:
                _chroma = chromadb.HttpClient(
                    host=settings.CHROMA_HOST,
                    port=settings.CHROMA_PORT,
                    settings=ChromaSettings(anonymized_telemetry=False),
                )
            except ValueError as exc:
                logger.warning("rag_service_unreachable", service="ChromaDB")
                raise ServiceUnavailableError("ChromaDB is not reachable") from exc
        return _chroma


def _call_chroma(fn, *args, **kwargs) -> Any:
    """Run fn(client, ...) and map connection failures to ServiceUnavailableError."""
    global _chroma
    client = _get_chroma()
    try:
        return fn(client, *args, **kwargs)
    except httpx.TransportError as exc:
        with _chroma_lock:
            _chroma = None
        logger.warning("rag_service_unreachable", service="ChromaDB", error=repr(exc))
        raise ServiceUnavailableError("ChromaDB is not reachable") from exc


def _get_collection(client: ClientAPI, name: str) -> Collection | None:
    try:
        return client.get_collection(name)
    except ChromaNotFoundError:
        return None


async def create_collection(name: str, embedding_model: str, profile_id: int) -> None:
    """Create the collection with cosine distance (similarity = 1 - distance)."""
    metadata = {
        "hnsw:space": "cosine",
        "embedding_model": embedding_model,
        "profile_id": profile_id,
    }

    def run(client: ClientAPI) -> None:
        client.get_or_create_collection(name, metadata=metadata)

    await run_in_threadpool(_call_chroma, run)


async def delete_collection(name: str) -> None:
    """Delete the collection. A missing collection is not an error."""

    def run(client: ClientAPI) -> None:
        try:
            client.delete_collection(name)
        except ChromaNotFoundError:
            pass

    await run_in_threadpool(_call_chroma, run)


async def count(name: str) -> int:
    """Number of chunks in the collection; 0 if it doesn't exist."""

    def run(client: ClientAPI) -> int:
        collection = _get_collection(client, name)
        return collection.count() if collection else 0

    return await run_in_threadpool(_call_chroma, run)


async def add_chunks(
    name: str,
    ids: list[str],
    embeddings: list[list[float]],
    documents: list[str],
    metadatas: list[dict],
) -> None:
    """Add chunks to an existing collection. A missing collection raises NotFoundError
    from ChromaDB: create it with create_collection first."""

    def run(client: ClientAPI) -> None:
        client.get_collection(name).add(
            ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas
        )

    await run_in_threadpool(_call_chroma, run)


async def list_ids_where(name: str, where: dict) -> list[str]:
    """IDs of the chunks that match `where`. A missing collection returns []."""

    def run(client: ClientAPI) -> list[str]:
        collection = _get_collection(client, name)
        if collection is None:
            return []
        return collection.get(where=where, include=[])["ids"]

    return await run_in_threadpool(_call_chroma, run)


async def upsert_chunks(
    name: str,
    ids: list[str],
    embeddings: list[list[float]],
    documents: list[str],
    metadatas: list[dict],
) -> None:
    """Upsert chunks into an existing collection, in batches that ChromaDB accepts.

    Unlike get_or_create_collection, this never recreates a collection that was deleted
    while a task ran: a missing collection raises ChromaDB's NotFoundError.
    """

    def run(client: ClientAPI) -> None:
        collection = client.get_collection(name)
        step = client.get_max_batch_size()
        for start in range(0, len(ids), step):
            end = start + step
            collection.upsert(
                ids=ids[start:end],
                embeddings=embeddings[start:end],
                documents=documents[start:end],
                metadatas=metadatas[start:end],
            )

    await run_in_threadpool(_call_chroma, run)


async def delete_ids(name: str, ids: list[str]) -> None:
    """Delete chunks by ID, in batches. A missing collection is a no-op."""

    def run(client: ClientAPI) -> None:
        collection = _get_collection(client, name)
        if collection is None:
            return
        step = client.get_max_batch_size()
        for start in range(0, len(ids), step):
            collection.delete(ids=ids[start : start + step])

    await run_in_threadpool(_call_chroma, run)


async def delete_where(name: str, where: dict) -> None:
    """Delete the chunks that match `where`. A missing collection is a no-op."""

    def run(client: ClientAPI) -> None:
        collection = _get_collection(client, name)
        if collection is not None:
            collection.delete(where=where)

    await run_in_threadpool(_call_chroma, run)


async def query(name: str, embedding: list[float], n_results: int) -> list[dict]:
    """Nearest chunks to `embedding`, best first.

    Returns `[{"id", "text", "metadata", "similarity_score"}]`, where
    similarity_score = 1 - cosine distance. A missing collection returns [].
    """

    def run(client: ClientAPI) -> list[dict]:
        collection = _get_collection(client, name)
        if collection is None:
            return []
        result = collection.query(
            query_embeddings=[embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
        return [
            {
                "id": chunk_id,
                "text": text,
                "metadata": metadata,
                "similarity_score": 1.0 - distance,
            }
            for chunk_id, text, metadata, distance in zip(
                result["ids"][0],
                result["documents"][0],
                result["metadatas"][0],
                result["distances"][0],
            )
        ]

    return await run_in_threadpool(_call_chroma, run)
