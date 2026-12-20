import asyncio
import json

import pytest

from app import main
from app.database import db


class FakeOllama:
    online = True
    snapshot = {"ollama_available": True}

    async def refresh_status(self):
        return True

    async def close(self):
        return None

    async def stream(self, command, payload, timeout=30):
        assert command == "ollama.chat"
        assert payload["model"] == "local-test:latest"
        assert payload["options"]["temperature"] == 0.4
        yield {"message": {"content": "Hello"}}
        yield {"done": True, "prompt_eval_count": 2, "eval_count": 1}


class FakeToolOllama:
    calls = 0

    async def stream(self, command, payload, timeout=30):
        self.calls += 1
        assert command == "ollama.chat"
        yield {
            "message": {
                "tool_calls": [
                    {"function": {"name": "read_file", "arguments": {"path": "README.md"}}}
                ]
            },
            "done": True,
        }


def login_and_token(client):
    client.post("/api/auth/login", json={
        "username": main.settings.admin_username,
        "password": main.settings.admin_password,
    })
    return client.post("/api/tokens", json={"name": "gateway-test"}).json()["token"]


def test_streaming_openai_chat_gateway(client, monkeypatch):
    token = login_and_token(client)
    db.set_setting("active_model", "local-test:latest")
    monkeypatch.setattr(main, "ollama_manager", FakeOllama())
    response = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer " + token},
        json={
            "model": "local-test:latest",
            "messages": [{"role": "user", "content": "Say hello"}],
            "temperature": 0.4,
            "stream": True,
        },
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert '"content": "Hello"' in response.text
    assert '"finish_reason": "stop"' in response.text
    assert "data: [DONE]" in response.text


@pytest.mark.asyncio
async def test_streaming_tool_calls_are_emitted_from_final_ollama_chunk(monkeypatch):
    fake_agent = FakeToolOllama()
    fake_agent.calls = 0
    monkeypatch.setitem(main.ollama_stream.__globals__, "ollama_manager", fake_agent)
    monkeypatch.setitem(main.ollama_stream.__globals__, "generation_lock", asyncio.Lock())
    request = main.ChatRequest(
        model="local-test:latest",
        messages=[{"role": "user", "content": "Read README.md"}],
        tools=[{
            "type": "function",
            "function": {"name": "read_file", "parameters": {"type": "object"}},
        }],
        stream=True,
    )
    chunks = [chunk async for chunk in main.ollama_stream("local-test:latest", request)]
    events = [
        json.loads(line[6:])
        for chunk in chunks
        for line in chunk.splitlines()
        if line.startswith("data: ") and line[6:] != "[DONE]"
    ]
    assert fake_agent.calls == 1
    tool_events = [
        event for event in events
        if event.get("choices", [{}])[0].get("delta", {}).get("tool_calls")
    ]
    assert tool_events, "No tool-call chunk in stream: " + repr(chunks)
    call = tool_events[0]["choices"][0]["delta"]["tool_calls"][0]
    assert call["function"]["name"] == "read_file"
    assert json.loads(call["function"]["arguments"]) == {"path": "README.md"}
    assert any(
        event.get("choices", [{}])[0].get("finish_reason") == "tool_calls"
        for event in events
    )


def test_non_streaming_openai_chat_gateway(client, monkeypatch):
    token = login_and_token(client)
    db.set_setting("active_model", "local-test:latest")
    monkeypatch.setattr(main, "ollama_manager", FakeOllama())
    response = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer " + token},
        json={
            "model": "local-test:latest",
            "messages": [{"role": "user", "content": "Say hello"}],
            "temperature": 0.4,
            "stream": False,
        },
    )
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "Hello"
