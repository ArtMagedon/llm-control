import json

import httpx
import pytest

from app.ollama import OllamaCommandError, OllamaManager


@pytest.mark.asyncio
async def test_refresh_status_and_tags_use_ollama_http_api():
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.5.7"})
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
        return httpx.Response(404)

    manager = OllamaManager()
    manager.client = httpx.AsyncClient(
        base_url="http://ollama.test",
        transport=httpx.MockTransport(handler),
    )
    try:
        assert await manager.refresh_status() is True
        assert manager.online is True
        assert manager.snapshot["ollama"]["version"] == "0.5.7"
        result = await manager.tags()
        assert result["models"][0]["name"] == "qwen3:8b"
    finally:
        await manager.close()


@pytest.mark.asyncio
async def test_refresh_status_marks_ollama_offline_on_connection_error():
    manager = OllamaManager()
    manager.client = httpx.AsyncClient(
        base_url="http://ollama.test",
        transport=httpx.MockTransport(
            lambda request: (_ for _ in ()).throw(httpx.ConnectError("unavailable"))
        ),
    )
    try:
        assert await manager.refresh_status() is False
        assert manager.online is False
        assert manager.snapshot["ollama_available"] is False
    finally:
        await manager.close()


@pytest.mark.asyncio
async def test_chat_stream_decodes_ollama_ndjson():
    events = [
        {"message": {"content": "Hello"}, "done": False},
        {"message": {"content": " world"}, "done": False},
        {"done": True, "prompt_eval_count": 3, "eval_count": 2},
    ]

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["stream"] is True
        body = "".join(json.dumps(item) + "\n" for item in events)
        return httpx.Response(200, content=body.encode())

    manager = OllamaManager()
    manager.online = True
    manager.client = httpx.AsyncClient(
        base_url="http://ollama.test",
        transport=httpx.MockTransport(handler),
    )
    try:
        parts = [
            item async for item in manager.stream(
                "ollama.chat",
                {"model": "qwen3:8b", "messages": [{"role": "user", "content": "Hi"}]},
            )
        ]
        assert [item.get("message", {}).get("content") for item in parts[:2]] == ["Hello", " world"]
        assert parts[-1]["done"] is True
    finally:
        await manager.close()


def test_remote_url_validation_rejects_loopback_and_private_hosts():
    with pytest.raises(OllamaCommandError):
        OllamaManager.validate_public_url("http://127.0.0.1:11434/api/tags")
    with pytest.raises(OllamaCommandError):
        OllamaManager.validate_public_url("file:///C:/Windows/win.ini")
