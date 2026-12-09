"""
Unit tests for the Infinity and Ollama HTTP clients in rag_clients.

The services are replaced by an httpx.MockTransport. No Docker stack required.

Run with:
    cd tests/unit && pytest test_rag_clients.py -v
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.common.exceptions import ModelNotAvailableError, ServiceUnavailableError
from app.services import rag_clients


@pytest.fixture
def mock_service(monkeypatch):
    """Route every client request to `handler`; return the list of requests seen."""
    seen: list[httpx.Request] = []

    def install(handler):
        def record(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return handler(request)

        def client(base_url: str, timeout: float) -> httpx.AsyncClient:
            return httpx.AsyncClient(
                base_url=base_url,
                timeout=timeout,
                transport=httpx.MockTransport(record),
            )

        monkeypatch.setattr(rag_clients, "_client", client)
        return seen

    return install


async def test_embed_batches_and_keeps_input_order(mock_service):
    def handler(request):
        texts = json.loads(request.content)["input"]
        # Return the items in reverse order: the client must sort them by index.
        data = [{"index": i, "embedding": [float(len(t))]} for i, t in enumerate(texts)]
        return httpx.Response(200, json={"data": list(reversed(data))})

    seen = mock_service(handler)
    texts = ["x" * n for n in range(1, 21)]

    vectors = await rag_clients.embed("m", texts)

    assert vectors == [[float(n)] for n in range(1, 21)]
    assert [len(json.loads(r.content)["input"]) for r in seen] == [16, 4]


async def test_embed_unknown_model_is_model_not_available(mock_service):
    mock_service(lambda r: httpx.Response(400, json={"detail": "unknown model"}))

    with pytest.raises(ModelNotAvailableError):
        await rag_clients.embed("nope", ["hi"])


async def test_unreachable_service_is_service_unavailable(mock_service):
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    mock_service(handler)

    with pytest.raises(ServiceUnavailableError):
        await rag_clients.list_embedding_models()
    with pytest.raises(ServiceUnavailableError):
        await rag_clients.list_generation_models()


async def test_server_error_is_service_unavailable(mock_service):
    mock_service(lambda r: httpx.Response(500, text="out of memory"))

    with pytest.raises(ServiceUnavailableError):
        await rag_clients.chat("qwen2.5:1.5b", "system", "user")


async def test_list_models(mock_service):
    def handler(request):
        if request.url.path == "/models":
            return httpx.Response(200, json={"data": [{"id": "a"}, {"id": "b"}]})
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:1.5b"}]})

    mock_service(handler)

    assert await rag_clients.list_embedding_models() == ["a", "b"]
    assert await rag_clients.list_generation_models() == ["qwen2.5:1.5b"]


async def test_chat_request_and_trimmed_reply(mock_service):
    seen = mock_service(
        lambda r: httpx.Response(200, json={"message": {"content": "  Answer.\n"}})
    )

    reply = await rag_clients.chat("qwen2.5:1.5b", "be careful", "question")

    body = json.loads(seen[0].content)
    assert reply == "Answer."
    assert body["stream"] is False
    assert body["options"] == {
        "temperature": 0,
        "seed": 42,
        "num_ctx": 8192,
        "num_predict": 512,
    }
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


async def test_chat_missing_model_is_model_not_available(mock_service):
    mock_service(lambda r: httpx.Response(404, json={"error": "model not found"}))

    with pytest.raises(ModelNotAvailableError):
        await rag_clients.chat("missing:1b", "s", "u")


def test_collection_name():
    assert rag_clients.collection_name(3, "sliding-window") == "c3-sliding-window"
