from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LLM Control"
    environment: str = "production"
    database_path: str = "./data/llm-control.db"
    uploads_path: str = "./data/uploads"

    admin_username: str = "admin"
    admin_password: str = ""

    cookie_secure: bool = False
    session_ttl_seconds: int = 86400

    ollama_base_url: str = "http://host.docker.internal:11434"
    ollama_timeout_seconds: int = 30
    generation_timeout_seconds: int = 1800

    max_upload_bytes: int = 20 * 1024 * 1024 * 1024
    default_context_size: int = 8192


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
