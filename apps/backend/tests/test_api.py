from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import db
from app import main
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    async def ollama_offline() -> bool:
        main.ollama_manager.online = False
        main.ollama_manager.snapshot = {"ollama_available": False, "ollama": {}}
        return False

    monkeypatch.setattr(main.ollama_manager, "refresh_status", ollama_offline)
    monkeypatch.setattr(settings, "admin_password", "test-password-longer-than-fourteen")
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "session_ttl_seconds", 3600)
    db.path = str(tmp_path / "test.db")
    main.login_failures.clear()
    with TestClient(app) as test_client:
        yield test_client


def login(client):
    response = client.post("/api/auth/login", json={
        "username": settings.admin_username,
        "password": settings.admin_password,
    })
    assert response.status_code == 200
    return response


def create_token(client):
    response = client.post("/api/tokens", json={"name": "test-client"})
    assert response.status_code == 200
    return response.json()["token"]


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_admin_routes_require_login(client):
    response = client.get("/api/system/status")
    assert response.status_code == 401


def test_login_rejects_bad_credentials(client):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert response.status_code == 401


def test_login_and_offline_status(client):
    login(client)
    response = client.get("/api/system/status")
    assert response.status_code == 200
    assert response.json()["status"] == "OFFLINE"


def test_csrf_origin_is_checked(client):
    response = client.post(
        "/api/auth/login",
        headers={"Origin": "https://attacker.example"},
        json={"username": "admin", "password": settings.admin_password},
    )
    assert response.status_code == 403


def test_api_token_is_required(client):
    response = client.get("/v1/models")
    assert response.status_code == 401


def test_token_creation_and_openai_models(client):
    login(client)
    token = create_token(client)
    response = client.get("/v1/models", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 200
    assert response.json()["object"] == "list"


def test_disabled_token_is_rejected(client):
    login(client)
    created = client.post("/api/tokens", json={"name": "test-client"})
    token = created.json()["token"]
    token_id = created.json()["id"]
    disabled = client.put(f"/api/tokens/{token_id}/status", json={"enabled": False})
    assert disabled.status_code == 200
    response = client.get("/v1/models", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 401


def test_revoked_token_is_rejected(client):
    login(client)
    created = client.post("/api/tokens", json={"name": "test-client"})
    token = created.json()["token"]
    client.delete(f"/api/tokens/{created.json()['id']}")
    response = client.get("/v1/models", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 401


def test_gateway_reports_offline_node(client):
    login(client)
    token = create_token(client)
    db.set_setting("active_model", "local-test:latest")
    response = client.post(
        "/v1/chat/completions",
        headers={"Authorization": "Bearer " + token},
        json={"model": "local-test:latest", "messages": [{"role": "user", "content": "test"}]},
    )
    assert response.status_code == 503
    assert response.json()["error"]["type"] == "ollama_unavailable"


def test_model_config_can_be_edited_while_offline(client):
    login(client)
    response = client.put(
        "/api/models/local-test/config",
        json={"parameters": {"temperature": 0.3, "num_ctx": 8192}},
    )
    assert response.status_code == 200
    stored = client.get("/api/models/local-test/config")
    assert stored.status_code == 200
    assert stored.json()["parameters"]["temperature"] == 0.3


def test_invalid_generation_config_is_rejected(client):
    login(client)
    response = client.put("/api/settings", json={
        "generation_defaults": {"temperature": 9.0}
    })
    assert response.status_code == 422


def test_status_reports_native_ollama_unavailable(client):
    login(client)
    response = client.get("/api/system/status")
    assert response.status_code == 200
    assert response.json()["status"] == "OFFLINE"
    assert response.json()["snapshot"]["ollama_available"] is False


def test_password_can_be_changed(client):
    login(client)
    response = client.post("/api/auth/password", json={
        "current_password": settings.admin_password,
        "new_password": "different-long-password-123",
    })
    assert response.status_code == 200
    client.post("/api/auth/logout")
    login_response = client.post("/api/auth/login", json={
        "username": settings.admin_username,
        "password": "different-long-password-123",
    })
    assert login_response.status_code == 200



def test_login_rate_limit_is_applied_to_local_client(client):
    for index in range(5):
        response = client.post(
            "/api/auth/login",
            headers={"X-Real-IP": f"203.0.113.{index + 1}"},
            json={"username": "admin", "password": "wrong"},
        )
        assert response.status_code == 401

    blocked = client.post(
        "/api/auth/login",
        headers={"X-Real-IP": "198.51.100.99"},
        json={"username": "admin", "password": "wrong"},
    )
    assert blocked.status_code == 429


def test_api_token_expiry_is_enforced(client):
    login(client)
    expires_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    created = client.post(
        "/api/tokens",
        json={"name": "temporary-token", "expires_at": expires_at},
    )
    assert created.status_code == 200
    token = created.json()["token"]

    expired_at = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    with db.connect() as connection:
        connection.execute(
            "UPDATE api_tokens SET expires_at=? WHERE id=?",
            (expired_at, created.json()["id"]),
        )

    response = client.get("/v1/models", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 401
    assert response.json()["detail"] == "API token expired"


def test_api_token_creation_rejects_expiry_in_the_past(client):
    login(client)
    expires_at = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    response = client.post(
        "/api/tokens",
        json={"name": "already-expired", "expires_at": expires_at},
    )
    assert response.status_code == 422
