from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import re
import shutil
import socket
import uuid
from pathlib import Path
from typing import Any, AsyncIterator, Callable
from urllib.parse import urljoin, urlparse

import httpx

from .config import settings


class OllamaUnavailable(RuntimeError):
    """Ollama API is not reachable from the control container."""


class OllamaCommandError(RuntimeError):
    """Ollama rejected an operation or returned an unexpected response."""


ProgressCallback = Callable[[dict[str, Any]], None]


class OllamaManager:
    """Direct HTTP client for the Ollama server running on the Windows host."""

    def __init__(self) -> None:
        self.client: httpx.AsyncClient | None = None
        self.online = False
        self.last_seen: float | None = None
        self.snapshot: dict[str, Any] = {
            "ollama_available": False,
            "ollama": {},
        }

    async def open(self) -> None:
        if self.client is not None:
            await self.client.aclose()
        self.client = httpx.AsyncClient(
            base_url=settings.ollama_base_url.rstrip("/"),
            timeout=httpx.Timeout(60.0, connect=5.0, read=None),
            trust_env=False,
        )

    async def close(self) -> None:
        if self.client is not None:
            await self.client.aclose()
            self.client = None

    def status(self) -> dict[str, Any]:
        return {
            "status": "ONLINE" if self.online else "OFFLINE",
            "last_seen_seconds_ago": None,
            "snapshot": self.snapshot,
        }

    def _client(self) -> httpx.AsyncClient:
        if self.client is None:
            raise OllamaUnavailable("Ollama client has not been initialized")
        return self.client

    async def refresh_status(self) -> bool:
        try:
            response = await self._client().get("/api/version", timeout=3.0)
            response.raise_for_status()
            version = response.json().get("version")
            self.online = True
            self.last_seen = asyncio.get_running_loop().time()
            self.snapshot = {
                "ollama_available": True,
                "ollama": {"version": version},
            }
            return True
        except (httpx.HTTPError, ValueError, OllamaUnavailable):
            self.online = False
            self.snapshot = {
                "ollama_available": False,
                "ollama": {},
            }
            return False

    async def _json(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        timeout: float | httpx.Timeout | None = None,
    ) -> dict[str, Any]:
        try:
            response = await self._client().request(
                method,
                path,
                json=payload,
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise OllamaCommandError("Ollama returned an unexpected response")
            return data
        except httpx.ConnectError as exc:
            self.online = False
            self.snapshot["ollama_available"] = False
            raise OllamaUnavailable("Cannot connect to Ollama. Check OLLAMA_HOST and Windows Firewall.") from exc
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:1000] or exc.response.reason_phrase
            raise OllamaCommandError(f"Ollama API returned HTTP {exc.response.status_code}: {detail}") from exc
        except httpx.TimeoutException as exc:
            raise OllamaCommandError("Ollama request timed out") from exc
        except httpx.HTTPError as exc:
            raise OllamaCommandError(f"Ollama request failed: {exc}") from exc

    async def tags(self) -> dict[str, Any]:
        return await self._json("GET", "/api/tags")

    async def ps(self) -> dict[str, Any]:
        return await self._json("GET", "/api/ps")

    async def show(self, model: str) -> dict[str, Any]:
        return await self._json("POST", "/api/show", {"model": model})

    async def unload_all(self) -> dict[str, Any]:
        unloaded: list[str] = []
        for item in (await self.ps()).get("models", []):
            name = item.get("name") or item.get("model")
            if name:
                await self._json(
                    "POST",
                    "/api/generate",
                    {"model": name, "prompt": "", "keep_alive": 0, "stream": False},
                    timeout=1800.0,
                )
                unloaded.append(name)
        return {"unloaded": unloaded}

    async def activate(self, model: str) -> dict[str, Any]:
        for item in (await self.ps()).get("models", []):
            current = item.get("name") or item.get("model")
            if current and current != model:
                await self._json(
                    "POST",
                    "/api/generate",
                    {"model": current, "prompt": "", "keep_alive": 0, "stream": False},
                    timeout=1800.0,
                )
        await self._json(
            "POST",
            "/api/generate",
            {"model": model, "prompt": "", "keep_alive": "5m", "stream": False},
            timeout=1800.0,
        )
        return {"active_model": model, "loaded_models": (await self.ps()).get("models", [])}

    async def delete(self, model: str) -> dict[str, Any]:
        return await self._json("DELETE", "/api/delete", {"name": model})

    @staticmethod
    def _report(callback: ProgressCallback | None, data: dict[str, Any]) -> None:
        if callback is not None:
            callback(data)

    @staticmethod
    def validate_public_url(url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise OllamaCommandError("Only absolute HTTP/HTTPS URLs are supported")
        if parsed.username or parsed.password:
            raise OllamaCommandError("URLs containing credentials are not allowed")
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost"):
            raise OllamaCommandError("Localhost URLs are not allowed")
        try:
            addresses = {
                item[4][0]
                for item in socket.getaddrinfo(
                    host,
                    parsed.port or (443 if parsed.scheme == "https" else 80),
                )
            }
        except socket.gaierror as exc:
            raise OllamaCommandError("Unable to resolve remote host") from exc
        if not addresses:
            raise OllamaCommandError("Remote host did not resolve")
        for address in addresses:
            if not ipaddress.ip_address(address).is_global:
                raise OllamaCommandError("Private, loopback and special-purpose network addresses are not allowed")
        return url

    async def huggingface_files(self, repo_url: str, token: str | None = None) -> dict[str, Any]:
        self.validate_public_url(repo_url)
        parsed = urlparse(repo_url)
        if parsed.hostname not in {"huggingface.co", "www.huggingface.co"}:
            raise OllamaCommandError("Repository URL must point to huggingface.co")
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if len(parts) < 2:
            raise OllamaCommandError("Expected Hugging Face URL: /owner/repository")
        owner, repo = parts[0], parts[1]
        api_url = f"https://huggingface.co/api/models/{owner}/{repo}/tree/main?recursive=true"
        self.validate_public_url(api_url)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            response = await self._client().get(api_url, headers=headers, timeout=30.0)
            response.raise_for_status()
            entries = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OllamaCommandError(f"Unable to read Hugging Face repository: {exc}") from exc
        files = [
            {"path": item.get("path"), "size": item.get("size")}
            for item in entries
            if isinstance(item, dict)
            and item.get("type") == "file"
            and str(item.get("path", "")).lower().endswith(".gguf")
        ]
        return {"repo": f"{owner}/{repo}", "files": files}

    async def _download(
        self,
        url: str,
        destination: Path,
        token: str | None = None,
        progress: ProgressCallback | None = None,
    ) -> tuple[int, str]:
        current = url
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        client = self._client()
        for _ in range(6):
            self.validate_public_url(current)
            parsed_host = (urlparse(current).hostname or "").lower()
            request_headers = headers if parsed_host == "huggingface.co" or parsed_host.endswith(".huggingface.co") else {}
            async with client.stream(
                "GET",
                current,
                headers=request_headers,
                follow_redirects=False,
                timeout=httpx.Timeout(120.0, connect=10.0, read=None),
            ) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise OllamaCommandError(
                            "Remote server returned a redirect without a Location header"
                        )
                    next_url = urljoin(str(response.url), location)
                    if (urlparse(next_url).hostname or "").lower() != parsed_host:
                        headers = {}
                    current = next_url
                    continue
                response.raise_for_status()
                length = response.headers.get("content-length")
                total = int(length) if length and length.isdigit() else None
                if total is not None and total > settings.max_upload_bytes:
                    raise OllamaCommandError("Remote file exceeds the configured upload limit")
                free_bytes = shutil.disk_usage(destination.parent).free
                if total is not None and total > free_bytes:
                    raise OllamaCommandError("Not enough free disk space for the model download")
                written = 0
                digest = hashlib.sha256()
                with destination.open("wb") as target:
                    async for chunk in response.aiter_bytes(1024 * 1024):
                        written += len(chunk)
                        if written > settings.max_upload_bytes:
                            raise OllamaCommandError("Remote file exceeds the configured upload limit")
                        if written > shutil.disk_usage(destination.parent).free:
                            raise OllamaCommandError("Not enough free disk space for the model download")
                        target.write(chunk)
                        digest.update(chunk)
                        self._report(progress, {"status": "downloading", "bytes": written, "total": total})
                return written, digest.hexdigest()
        raise OllamaCommandError("Too many redirects while downloading the model")

    @staticmethod
    async def _file_chunks(path: Path) -> AsyncIterator[bytes]:
        with path.open("rb") as source:
            while True:
                chunk = await asyncio.to_thread(source.read, 1024 * 1024)
                if not chunk:
                    break
                yield chunk

    async def _create_from_file(
        self,
        path: Path,
        name: str,
        options: dict[str, Any] | None = None,
        progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", name):
            raise OllamaCommandError("Model name may contain only letters, digits, dot, underscore, colon and hyphen")
        if path.suffix.lower() != ".gguf" or not path.is_file():
            raise OllamaCommandError("A GGUF file is required")
        with path.open("rb") as source:
            if source.read(4) != b"GGUF":
                raise OllamaCommandError("The selected file does not have a GGUF header")
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as source:
            while chunk := await asyncio.to_thread(source.read, 1024 * 1024):
                size += len(chunk)
                digest.update(chunk)
        if size < 1024:
            raise OllamaCommandError("GGUF file is too small to be a valid model")
        digest_value = "sha256:" + digest.hexdigest()
        client = self._client()
        blob_path = "/api/blobs/" + digest_value
        head = await client.request("HEAD", blob_path, timeout=30.0)
        if head.status_code == 404:
            self._report(progress, {"status": "uploading", "bytes": 0, "total": size})
            try:
                response = await client.post(
                    blob_path,
                    content=self._file_chunks(path),
                    headers={"Content-Type": "application/octet-stream"},
                    timeout=httpx.Timeout(1800.0, connect=10.0, read=None),
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise OllamaCommandError(f"Unable to upload GGUF to Ollama: {exc}") from exc
        else:
            head.raise_for_status()

        options = options or {}
        parameters = options.get("parameters", {})
        bounds = {
            "temperature": (0, 2),
            "top_p": (0, 1),
            "top_k": (1, 1000),
            "num_ctx": (1, 262144),
            "num_predict": (1, 262144),
            "repeat_penalty": (0, 10),
            "seed": (0, 2147483647),
        }
        if not isinstance(parameters, dict) or set(parameters) - set(bounds):
            raise OllamaCommandError("Unsupported Modelfile parameters")
        for key, value in parameters.items():
            minimum, maximum = bounds[key]
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not minimum <= value <= maximum
            ):
                raise OllamaCommandError(f"Invalid value for Modelfile parameter {key}")
        payload: dict[str, Any] = {
            "model": name,
            "files": {path.name: digest_value},
            "parameters": parameters,
            "stream": True,
        }
        system = options.get("system")
        if isinstance(system, str) and system.strip():
            payload["system"] = system.strip()
        last: dict[str, Any] = {}
        try:
            async with client.stream(
                "POST",
                "/api/create",
                json=payload,
                timeout=httpx.Timeout(1800.0, connect=10.0, read=None),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    last = item
                    self._report(progress, {"status": "creating", **item})
                    if item.get("error"):
                        raise OllamaCommandError(str(item["error"]))
        except httpx.HTTPStatusError as exc:
            raise OllamaCommandError(f"Ollama model creation failed with HTTP {exc.response.status_code}: {exc.response.text[:1000]}") from exc
        except httpx.HTTPError as exc:
            raise OllamaCommandError(f"Ollama model creation failed: {exc}") from exc
        if last.get("status") != "success":
            raise OllamaCommandError("Ollama did not confirm successful model creation")
        return {"name": name, "size": size, "sha256": digest.hexdigest(), "result": last}

    async def import_file(
        self,
        path: str,
        name: str,
        options: dict[str, Any] | None = None,
        progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        return await self._create_from_file(Path(path), name, options, progress)

    async def import_url(
        self,
        url: str,
        name: str,
        token: str | None = None,
        options: dict[str, Any] | None = None,
        progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        imports_dir = Path(settings.uploads_path)
        imports_dir.mkdir(parents=True, exist_ok=True)
        destination = imports_dir / f"remote-{uuid.uuid4().hex}.gguf"
        try:
            size, _ = await self._download(url, destination, token, progress)
            if size < 1024:
                raise OllamaCommandError("Downloaded file is too small to be a valid GGUF model")
            return await self._create_from_file(destination, name, options, progress)
        finally:
            destination.unlink(missing_ok=True)

    async def pull_model(
        self,
        name: str,
        progress: ProgressCallback | None = None,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9._:/-]{1,255}", name):
            raise OllamaCommandError("Invalid Ollama model name")
        client = self._client()
        last: dict[str, Any] = {}
        try:
            async with client.stream(
                "POST",
                "/api/pull",
                json={"model": name, "stream": True},
                timeout=httpx.Timeout(1800.0, connect=10.0, read=None),
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    last = item
                    self._report(progress, item)
                    if item.get("error"):
                        raise OllamaCommandError(str(item["error"]))
        except httpx.HTTPStatusError as exc:
            raise OllamaCommandError(f"Ollama pull failed with HTTP {exc.response.status_code}: {exc.response.text[:1000]}") from exc
        except httpx.HTTPError as exc:
            raise OllamaCommandError(f"Ollama pull failed: {exc}") from exc
        if last.get("status") != "success":
            raise OllamaCommandError("Ollama did not confirm successful model download")
        return {"name": name, "result": last}

    async def request(
        self,
        command: str,
        payload: dict[str, Any] | None = None,
        timeout: int = 30,
        on_progress: ProgressCallback | None = None,
    ) -> Any:
        payload = payload or {}
        if not self.online and not await self.refresh_status():
            raise OllamaUnavailable("Ollama is offline. Check that it is running on the Windows host.")
        try:
            async with asyncio.timeout(timeout):
                if command == "ollama.tags":
                    return await self.tags()
                if command == "ollama.ps":
                    return await self.ps()
                if command == "ollama.show":
                    return await self.show(str(payload["model"]))
                if command == "ollama.activate":
                    return await self.activate(str(payload["model"]))
                if command == "ollama.unload":
                    return await self.unload_all()
                if command == "ollama.delete":
                    return await self.delete(str(payload["model"]))
                if command == "hf.list_files":
                    return await self.huggingface_files(str(payload["repo_url"]), payload.get("hf_token"))
                if command == "model.import.pull":
                    return await self.pull_model(str(payload["name"]), on_progress)
                if command == "model.import.url":
                    return await self.import_url(
                        str(payload["url"]),
                        str(payload["name"]),
                        payload.get("hf_token"),
                        payload.get("options"),
                        on_progress,
                    )
                if command == "model.import.file":
                    return await self.import_file(
                        str(payload["path"]),
                        str(payload["name"]),
                        payload.get("options"),
                        on_progress,
                    )
        except TimeoutError as exc:
            raise OllamaCommandError(f"Ollama operation timed out after {timeout} seconds") from exc
        except httpx.ConnectError as exc:
            self.online = False
            self.snapshot["ollama_available"] = False
            raise OllamaUnavailable("Cannot connect to Ollama. Check OLLAMA_HOST and Windows Firewall.") from exc
        raise OllamaCommandError(f"Unsupported Ollama operation: {command}")

    async def stream(
        self,
        command: str,
        payload: dict[str, Any] | None = None,
        timeout: int = 1800,
    ) -> AsyncIterator[dict[str, Any]]:
        if command != "ollama.chat":
            raise OllamaCommandError(f"Unsupported Ollama stream: {command}")
        if not self.online and not await self.refresh_status():
            raise OllamaUnavailable("Ollama is offline. Check that it is running on the Windows host.")
        try:
            async with asyncio.timeout(timeout):
                async with self._client().stream(
                    "POST",
                    "/api/chat",
                    json={**(payload or {}), "stream": True},
                    timeout=httpx.Timeout(1800.0, connect=10.0, read=None),
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        try:
                            yield json.loads(line)
                        except json.JSONDecodeError:
                            continue
        except TimeoutError as exc:
            raise OllamaCommandError(f"Generation timed out after {timeout} seconds") from exc
        except httpx.ConnectError as exc:
            self.online = False
            self.snapshot["ollama_available"] = False
            raise OllamaUnavailable("Cannot connect to Ollama") from exc
        except httpx.HTTPStatusError as exc:
            raise OllamaCommandError(f"Ollama chat failed with HTTP {exc.response.status_code}: {exc.response.text[:1000]}") from exc
        except httpx.HTTPError as exc:
            raise OllamaCommandError(f"Ollama chat failed: {exc}") from exc


ollama_manager = OllamaManager()
