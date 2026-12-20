import asyncio
import json
import logging
import os
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

from .ollama import OllamaCommandError, OllamaUnavailable, ollama_manager
from .config import settings
from .database import db, utc_now
from .schemas import ActivateRequest, HuggingFaceFilesRequest, LoginRequest, ModelImportOptions, TokenCreateRequest, UrlImportRequest
from .security import bootstrap_admin, create_session, digest, hash_password, require_admin, require_api_token, require_same_origin, revoke_session, verify_password

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("llm-control")
app = FastAPI(title="LLM Control API", version="0.1.0")
upload_dir = Path(settings.uploads_path)
upload_dir.mkdir(parents=True, exist_ok=True)
generation_lock = asyncio.Lock()
background_tasks: set[asyncio.Task] = set()
import_tasks: dict[str, asyncio.Task] = {}
login_failures: dict[str, list[float]] = {}


def start_import_job(
    kind: str,
    command: str,
    payload: dict[str, Any],
    cleanup_path: Path | None = None,
) -> str:
    job_id = uuid.uuid4().hex
    db.create_import_job(job_id, kind)

    async def runner() -> None:
        db.update_import_job(job_id, status="running", progress={"status": "starting"})
        try:
            async with generation_lock:
                result = await ollama_manager.request(
                    command,
                    payload,
                    settings.generation_timeout_seconds,
                    on_progress=lambda progress: db.update_import_job(
                        job_id, status="running", progress=progress
                    ),
                )
            db.update_import_job(job_id, status="completed", result=result, finished=True)
            db.log("model.import." + kind, job_id)
        except asyncio.CancelledError:
            db.update_import_job(
                job_id,
                status="cancelled",
                error="Import cancelled by administrator",
                finished=True,
            )
            raise
        except Exception as exc:
            logger.exception("Import job %s failed", job_id)
            db.update_import_job(job_id, status="failed", error=str(exc), finished=True)
            db.log("model.import.failed", kind + ": " + str(exc), "ERROR")
        finally:
            import_tasks.pop(job_id, None)
            if cleanup_path:
                cleanup_path.unlink(missing_ok=True)

    task = asyncio.create_task(runner())
    background_tasks.add(task)
    import_tasks[job_id] = task
    task.add_done_callback(background_tasks.discard)
    return job_id


@app.on_event("startup")
async def startup() -> None:
    if not settings.admin_password or len(settings.admin_password) < 14:
        raise RuntimeError("ADMIN_PASSWORD must contain at least 14 characters")
    await ollama_manager.open()
    db.initialize()
    db.recover_interrupted_import_jobs()
    upload_dir.mkdir(parents=True, exist_ok=True)
    for stale_upload in upload_dir.glob("*.gguf"):
        try:
            stale_upload.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove stale upload file: %s", stale_upload.name)
    bootstrap_admin()
    await ollama_manager.refresh_status()
    logger.info("LLM Control started")


@app.on_event("shutdown")
async def shutdown() -> None:
    await ollama_manager.close()


@app.exception_handler(OllamaUnavailable)
async def ollama_unavailable_handler(request: Request, exc: OllamaUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(OllamaCommandError)
async def ollama_error_handler(request: Request, exc: OllamaCommandError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "llm-control"}


@app.post("/api/auth/login")
async def login(data: LoginRequest, request: Request) -> JSONResponse:
    require_same_origin(request)
    # Use the direct client address; the service is bound to the local machine by default.
    client_ip = request.headers.get("x-real-ip") or (
        request.client.host if request.client else "unknown"
    )
    now = asyncio.get_running_loop().time()
    attempts = [stamp for stamp in login_failures.get(client_ip, []) if now - stamp < 900]
    login_failures[client_ip] = attempts
    if len(attempts) >= 5:
        raise HTTPException(status_code=429, detail="Too many login attempts; try again in 15 minutes")
    with db.connect() as connection:
        user = connection.execute("SELECT * FROM users WHERE username=?", (data.username,)).fetchone()
    if not user or not verify_password(data.password, user["password_hash"]):
        attempts.append(now)
        login_failures[client_ip] = attempts
        raise HTTPException(status_code=401, detail="Invalid username or password")
    login_failures.pop(client_ip, None)
    session = create_session(user["id"])
    response = JSONResponse({"username": user["username"]})
    response.set_cookie(
        "llm_session", session, httponly=True, secure=settings.cookie_secure,
        samesite="strict", max_age=settings.session_ttl_seconds, path="/",
    )
    return response




class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=14, max_length=1024)


