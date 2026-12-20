import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import settings
from app.database import db
from app.main import app
from app.ollama import ollama_manager


@pytest.fixture
def client(tmp_path, monkeypatch):
    async def ollama_offline() -> bool:
        ollama_manager.online = False
        ollama_manager.snapshot = {"ollama_available": False, "ollama": {}}
        return False

    monkeypatch.setattr(ollama_manager, "refresh_status", ollama_offline)
    monkeypatch.setattr(settings, "admin_password", "test-password-longer-than-fourteen")
    monkeypatch.setattr(settings, "cookie_secure", False)
    monkeypatch.setattr(settings, "session_ttl_seconds", 3600)
    db.path = str(tmp_path / "test.db")
    main.login_failures.clear()
    with TestClient(app) as test_client:
        yield test_client
