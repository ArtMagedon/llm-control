from app import main
from app.database import db


class FakeAgent:
    online = True
    snapshot = {}

    async def stream(self, command, payload, timeout=30):
        assert command == "ollama.chat"
        assert payload["model"] == "local-test:latest"
        assert payload["options"]["temperature"] == 0.4
        yield {"message": {"content": "Hello"}}
        yield {"done": True, "prompt_eval_count": 2, "eval_count": 1}


def test_streaming_openai_chat_gateway(client, monkeypatch):
    client.post("/api/auth/login", json={
        "username": main.settings.admin_username,
        "password": main.settings.admin_password,
    })
    created = client.post("/api/tokens", json={"name": "gateway-test"}).json()
    token = created["token"]
    db.set_setting("active_model", "local-test:latest")
    monkeypatch.setattr(main, "agent_manager", FakeAgent())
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
    assert "data: [DONE]" in response.text


def test_non_streaming_openai_chat_gateway(client, monkeypatch):
    client.post("/api/auth/login", json={
        "username": main.settings.admin_username,
        "password": main.settings.admin_password,
    })
    token = client.post("/api/tokens", json={"name": "gateway-test"}).json()["token"]
    db.set_setting("active_model", "local-test:latest")
    monkeypatch.setattr(main, "agent_manager", FakeAgent())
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
