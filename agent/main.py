import asyncio
import json
import logging
import os
import re
from pathlib import Path
from urllib.parse import urlparse

import httpx
import websockets

from llm_agent.config import AgentConfig
from llm_agent.hardware import snapshot
from llm_agent.importer import ModelImporter
from llm_agent.ollama import OllamaClient

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("llm-agent")


class Agent:
    def __init__(self, config: AgentConfig):
        self.config = config
        self.ollama = OllamaClient(config.ollama_url)
        self.importer = ModelImporter(config, self.ollama)
        self.send_lock = asyncio.Lock()
        self.operation_lock = asyncio.Lock()

    async def send(self, websocket, message: dict) -> None:
        async with self.send_lock:
            await websocket.send(json.dumps(message, ensure_ascii=False))

    async def snapshot_data(self) -> dict:
        data = {"node_id": self.config.node_id, "agent_version": "0.1.0", "hardware": snapshot()}
        try:
            data["ollama"] = await self.ollama.json("GET", "/api/version")
            data["models"] = await self.ollama.tags()
            data["loaded_models"] = await self.ollama.ps()
            data["ollama_available"] = True
        except Exception as exc:
            data["ollama_available"] = False
            data["ollama_error"] = str(exc)
        return data

    async def progress(self, websocket, request_id: str, data: dict) -> None:
        await self.send(websocket, {"type": "stream_chunk", "request_id": request_id, "data": data})

    async def execute(self, websocket, message: dict) -> None:
        request_id = str(message.get("request_id", ""))
        command = str(message.get("command", ""))
        payload = message.get("payload") or {}
        try:
            if command == "ollama.chat":
                async for part in self.ollama.chat_stream(payload):
                    await self.progress(websocket, request_id, part)
                await self.send(websocket, {"type": "stream_end", "request_id": request_id})
                return

            async with self.operation_lock:
                if command == "system.snapshot":
                    result = await self.snapshot_data()
                elif command == "ollama.tags":
                    result = {"models": await self.ollama.tags()}
                elif command == "ollama.ps":
                    result = {"models": await self.ollama.ps()}
                elif command == "ollama.unload":
                    result = await self.ollama.unload_all()
                elif command == "ollama.activate":
                    result = await self.ollama.activate(payload["model"])
                elif command == "ollama.delete":
                    result = await self.ollama.delete(payload["model"])
                elif command == "ollama.show":
                    result = await self.ollama.show(payload["model"])
                elif command == "hf.list_files":
                    result = await self.importer.hf_files(payload["repo_url"], payload.get("hf_token"))
                elif command == "model.import.url":
                    result = await self.importer.import_url(
                        payload["url"], payload["name"], payload.get("hf_token"),
                        options=payload.get("options"),
                        progress=lambda data: self.progress(websocket, request_id, data),
                    )
                elif command == "model.import.local":
                    result = await self.importer.import_local(
                        payload["path"], payload["name"], payload.get("options"),
                        lambda data: self.progress(websocket, request_id, data),
                    )
                elif command == "model.import.transfer":
                    result = await self.importer.import_transfer(
                        payload["transfer_url"], payload["name"], self.config.token,
                        expected_sha256=payload.get("sha256"),
                        options=payload.get("options"),
                        progress=lambda data: self.progress(websocket, request_id, data),
                    )
                elif command == "fs.list":
                    result = self.list_files(str(payload.get("path", "")))
                else:
                    raise ValueError(f"Unknown command: {command}")
            await self.send(websocket, {"type": "result", "request_id": request_id, "ok": True, "data": result})
        except Exception as exc:
            logger.exception("Command failed: %s", command)
            error_message = str(exc)[:1000]
            if command in {"model.import.url", "model.import.local", "model.import.transfer"}:
                await self.send(websocket, {"type": "stream_error", "request_id": request_id, "error": error_message})
                await self.send(websocket, {"type": "stream_end", "request_id": request_id})
            else:
                await self.send(websocket, {"type": "result", "request_id": request_id, "ok": False, "error": error_message})

    def list_files(self, path: str) -> dict:
        roots = self.config.allowed_roots
        if not roots:
            raise PermissionError("No allowed import directories are configured")
        if path:
            target = Path(path).expanduser().resolve()
            if not any(target == root or root in target.parents for root in roots):
                raise PermissionError("Directory is outside configured import roots")
        else:
            target = roots[0]
        if not target.exists() or not target.is_dir():
            raise FileNotFoundError("Directory does not exist")
        entries = []
        for item in sorted(target.iterdir(), key=lambda entry: (not entry.is_dir(), entry.name.lower()))[:500]:
            if item.is_dir() or item.suffix.lower() == ".gguf":
                entries.append({
                    "name": item.name,
                    "path": str(item),
                    "is_directory": item.is_dir(),
                    "size": item.stat().st_size if item.is_file() else None,
                })
        return {"path": str(target), "parent": str(target.parent) if target != roots[0] else None, "entries": entries}

    async def heartbeat(self, websocket) -> None:
        while True:
            data = await self.snapshot_data()
            await self.send(websocket, {"type": "heartbeat", "data": data})
            await asyncio.sleep(self.config.heartbeat_interval)

    async def run_connection(self, websocket) -> None:
        data = await self.snapshot_data()
        await self.send(websocket, {"type": "hello", "data": data})
        heartbeat_task = asyncio.create_task(self.heartbeat(websocket))
        tasks: dict[str, asyncio.Task] = {}
        try:
            async for raw in websocket:
                message = json.loads(raw)
                if message.get("type") == "command":
                    request_id = str(message.get("request_id", ""))
                    task = asyncio.create_task(self.execute(websocket, message))
                    tasks[request_id] = task
                    task.add_done_callback(lambda completed, key=request_id: tasks.pop(key, None))
                elif message.get("type") == "cancel":
                    task = tasks.get(str(message.get("request_id", "")))
                    if task is not None:
                        task.cancel()
        finally:
            heartbeat_task.cancel()
            for task in tasks.values():
                task.cancel()
            await asyncio.gather(heartbeat_task, *tasks.values(), return_exceptions=True)

    async def run(self) -> None:
        if not self.config.token:
            raise RuntimeError("LLM_AGENT_TOKEN is required")
        parsed = urlparse(self.config.server_url)
        scheme = "wss" if parsed.scheme == "https" else "ws"
        url = f"{scheme}://{parsed.netloc}/agent/ws"
        while True:
            try:
                logger.info("Connecting to %s as %s", url, self.config.node_id)
                async with websockets.connect(
                    url,
                    additional_headers={"Authorization": f"Bearer {self.config.token}"},
                    ping_interval=20,
                    ping_timeout=20,
                    max_size=2 * 1024 * 1024,
                    open_timeout=15,
                ) as websocket:
                    await self.run_connection(websocket)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Connection lost; retrying")
                await asyncio.sleep(self.config.reconnect_interval)

    async def close(self) -> None:
        await self.importer.close()
        await self.ollama.close()


async def main() -> None:
    agent = Agent(AgentConfig.from_env())
    try:
        await agent.run()
    finally:
        await agent.close()


if __name__ == "__main__":
    asyncio.run(main())
