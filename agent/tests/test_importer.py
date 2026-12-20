from pathlib import Path

from llm_agent.importer import ModelImporter


def test_modelfile_serializes_supported_parameters(tmp_path):
    content = ModelImporter.make_modelfile(
        tmp_path / "test.gguf",
        {"parameters": {"temperature": 0.2, "num_ctx": 8192, "ignored": "x"}, "system": "Be concise"},
    )
    assert "FROM " in content
    assert "PARAMETER temperature 0.2" in content
    assert "PARAMETER num_ctx 8192" in content
    assert "ignored" not in content
    assert "Be concise" in content


def test_modelfile_escapes_system_payload(tmp_path):
    content = ModelImporter.make_modelfile(
        Path("model.gguf"),
        {"system": 'Use """ carefully'},
    )
    assert 'SYSTEM """' in content