@app.post("/api/auth/password")
async def change_password(data: PasswordChangeRequest, request: Request,
                          user: dict = Depends(require_admin)) -> dict:
    with db.connect() as connection:
        row = connection.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
        if not row or not verify_password(data.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        connection.execute(
            "UPDATE users SET password_hash=? WHERE id=?",
            (hash_password(data.new_password), user["id"]),
        )
        current_session_hash = digest(request.cookies.get("llm_session", ""))
        connection.execute(
            "DELETE FROM sessions WHERE user_id=? AND token_hash<>?",
            (user["id"], current_session_hash),
        )
    return {"ok": True}


@app.post("/api/auth/logout")
async def logout(request: Request, _: dict = Depends(require_admin)) -> JSONResponse:
    revoke_session(request.cookies.get("llm_session"))
    response = JSONResponse({"ok": True})
    response.delete_cookie("llm_session", path="/")
    return response


@app.get("/api/auth/me")
async def me(user: dict = Depends(require_admin)) -> dict:
    return user


@app.get("/api/system/status")
async def system_status(_: dict = Depends(require_admin)) -> dict:
    await ollama_manager.refresh_status()
    status = ollama_manager.status()
    status["active_model"] = db.get_setting("active_model")
    return status


@app.get("/api/models")
async def list_models(_: dict = Depends(require_admin)) -> dict:
    available = await ollama_manager.refresh_status()
    if not available:
        return {
            "available": False,
            "models": db.list_models(),
            "active_model": db.get_setting("active_model"),
            "loaded": [],
            "stale": True,
        }
    result = await ollama_manager.request("ollama.tags", {}, settings.ollama_timeout_seconds)
    models = result.get("models", []) if isinstance(result, dict) else []
    db.sync_models(models)
    active = db.get_setting("active_model")
    if active and active not in {item.get("name") for item in models}:
        db.set_setting("active_model", None)
    loaded = await ollama_manager.request("ollama.ps", {}, settings.ollama_timeout_seconds)
    return {
        "available": True,
        "models": models,
        "active_model": db.get_setting("active_model"),
        "loaded": loaded.get("models", []),
    }


@app.post("/api/models/activate")
async def activate_model(data: ActivateRequest, _: dict = Depends(require_admin)) -> dict:
    if not await ollama_manager.refresh_status():
        raise HTTPException(status_code=503, detail="Ollama is unavailable")
    async with generation_lock:
        result = await ollama_manager.request(
            "ollama.activate", {"model": data.model}, settings.generation_timeout_seconds
        )
    db.set_setting("active_model", data.model)
    db.log("model.activate", data.model)
    return {"ok": True, "active_model": data.model, "result": result}


@app.post("/api/models/deactivate")
async def deactivate_model(_: dict = Depends(require_admin)) -> dict:
    if not await ollama_manager.refresh_status():
        raise HTTPException(status_code=503, detail="Ollama is unavailable")
    async with generation_lock:
        result = await ollama_manager.request("ollama.unload", {}, settings.generation_timeout_seconds)
    db.set_setting("active_model", None)
    db.log("model.deactivate", "All models unloaded")
    return {"ok": True, "active_model": None, "result": result}


@app.delete("/api/models/{model_name:path}")
async def delete_model(model_name: str, _: dict = Depends(require_admin)) -> dict:
    if model_name == db.get_setting("active_model"):
        raise HTTPException(status_code=409, detail="Deactivate the active model before deleting it")
    if not await ollama_manager.refresh_status():
        raise HTTPException(status_code=503, detail="Ollama is unavailable")
    async with generation_lock:
        result = await ollama_manager.request("ollama.delete", {"model": model_name})
    db.log("model.delete", model_name)
    return {"ok": True, "result": result}


@app.get("/api/models/{model_name:path}/config")
async def get_model_config(model_name: str, _: dict = Depends(require_admin)) -> dict:
    stored = db.get_setting("model_config:" + model_name, {})
    if not await ollama_manager.refresh_status():
        return {"available": False, "model": model_name, "parameters": stored, "stale": True}
    details = await ollama_manager.request("ollama.show", {"model": model_name})
    return {"available": True, "model": model_name, "details": details, "parameters": stored}


@app.put("/api/models/{model_name:path}/config")
async def update_model_config(model_name: str, payload: dict, _: dict = Depends(require_admin)) -> dict:
    parameters = payload.get("parameters", payload)
    if not isinstance(parameters, dict):
        raise HTTPException(status_code=422, detail="parameters must be an object")
    allowed = {"temperature", "top_p", "top_k", "num_ctx", "num_predict", "repeat_penalty", "seed", "stop", "num_thread", "num_gpu"}
    if set(parameters) - allowed:
        raise HTTPException(status_code=422, detail="Unsupported generation parameter")
    numeric_bounds = {
        "temperature": (0, 2), "top_p": (0, 1), "top_k": (1, 1000),
        "num_ctx": (1, 262144), "num_predict": (1, 262144),
        "repeat_penalty": (0, 10), "num_thread": (1, 256), "num_gpu": (0, 64),
        "seed": (0, 2147483647),
    }
    for key, value in parameters.items():
        if key == "stop":
            if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                raise HTTPException(status_code=422, detail="stop must be an array of strings")
        else:
            minimum, maximum = numeric_bounds[key]
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not minimum <= value <= maximum:
                raise HTTPException(status_code=422, detail=f"Invalid value for {key}")
    db.set_setting("model_config:" + model_name, parameters)
    db.log("model.config.update", model_name)
    return {"model": model_name, "parameters": parameters}


@app.post("/api/models/import/huggingface/files")
async def huggingface_files(data: HuggingFaceFilesRequest, _: dict = Depends(require_admin)) -> dict:
    if not await ollama_manager.refresh_status():
        raise HTTPException(status_code=503, detail="Ollama is unavailable")
    return await ollama_manager.request(
        "hf.list_files", {"repo_url": data.repo_url, "hf_token": data.hf_token}
    )


@app.post("/api/models/import/url", status_code=202)
async def import_url(data: UrlImportRequest, _: dict = Depends(require_admin)) -> dict:
    if not await ollama_manager.refresh_status():
        raise HTTPException(status_code=503, detail="Ollama is unavailable")
    job_id = start_import_job(
        "url", "model.import.url",
        {"url": data.url, "name": data.name, "hf_token": data.hf_token, "options": data.options.model_dump(exclude_none=True)},
    )
    return {"job_id": job_id, "status": "queued"}






@app.delete("/api/models/import/jobs/{job_id}")
async def cancel_import_job(job_id: str, _: dict = Depends(require_admin)) -> dict:
    job = db.get_import_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found")
    if job["status"] in {"completed", "failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="Import job is already finished")
    task = import_tasks.get(job_id)
    if task is None:
        raise HTTPException(status_code=409, detail="Import job cannot be cancelled")
    task.cancel()
    return {"ok": True, "status": "cancelling"}


@app.get("/api/models/import/jobs/{job_id}")
async def get_import_job(job_id: str, _: dict = Depends(require_admin)) -> dict:
    job = db.get_import_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Import job not found")
    return job


@app.post("/api/models/import/pull", status_code=202)
async def import_pull(payload: dict, _: dict = Depends(require_admin)) -> dict:
    name = str(payload.get("name", "")).strip()
    if not name:
        raise HTTPException(status_code=422, detail="Ollama model name is required")
    if not await ollama_manager.refresh_status():
        raise HTTPException(status_code=503, detail="Ollama is unavailable")
    job_id = start_import_job("pull", "model.import.pull", {"name": name})
    return {"job_id": job_id, "status": "queued"}


@app.post("/api/models/import/upload", status_code=202)
async def upload_model(
    file: UploadFile = File(...),
    name: str = Form(""),
    options: str = Form("{}"),
    _: dict = Depends(require_admin),
) -> dict:
    if not name.strip():
        raise HTTPException(status_code=422, detail="Model name is required")
    try:
        import_options = ModelImportOptions.model_validate_json(options).model_dump(exclude_none=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid model options") from exc
    if Path(file.filename or "").suffix.lower() != ".gguf":
        raise HTTPException(status_code=415, detail="Only .gguf files are supported")
    destination = upload_dir / f"upload-{uuid.uuid4().hex}.gguf"
    size = 0
    try:
        with destination.open("wb") as target:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise HTTPException(status_code=413, detail="File exceeds configured upload limit")
                target.write(chunk)
        if size < 1024:
            raise HTTPException(status_code=422, detail="GGUF file is too small")
        with destination.open("rb") as source_file:
            if source_file.read(4) != b"GGUF":
                raise HTTPException(status_code=415, detail="The uploaded file does not have a GGUF header")
        if not await ollama_manager.refresh_status():
            raise HTTPException(status_code=503, detail="Ollama is unavailable")
        job_id = start_import_job(
            "upload",
            "model.import.file",
            {"path": str(destination), "name": name.strip(), "options": import_options},
            cleanup_path=destination,
        )
        return {"job_id": job_id, "status": "queued", "size": size}
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


@app.get("/api/tokens")
async def list_tokens(_: dict = Depends(require_admin)) -> list[dict]:
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT id, name, prefix, created_at, expires_at, last_used_at, revoked_at, disabled_at FROM api_tokens ORDER BY id DESC"
        ).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/tokens")
async def create_token(data: TokenCreateRequest, _: dict = Depends(require_admin)) -> dict:
    token = "sk-" + secrets.token_urlsafe(36)
    prefix = token[:10]
    expires_at = None
    if data.expires_at:
        try:
            parsed_expiry = datetime.fromisoformat(data.expires_at.replace("Z", "+00:00"))
            if parsed_expiry.tzinfo is None:
                parsed_expiry = parsed_expiry.replace(tzinfo=timezone.utc)
            if parsed_expiry <= datetime.now(timezone.utc):
                raise HTTPException(status_code=422, detail="Token expiry must be in the future")
            expires_at = parsed_expiry.isoformat()
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="expires_at must be an ISO 8601 timestamp") from exc
    with db.connect() as connection:
        cursor = connection.execute(
            "INSERT INTO api_tokens(name, prefix, token_hash, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            (data.name, prefix, digest(token), utc_now(), expires_at),
        )
    db.log("token.create", data.name)
    return {"id": cursor.lastrowid, "name": data.name, "token": token, "prefix": prefix}




class TokenStatusRequest(BaseModel):
    enabled: bool


@app.put("/api/tokens/{token_id}/status")
async def update_token_status(token_id: int, data: TokenStatusRequest,
                              _: dict = Depends(require_admin)) -> dict:
    disabled_at = None if data.enabled else utc_now()
    with db.connect() as connection:
        cursor = connection.execute(
            "UPDATE api_tokens SET disabled_at=? WHERE id=? AND revoked_at IS NULL",
            (disabled_at, token_id),
        )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Active token not found")
    return {"ok": True, "enabled": data.enabled}


@app.delete("/api/tokens/{token_id}")
async def revoke_token(token_id: int, _: dict = Depends(require_admin)) -> dict:
    with db.connect() as connection:
        cursor = connection.execute(
            "UPDATE api_tokens SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
            (utc_now(), token_id),
        )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Token not found")
    return {"ok": True}


@app.get("/api/settings")
async def get_settings(_: dict = Depends(require_admin)) -> dict:
    return {
        "active_model": db.get_setting("active_model"),
        "generation_defaults": db.get_setting("generation_defaults", {
            "temperature": 0.7, "top_p": 0.9, "top_k": 40, "num_ctx": settings.default_context_size,
        }),
        "ollama": {"keep_alive": db.get_setting("ollama_keep_alive", "5m"), "max_loaded_models": 1, "num_parallel": 1},
    }


@app.put("/api/settings")
async def update_settings(payload: dict, _: dict = Depends(require_admin)) -> dict:
    allowed = {"generation_defaults", "ollama_keep_alive"}
    for key, value in payload.items():
        if key not in allowed:
            raise HTTPException(status_code=400, detail=f"Setting is not editable: {key}")
        if key == "ollama_keep_alive":
            if not isinstance(value, (str, int)) or isinstance(value, bool):
                raise HTTPException(status_code=422, detail="ollama_keep_alive must be a duration string or integer")
            if isinstance(value, str) and not value.strip():
                raise HTTPException(status_code=422, detail="ollama_keep_alive cannot be empty")
            db.set_setting(key, value)
        if key == "generation_defaults":
            if not isinstance(value, dict):
                raise HTTPException(status_code=422, detail="generation_defaults must be an object")
            bounds = {
                "temperature": (0, 2), "top_p": (0, 1), "top_k": (1, 1000),
                "num_ctx": (1, 262144), "num_predict": (1, 262144),
                "repeat_penalty": (0, 10), "num_thread": (1, 256), "num_gpu": (0, 64),
            }
            for numeric, (minimum, maximum) in bounds.items():
                if numeric in value and (
                    not isinstance(value[numeric], (int, float)) or isinstance(value[numeric], bool)
                    or value[numeric] < minimum or value[numeric] > maximum
                ):
                    raise HTTPException(status_code=422, detail=f"Invalid setting: {numeric}")
        db.set_setting(key, value)
    return await get_settings()


@app.get("/api/logs")
async def logs(limit: int = 100, _: dict = Depends(require_admin)) -> list[dict]:
    limit = min(max(limit, 1), 500)
    with db.connect() as connection:
        rows = connection.execute(
            "SELECT * FROM operation_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/conversations")
async def conversations(model: str | None = None, _: dict = Depends(require_admin)) -> list[dict]:
    items = db.conversations()
    return [item for item in items if item["model_name"] == model] if model else items




@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, _: dict = Depends(require_admin)) -> dict:
    if not db.delete_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True}


