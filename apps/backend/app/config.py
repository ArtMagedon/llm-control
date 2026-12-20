from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "LLM Control"
    environment: str = "production"
    public_base_url: str = "https://llm.mikosmart.opik.net"
    database_path: str = "./data/llm-control.db"
    uploads_path: str = "./uploads"
    admin_username: str = "admin"
    admin_password: str = ""
    agent_token: str = ""
    compute_node_id: str = "main-pc"
    session_ttl_seconds: int = 86400
    cookie_secure: bool = True
    heartbeat_timeout_seconds: int = 30
    agent_command_timeout_seconds: int = 30
    generation_timeout_seconds: int = 1800
    max_upload_bytes: int = 20 * 1024 * 1024 * 1024
    wake_mac: str = ""
    wake_broadcast: str = "255.255.255.255"
    wake_port: int = 9
    wake_retries: int = 3
    wake_timeout_seconds: int = 30
    default_context_size: int = 8192


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
