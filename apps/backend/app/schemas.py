from typing import Any
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


class TokenCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    expires_at: str | None = None


class ActivateRequest(BaseModel):
    model: str = Field(min_length=1, max_length=255)


class ModelImportOptions(BaseModel):
    parameters: dict[str, Any] = Field(default_factory=dict)
    system: str | None = Field(default=None, max_length=8192)


class UrlImportRequest(BaseModel):
    url: str = Field(min_length=8, max_length=4096)
    name: str = Field(min_length=1, max_length=255)
    hf_token: str | None = Field(default=None, max_length=4096)
    options: ModelImportOptions = Field(default_factory=ModelImportOptions)


class HuggingFaceFilesRequest(BaseModel):
    repo_url: str = Field(min_length=8, max_length=2048)
    hf_token: str | None = Field(default=None, max_length=4096)


class ModelCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    path: str = Field(min_length=1, max_length=4096)
    modelfile_options: dict[str, Any] = Field(default_factory=dict)


class ModelConfigRequest(BaseModel):
    parameters: dict[str, Any]