@app.get("/api/conversations/{conversation_id}/messages")
async def conversation_messages(conversation_id: str, _: dict = Depends(require_admin)) -> list[dict]:
    return db.conversation_messages(conversation_id)


class ChatRequest(BaseModel):
    model: str = Field(min_length=1, max_length=255)
    messages: list[dict[str, Any]] = Field(min_length=1)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, gt=0, le=1)
    top_k: int | None = Field(default=None, ge=1)
    stream: bool = False
    max_tokens: int | None = Field(default=None, ge=1)
    max_completion_tokens: int | None = Field(default=None, ge=1)
    seed: int | None = None
    stop: list[str] | None = None
    keep_alive: str | int | None = None
    tools: list[dict[str, Any]] | None = None
    response_format: dict[str, Any] | None = None


def openai_error(message: str, error_type: str = "api_error") -> JSONResponse:
    return JSONResponse(
        status_code={"ollama_unavailable": 503, "model_not_selected": 409, "ollama_error": 502}.get(error_type, 400),
        content={"error": {"message": message, "type": error_type, "code": error_type}},
    )


@app.get("/v1/models")
async def openai_models(_: dict = Depends(require_api_token)) -> dict:
    active = db.get_setting("active_model")
    data = [] if not active else [{"id": active, "object": "model", "created": 0, "owned_by": "ollama"}]
    return {"object": "list", "data": data}


