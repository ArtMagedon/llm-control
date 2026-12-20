import asyncio
import time
import uuid
from typing import Any, AsyncIterator, Callable

from fastapi import WebSocket

from .config import settings


class NodeUnavailable(RuntimeError):
    pass


class AgentCommandError(RuntimeError):
    pass


class AgentManager:
    def __init__(self, heartbeat_timeout: int = 30):
        self.websocket: WebSocket | None = None
        self.last_seen: float | None = None
        self.snapshot: dict[str, Any] = {}
        self.pending: dict[str, dict[str, Any]] = {}
        self.send_lock = asyncio.Lock()
        self.heartbeat_timeout = heartbeat_timeout

    @property
    def online(self) -> bool:
        return (
            self.websocket is not None
            and self.last_seen is not None
            and time.monotonic() - self.last_seen < self.heartbeat_timeout
        )

    def status(self) -> dict[str, Any]:
        age = None if self.last_seen is None else round(time.monotonic() - self.last_seen, 1)
        return {
            "status": "ONLINE" if self.online else "OFFLINE",
            "last_seen_seconds_ago": age,
            "snapshot": self.snapshot,
        }

    async def _fail_pending(self, message: str) -> None:
        for entry in list(self.pending.values()):
            error = NodeUnavailable(message)
            future = entry.get("future")
            queue = entry.get("queue")
            if future is not None and not future.done():
                future.set_exception(error)
            elif queue is not None:
                await queue.put(error)
                await queue.put(None)

    async def attach(self, websocket: WebSocket) -> None:
        previous = self.websocket
        if previous is not None and previous is not websocket:
            try:
                await previous.close(code=4001, reason="Agent connection replaced")
            except Exception:
                pass
            await self._fail_pending("Compute node connection was replaced")
        self.websocket = websocket
        self.last_seen = time.monotonic()

    async def detach(self, websocket: WebSocket) -> None:
        if self.websocket is websocket:
            self.websocket = None
            await self._fail_pending("Compute node disconnected")

    async def handle_message(self, message: dict[str, Any]) -> None:
        self.last_seen = time.monotonic()
        kind = message.get("type")
        if kind in {"hello", "heartbeat", "snapshot"}:
            self.snapshot = message.get("data") or self.snapshot
            return
        request_id = str(message.get("request_id", ""))
        entry = self.pending.get(request_id)
        if not entry:
            return

        if kind == "result":
            future = entry.get("future")
            if future is not None and not future.done():
                if message.get("ok", True):
                    future.set_result(message.get("data"))
                else:
                    future.set_exception(
                        AgentCommandError(str(message.get("error", "Agent command failed")))
                    )
        elif kind == "stream_chunk":
            data = message.get("data", {})
            queue = entry.get("queue")
            if queue is not None:
                await queue.put(data)
            else:
                entry["progress"] = data
                callback = entry.get("on_progress")
                if callback is not None:
                    callback(data)
        elif kind == "stream_error":
            error = AgentCommandError(str(message.get("error", "Generation failed")))
            future = entry.get("future")
            queue = entry.get("queue")
            if future is not None and not future.done():
                future.set_exception(error)
            elif queue is not None:
                await queue.put(error)
        elif kind == "stream_end":
            queue = entry.get("queue")
            if queue is not None:
                await queue.put(None)

    async def _send(self, payload: dict[str, Any]) -> None:
        if not self.online or self.websocket is None:
            raise NodeUnavailable("Compute node is offline")
        async with self.send_lock:
            await self.websocket.send_json(payload)

    async def request(
        self,
        command: str,
        payload: dict[str, Any] | None = None,
        timeout: int = 30,
        on_progress: Callable[[dict[str, Any]], None] | None = None,
    ) -> Any:
        request_id = str(uuid.uuid4())
        future = asyncio.get_running_loop().create_future()
        self.pending[request_id] = {"future": future, "on_progress": on_progress}
        try:
            await self._send({
                "type": "command",
                "request_id": request_id,
                "command": command,
                "payload": payload or {},
            })
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.CancelledError:
            try:
                await self._send({"type": "cancel", "request_id": request_id})
            except Exception:
                pass
            raise
        finally:
            self.pending.pop(request_id, None)

    async def stream(
        self,
        command: str,
        payload: dict[str, Any] | None = None,
        timeout: int = 1800,
    ) -> AsyncIterator[dict[str, Any]]:
        request_id = str(uuid.uuid4())
        queue: asyncio.Queue = asyncio.Queue()
        self.pending[request_id] = {"queue": queue}
        try:
            await self._send({
                "type": "command",
                "request_id": request_id,
                "command": command,
                "payload": payload or {},
            })
            while True:
                item = await asyncio.wait_for(queue.get(), timeout=timeout)
                if item is None:
                    break
                if isinstance(item, Exception):
                    raise item
                yield item
        except asyncio.CancelledError:
            try:
                await self._send({"type": "cancel", "request_id": request_id})
            except Exception:
                pass
            raise
        finally:
            self.pending.pop(request_id, None)


agent_manager = AgentManager(settings.heartbeat_timeout_seconds)
