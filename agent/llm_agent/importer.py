import asyncio
import hashlib
import json
import re
import shutil
import socket
from pathlib import Path
from urllib.parse import quote, urlparse

import httpx

from .config import AgentConfig
from .ollama import OllamaClient
from .security import UnsafeUrl, ensure_allowed_path, validate_public_url


class ModelImporter:
    def __init__(self, config: AgentConfig, ollama: OllamaClient):
        self.config = config
        self.ollama = ollama
        self.http = httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0), trust_env=False)

    async def close(self) -> None:
        await self.http.aclose()

    async def _download(self, url: str, destination: Path, token: str | None = None,
                        progress=None) -> tuple[int, str]:
        current = url
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        for _ in range(6):
            validate_public_url(current)
            async with self.http.stream("GET", current, headers=headers, follow_redirects=False) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        response.raise_for_status()
                    current = str(response.url.join(location))
                    headers = {}
                    continue
                response.raise_for_status()
                total_header = response.headers.get("content-length")
                total = int(total_header) if total_header and total_header.isdigit() else None
                if total is not None and total > self.config.max_download_bytes:
                    raise ValueError("Remote file exceeds the configured Agent download limit")
                free_bytes = shutil.disk_usage(destination.parent).free
                if total is not None and total > free_bytes:
                    raise OSError("Not enough free disk space for the model download")
                written = 0
                sha = hashlib.sha256()
                with destination.open("wb") as target:
                    async for chunk in response.aiter_bytes(1024 * 1024):
                        if written + len(chunk) > self.config.max_download_bytes:
                            raise ValueError("Remote file exceeds the configured Agent download limit")
                        if len(chunk) > shutil.disk_usage(destination.parent).free:
                            raise OSError("Not enough free disk space for the model download")
                        target.write(chunk)
                        sha.update(chunk)
                        written += len(chunk)
                        if progress:
                            await progress({"status": "downloading", "bytes": written, "total": total})
                return written, sha.hexdigest()
        raise UnsafeUrl("Too many redirects")

    async def hf_files(self, repo_url: str, token: str | None = None) -> dict:
        validate_public_url(repo_url)
        parsed = urlparse(repo_url)
        if parsed.hostname not in {"huggingface.co", "www.huggingface.co"}:
            raise ValueError("Repository URL must point to huggingface.co")
        parts = [part for part in parsed.path.strip("/").split("/") if part]
        if len(parts) < 2:
            raise ValueError("Expected Hugging Face URL: /owner/repository")
        owner, repo = parts[0], parts[1]
        api_url = f"https://huggingface.co/api/models/{quote(owner)}/{quote(repo)}/tree/main?recursive=true"
        validate_public_url(api_url)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        response = await self.http.get(api_url, headers=headers)
        response.raise_for_status()
        entries = response.json()
        files = [
            {"path": item.get("path"), "size": item.get("size")}
            for item in entries
            if str(item.get("path", "")).lower().endswith(".gguf") and item.get("type") == "file"
        ]
        return {"repo": f"{owner}/{repo}", "files": files}

    @staticmethod
    def make_modelfile(path: Path, options: dict | None = None) -> str:
        options = options or {}
        lines = [f"FROM {path.as_posix()}"]
        bounds = {
            "temperature": (0, 2), "top_p": (0, 1), "top_k": (1, 1000),
            "num_ctx": (1, 262144), "num_predict": (1, 262144),
            "repeat_penalty": (0, 10), "seed": (0, 2147483647),
        }
        parameters = options.get("parameters", {})
        if not isinstance(parameters, dict):
            raise ValueError("Modelfile parameters must be an object")
        unknown = set(parameters) - set(bounds)
        if unknown:
            raise ValueError("Unsupported Modelfile parameters: " + ", ".join(sorted(unknown)))
        for key, value in parameters.items():
            minimum, maximum = bounds[key]
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not minimum <= value <= maximum:
                raise ValueError(f"Invalid value for Modelfile parameter {key}")
            lines.append(f"PARAMETER {key} {value}")
        system = options.get("system")
        if isinstance(system, str) and system.strip():
            escaped = system.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
            lines.extend(["SYSTEM " + '"""' + escaped + '"""'])
        return "\n".join(lines) + "\n"

    async def create_model(self, path: Path, name: str, options: dict | None = None,
                           progress=None) -> dict:
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", name):
            raise ValueError("Model name may contain only letters, digits, dot, underscore, colon and hyphen")
        modelfile = self.make_modelfile(path, options)
        last = {}
        async for part in self.ollama.create_from_modelfile(name, modelfile):
            last = part
            if progress:
                await progress({"status": "creating", **part})
            if part.get("error"):
                raise RuntimeError(str(part["error"]))
        return {"name": name, "modelfile": modelfile, "result": last}

    async def import_url(self, url: str, name: str, hf_token: str | None = None,
                         options: dict | None = None, progress=None) -> dict:
        destination = self.config.staging_dir / f"import-{hashlib.sha256(url.encode()).hexdigest()[:16]}.gguf"
        try:
            host = (urlparse(url).hostname or "").lower()
            download_token = hf_token if host == "huggingface.co" or host.endswith(".huggingface.co") else None
            size, sha = await self._download(url, destination, download_token, progress)
            if size < 1024:
                raise ValueError("Downloaded file is too small to be a valid GGUF model")
            with destination.open("rb") as source:
                if source.read(4) != b"GGUF":
                    raise ValueError("Downloaded file does not have a GGUF header")
            result = await self.create_model(destination, name, options, progress)
            return {"size": size, "sha256": sha, **result}
        finally:
            destination.unlink(missing_ok=True)

    async def import_local(self, path: str, name: str, options: dict | None = None,
                           progress=None) -> dict:
        source = ensure_allowed_path(path, self.config.allowed_roots)
        if not source.is_file() or source.suffix.lower() != ".gguf":
            raise ValueError("Selected path must be a GGUF file")
        with source.open("rb") as handle:
            if handle.read(4) != b"GGUF":
                raise ValueError("Selected file does not have a GGUF header")
        return await self.create_model(source, name, options, progress)

    async def import_transfer(self, url: str, name: str, token: str,
                              expected_sha256: str | None = None,
                              options: dict | None = None, progress=None) -> dict:
        destination = self.config.staging_dir / f"upload-{hashlib.sha256(url.encode()).hexdigest()[:16]}.gguf"
        try:
            size, sha = await self._download(url, destination, token, progress)
            if expected_sha256 and sha.lower() != expected_sha256.lower():
                raise ValueError("Transferred file SHA-256 does not match the browser upload")
            if size < 1024:
                raise ValueError("Uploaded file is too small to be a valid GGUF model")
            with destination.open("rb") as source:
                if source.read(4) != b"GGUF":
                    raise ValueError("Uploaded file does not have a GGUF header")
            result = await self.create_model(destination, name, options, progress)
            return {"size": size, "sha256": sha, **result}
        finally:
            destination.unlink(missing_ok=True)