@app.get("/v1/models/{model_id}")
async def openai_model(model_id: str, _: dict = Depends(require_api_token)) -> dict:
    active = db.get_setting("active_model")
    if not active or model_id != active:
        raise HTTPException(status_code=404, detail="Model not found")
    return {"id": active, "object": "model", "created": 0, "owned_by": "ollama"}


def ollama_options(data: ChatRequest) -> dict[str, Any]:
    defaults = db.get_setting("generation_defaults", {})
    options = dict(defaults)
    active = db.get_setting("active_model")
    if active:
        options.update(db.get_setting("model_config:" + active, {}))
    if data.temperature is not None:
        options["temperature"] = data.temperature
    if data.top_p is not None:
        options["top_p"] = data.top_p
    if data.top_k is not None:
        options["top_k"] = data.top_k
    if data.max_tokens is not None or data.max_completion_tokens is not None:
        options["num_predict"] = data.max_tokens if data.max_tokens is not None else data.max_completion_tokens
    if data.seed is not None:
        options["seed"] = data.seed
    if data.stop is not None:
        options["stop"] = data.stop
    return options


def ollama_chat_payload(model: str, data: ChatRequest) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": data.messages,
        "options": ollama_options(data),
    }
    if data.tools:
        payload["tools"] = data.tools
    payload["keep_alive"] = data.keep_alive if data.keep_alive is not None else db.get_setting("ollama_keep_alive", "5m")
    if data.response_format:
        response_type = data.response_format.get("type")
        if response_type == "json_object":
            payload["format"] = "json"
        elif data.response_format.get("json_schema"):
            schema = data.response_format["json_schema"]
            payload["format"] = schema.get("schema", schema) if isinstance(schema, dict) else schema
    return payload


