import json
import time

from app import main


class FakeImportAgent:
    online = True
    snapshot = {"ollama_available": True}

    async def request(self, command, payload=None, timeout=30, on_progress=None):
        assert command == "model.import.transfer"
        assert payload["name"] == "sample-model:latest"
        assert payload["filename"] == "sample.gguf"
        assert len(payload["sha256"]) == 64
        assert payload["options"]["parameters"]["num_ctx"] == 8192
        assert payload["options"]["system"] == "Be concise"
        return {"ok": True, "name": payload["name"]}


def test_browser_upload_reads_model_name_from_multipart_form(client, monkeypatch):
    client.post("/api/auth/login", json={
        "username": main.settings.admin_username,
        "password": main.settings.admin_password,
    })
    monkeypatch.setattr(main, "agent_manager", FakeImportAgent())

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
