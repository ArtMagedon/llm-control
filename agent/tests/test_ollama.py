import json

import httpx
import pytest

from llm_agent.ollama import OllamaClient


@pytest.mark.asyncio
async def test_activate_unloads_old_model_without_streaming_and_uses_long_timeout():
    requests = []

    async def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content) if request.content else {}
        requests.append((request.method, request.url.path, payload, request.extensions["timeout"]))
        if request.method == "GET" and request.url.path == "/api/ps":
            models = [{"name": "old-model:latest"}] if len([
                item for item in requests if item[0] == "GET" and item[1] == "/api/ps"
            ]) == 1 else [{"name": "new-model:latest"}]
            return httpx.Response(200, json={"models": models})
        return httpx.Response(200, json={"response": "", "done": True})

    client = OllamaClient("http://ollama.test")
    await client.close()
    client.client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        timeout=client.request_timeout,
        trust_env=False,
    )
    try:
        result = await client.activate("new-model:latest")
    finally:
        await client.close()

    generate_requests = [item for item in requests if item[0] == "POST" and item[1] == "/api/generate"]
    assert len(generate_requests) == 2
    old_payload, old_timeout = generate_requests[0][2], generate_requests[0][3]
    new_payload, new_timeout = generate_requests[1][2], generate_requests[1][3]
    assert old_payload == {
        "model": "old-model:latest", "prompt": "", "keep_alive": 0, "stream": False
    }
    assert new_payload == {
        "model": "new-model:latest", "prompt": "", "keep_alive": "5m", "stream": False
    }
    assert old_timeout["read"] == 1800.0
    assert new_timeout["read"] == 1800.0
    assert result["active_model"] == "new-model:latest"


@pytest.mark.asyncio
async def test_chat_stream_has_no_short_read_timeout():
    captured = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured.update(request.extensions["timeout"])
        return httpx.Response(200, content=b'{"message":{"content":"ok"},"done":true}\n')

    client = OllamaClient("http://ollama.test")
    await client.close()
    client.client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        timeout=client.request_timeout,
        trust_env=False,
    )
    try:
        parts = [part async for part in client.chat_stream({
            "model": "test:latest",
            "messages": [{"role": "user", "content": "test"}],
        })]
    finally:
        await client.close()

    assert parts == [{"message": {"content": "ok"}, "done": True}]
    assert captured["connect"] == 5.0
    assert captured["read"] is None



@pytest.mark.asyncio
async def test_json_without_override_uses_default_timeout():
    captured = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured.update(request.extensions["timeout"])
        return httpx.Response(200, json={"ok": True})

    client = OllamaClient("http://ollama.test")
    await client.close()
    client.client = httpx.AsyncClient(
        transport=httpx.MockTransport(handler),
        timeout=client.request_timeout,
        trust_env=False,
    )
    try:
        result = await client.json("GET", "/api/version")
    finally:
        await client.close()

    assert result == {"ok": True}
    assert captured["connect"] == 5.0
    assert captured["read"] == 60.0