async def ollama_stream(model: str, data: ChatRequest) -> AsyncIterator[str]:
    completion_id = "chatcmpl-" + uuid.uuid4().hex
    created = int(datetime.now(timezone.utc).timestamp())
    yield "data: " + json.dumps({
        "id": completion_id, "object": "chat.completion.chunk", "created": created,
        "model": model, "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
    }) + "\n\n"
    has_tool_calls = False
    async with generation_lock:
        async for part in ollama_manager.stream(
            "ollama.chat",
            ollama_chat_payload(model, data),
            settings.generation_timeout_seconds,
        ):
            # Ollama may include both the final message/tool_calls and done=true
            # in the same NDJSON object. Process the message before its finish marker.
            message = part.get("message") or {}
            delta: dict[str, Any] = {}
            content = message.get("content", "")
            if content:
                delta["content"] = content
            tool_calls = message.get("tool_calls") or []
            if tool_calls:
                has_tool_calls = True
                delta["tool_calls"] = []
                for index, call in enumerate(tool_calls):
                    function = call.get("function") or {}
                    delta["tool_calls"].append({
                        "index": index,
                        "id": completion_id + "_call_" + str(index),
                        "type": "function",
                        "function": {
                            "name": function.get("name", ""),
                            "arguments": json.dumps(function.get("arguments", {}), ensure_ascii=False),
                        },
                    })
            if delta:
                yield "data: " + json.dumps({
                    "id": completion_id, "object": "chat.completion.chunk", "created": created,
                    "model": model, "choices": [{"index": 0, "delta": delta, "finish_reason": None}],
                }, ensure_ascii=False) + "\n\n"
            if part.get("done"):
                yield "data: " + json.dumps({
                    "id": completion_id, "object": "chat.completion.chunk", "created": created,
                    "model": model, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if has_tool_calls else "stop"}],
                }) + "\n\n"
    yield "data: [DONE]\n\n"

