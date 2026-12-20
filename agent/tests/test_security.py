from pathlib import Path

import pytest

from llm_agent.security import UnsafeUrl, ensure_allowed_path, validate_public_url


def test_rejects_localhost():
    with pytest.raises(UnsafeUrl):
        validate_public_url("http://127.0.0.1:11434/api/tags")


def test_rejects_non_http_scheme():
    with pytest.raises(UnsafeUrl):
        validate_public_url("file:///C:/Windows/win.ini")


def test_path_must_be_inside_allowed_root(tmp_path):
    root = tmp_path / "models"
    root.mkdir()
    model = root / "model.gguf"
    model.write_bytes(b"gguf")
    assert ensure_allowed_path(str(model), (root,)) == model.resolve()
    with pytest.raises(PermissionError):
        ensure_allowed_path(str(tmp_path), (root,))
