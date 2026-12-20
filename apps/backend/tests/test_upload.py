import json
import time
from pathlib import Path

from app import main


class FakeImportOllama:
    async def refresh_status(self):
        return True

    async def close(self):
        return None

    async def request(self, command, payload=None, timeout=30, on_progress=None):
        assert command == "model.import.file"
        assert payload["name"] == "sample-model:latest"
        assert payload["options"]["parameters"]["num_ctx"] == 8192
        assert payload["options"]["system"] == "Be concise"
        path = Path(payload["path"])
        assert path.is_file()
        assert path.read_bytes().startswith(b"GGUF")
        return {"name": payload["name"], "size": path.stat().st_size}


def test_browser_upload_passes_gguf_to_local_ollama(client, monkeypatch):
    client.post("/api/auth/login", json={
        "username": main.settings.admin_username,
        "password": main.settings.admin_password,
    })
    monkeypatch.setattr(main, "ollama_manager", FakeImportOllama())

    response = client.post(
        "/api/models/import/upload",
        data={
            "name": "sample-model:latest",
            "options": json.dumps({"parameters": {"num_ctx": 8192}, "system": "Be concise"}),
        },
        files={"file": ("sample.gguf", b"GGUF" + b"\x00" * 2048, "application/octet-stream")},
    )

    assert response.status_code == 202
    job_id = response.json()["job_id"]

    job = None
    for _ in range(100):
        job_response = client.get("/api/models/import/jobs/" + job_id)
        assert job_response.status_code == 200
        job = job_response.json()
        if job["status"] in {"completed", "failed", "cancelled"}:
            break
        time.sleep(0.01)

    assert job is not None
    assert job["status"] == "completed"
    assert job["result"]["name"] == "sample-model:latest"
