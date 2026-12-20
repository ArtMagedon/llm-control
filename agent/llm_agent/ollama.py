import json
from typing import Any, AsyncIterator

import httpx


class OllamaClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.request_timeout = httpx.Timeout(60.0, connect=5.0)
        self.long_timeout = httpx.Timeout(1800.0, connect=5.0)
        # Ollama may spend a long time loading a model or generating the first token.
        # The Backend applies the overall operation timeout and cancels abandoned streams.
        self.stream_timeout = httpx.Timeout(60.0, connect=5.0, read=None)
        self.client = httpx.AsyncClient(
            timeout=self.request_timeout,
            trust_env=False,
        )

    async def close(self) -> None:
        await self.client.aclose()

    async def json(self, method: str, path: str, payload: dict | None = None,
                   timeout: httpx.Timeout | float | None = None) -> dict[str, Any]:
        request_options: dict[str, Any] = {"json": payload}
        if timeout is not None:
            request_options["timeout"] = timeout
        response = await self.client.request(method, self.base_url + path, **request_options)
        response.raise_for_status()
        return response.json()

    async def tags(self) -> list[dict[str, Any]]:
        return (await self.json("GET", "/api/tags")).get("models", [])

    async def ps(self) -> list[dict[str, Any]]:
        return (await self.json("GET", "/api/ps")).get("models", [])

    async def show(self, model: str) -> dict[str, Any]:
        return await self.json("POST", "/api/show", {"model": model})

    async def unload_all(self) -> dict[str, Any]:
        unloaded = []
        for item in await self.ps():
            current = item.get("name") or item.get("model")
            if current:
                await self.json(
                    "POST", "/api/generate",
                    {"model": current, "prompt": "", "keep_alive": 0, "stream": False},
                    timeout=self.long_timeout,
                )
                unloaded.append(current)
        return {"unloaded": unloaded}

    async def activate(self, model: str) -> dict[str, Any]:
        loaded = await self.ps()
        for item in loaded:
            current = item.get("name") or item.get("model")
            if current and current != model:
                await self.json(
                    "POST", "/api/generate",
                    {"model": current, "prompt": "", "keep_alive": 0, "stream": False},
                    timeout=self.long_timeout,
                )
        await self.json(
            "POST", "/api/generate",
            {"model": model, "prompt": "", "keep_alive": "5m", "stream": False},
            timeout=self.long_timeout,
        )
        return {"active_model": model, "loaded_models": await self.ps()}

    async def delete(self, model: str) -> dict[str, Any]:
        return await self.json("DELETE", "/api/delete", {"name": model})

    async def chat_stream(self, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        async with self.client.stream(
            "POST", self.base_url + "/api/chat",
            json={**payload, "stream": True}, timeout=self.stream_timeout
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue

    async def create_from_modelfile(self, name: str, modelfile: str) -> AsyncIterator[dict[str, Any]]:
        async with self.client.stream(
            "POST", self.base_url + "/api/create",
            json={"name": name, "modelfile": modelfile, "stream": True},
            timeout=self.stream_timeout,
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if line:
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue
