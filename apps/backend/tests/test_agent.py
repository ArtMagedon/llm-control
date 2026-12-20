import asyncio
import pytest
from app.agent import AgentManager


def test_agent_starts_offline():
    manager = AgentManager(heartbeat_timeout=5)
    assert manager.online is False
    assert manager.status()["status"] == "OFFLINE"


@pytest.mark.asyncio
async def test_progress_messages_do_not_break_non_stream_requests():
    manager = AgentManager()
    future = asyncio.get_running_loop().create_future()
    manager.pending["job"] = {"future": future}
    await manager.handle_message({"type": "stream_chunk", "request_id": "job", "data": {"progress": 10}})
    await manager.handle_message({"type": "result", "request_id": "job", "ok": True, "data": {"ok": True}})
    assert await future == {"ok": True}
