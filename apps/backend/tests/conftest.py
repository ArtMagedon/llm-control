import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.database import db
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "agent_token", "agent-secret-that-is-long-enough-for-tests-123")
    monkeypatch.setattr(settings, "admin_password", "test-password-longer-than-fourteen")
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "session_ttl_seconds", 3600)
    monkeypatch.setattr(settings, "wake_mac", "")
    db.path = str(tmp_path / "test.db")
    with TestClient(app) as test_client:
        yield test_client