@app.post("/v1/chat/completions")
async def chat_completions(data: ChatRequest, _: dict = Depends(require_api_token)):
    if not await ollama_manager.refresh_status():
        return openai_error("Ollama is unavailable", "ollama_unavailable")
    if ollama_manager.snapshot.get("ollama_available") is False:
        return openai_error("Ollama is unavailable on the Windows host", "ollama_unavailable")
    active = db.get_setting("active_model")
    if not active:
        return openai_error("No active model is configured", "model_not_selected")
    if data.model not in {active, "active", "default"}:
        return JSONResponse(
            status_code=409,
            content={"error": {"message": f"Only active model '{active}' can be used", "type": "model_not_active", "code": "model_not_active"}},
        )
    if data.stream:
        async def event_stream() -> AsyncIterator[str]:
            try:
                async for event in ollama_stream(active, data):
                    yield event
            except (OllamaUnavailable, asyncio.TimeoutError, OllamaCommandError) as exc:
                yield "data: " + json.dumps({"error": {"message": str(exc), "type": "ollama_error"}}) + "\n\n"
                yield "data: [DONE]\n\n"
        return StreamingResponse(
            event_stream(), media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
        )

    content = ""
    tool_calls: list[dict[str, Any]] = []
    final = {}
    try:
        async with generation_lock:
            async for part in ollama_manager.stream(
                "ollama.chat",
                ollama_chat_payload(active, data),
                settings.generation_timeout_seconds,
            ):
                message = part.get("message") or {}
                content += message.get("content", "")
                if message.get("tool_calls"):
                    tool_calls = message["tool_calls"]
                if part.get("done"):
                    final = part
    except (OllamaUnavailable, asyncio.TimeoutError, OllamaCommandError) as exc:
        return openai_error(str(exc), "ollama_error")
    return {
        "id": "chatcmpl-" + uuid.uuid4().hex,
        "object": "chat.completion",
        "created": int(datetime.now(timezone.utc).timestamp()),
        "model": active,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content, **({"tool_calls": [
                {"id": "call_" + str(index), "type": "function", "function": {
                    "name": (call.get("function") or {}).get("name", ""),
                    "arguments": json.dumps((call.get("function") or {}).get("arguments", {}), ensure_ascii=False),
                }} for index, call in enumerate(tool_calls)
            ]} if tool_calls else {})},
            "finish_reason": "tool_calls" if tool_calls else "stop",
        }],
        "usage": {
            "prompt_tokens": final.get("prompt_eval_count", 0),
            "completion_tokens": final.get("eval_count", 0),
            "total_tokens": final.get("prompt_eval_count", 0) + final.get("eval_count", 0),
        },
    }


