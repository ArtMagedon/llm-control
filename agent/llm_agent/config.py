import os
from dataclasses import dataclass
from dotenv import load_dotenv
from pathlib import Path


@dataclass(frozen=True)
class AgentConfig:
    server_url: str
    token: str
    node_id: str
    ollama_url: str
    reconnect_interval: int
    heartbeat_interval: int
    staging_dir: Path
    allowed_roots: tuple[Path, ...]
    max_download_bytes: int

    @classmethod
    def from_env(cls) -> "AgentConfig":
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        roots = os.getenv("LLM_AGENT_ALLOWED_ROOTS", str(Path.home() / "Downloads"))
        parsed_roots = tuple(Path(item.strip()).expanduser().resolve() for item in roots.split(";") if item.strip())
        staging = Path(os.getenv("LLM_AGENT_STAGING_DIR", str(Path.home() / "LLM-Control" / "staging"))).expanduser()
        staging.mkdir(parents=True, exist_ok=True)
        return cls(
            server_url=os.getenv("LLM_CONTROL_URL", "https://llm.mikosmart.opik.net").rstrip("/"),
            token=os.getenv("LLM_AGENT_TOKEN", ""),
            node_id=os.getenv("LLM_AGENT_NODE_ID", "main-pc"),
            ollama_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"),
            reconnect_interval=max(1, int(os.getenv("LLM_AGENT_RECONNECT_INTERVAL", "5"))),
            heartbeat_interval=max(3, int(os.getenv("LLM_AGENT_HEARTBEAT_INTERVAL", "10"))),
            staging_dir=staging.resolve(),
            allowed_roots=parsed_roots,
            max_download_bytes=max(1024, int(os.getenv("LLM_AGENT_MAX_DOWNLOAD_BYTES", str(20 * 1024 * 1024 * 1024)))),
        )