@app.post("/v1/completions")
async def openai_completions(payload: dict, token: dict = Depends(require_api_token)):
    prompt = payload.get("prompt")
    if not isinstance(prompt, str):
        raise HTTPException(status_code=422, detail="prompt must be a string")
    adapted = ChatRequest(
        model=str(payload.get("model", db.get_setting("active_model") or "active")),
        messages=[{"role": "user", "content": prompt}],
        temperature=payload.get("temperature"),
        top_p=payload.get("top_p"),
        stream=bool(payload.get("stream", False)),
        max_tokens=payload.get("max_tokens"),
        max_completion_tokens=payload.get("max_completion_tokens"),
    )
    result = await chat_completions(adapted, token)
    return result


class PlaygroundRequest(BaseModel):
    model: str
    messages: list[dict[str, Any]] = Field(min_length=1)
    temperature: float | None = None
    conversation_id: str | None = None


@app.post("/api/playground/chat")
async def playground_chat(data: PlaygroundRequest, _: dict = Depends(require_admin)):
    if not await ollama_manager.refresh_status():
        raise HTTPException(status_code=503, detail="Ollama is unavailable")
    active = db.get_setting("active_model")
    if not active or data.model != active:
        raise HTTPException(status_code=409, detail="Playground can use only the active model")
    conversation_id = data.conversation_id
    if not conversation_id:
        existing = next((item for item in db.conversations() if item["model_name"] == active), None)
        conversation_id = existing["id"] if existing else str(uuid.uuid4())
        if not existing:
            title_text = next((item.get("content", "") for item in reversed(data.messages) if item.get("role") == "user"), "")
            db.create_conversation(conversation_id, active, str(title_text)[:80] or "New conversation")
    last_user = next((item.get("content", "") for item in reversed(data.messages) if item.get("role") == "user"), "")
    if last_user:
        db.add_message(conversation_id, "user", str(last_user))
    chat_data = ChatRequest(model=active, messages=data.messages, temperature=data.temperature, stream=True)

    async def event_stream() -> AsyncIterator[str]:
        assistant = ""
        yield "data: " + json.dumps({"conversation_id": conversation_id, "choices": [{"index": 0, "delta": {}, "finish_reason": None}]}) + "\n\n"
        try:
            async with generation_lock:
                async for part in ollama_manager.stream(
                    "ollama.chat",
                    ollama_chat_payload(active, chat_data),
                    settings.generation_timeout_seconds,
                ):
                    if part.get("done"):
                        continue
                    content = (part.get("message") or {}).get("content", "")
                    if content:
                        assistant += content
                        yield "data: " + json.dumps({
                            "conversation_id": conversation_id,
                            "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}],
                        }, ensure_ascii=False) + "\n\n"
            if assistant:
                db.add_message(conversation_id, "assistant", assistant)
            yield "data: [DONE]\n\n"
        except (OllamaUnavailable, asyncio.TimeoutError, OllamaCommandError) as exc:
            yield "data: " + json.dumps({"error": {"message": str(exc), "type": "ollama_error"}}) + "\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

static_dir = Path(os.getenv("STATIC_DIR", "/app/static"))
if static_dir.is_dir():
    assets_dir = static_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/", include_in_schema=False)
    async def frontend_index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

