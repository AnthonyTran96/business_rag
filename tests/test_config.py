from pathlib import Path

import pytest
import yaml

from business_rag.config import ConfigError, load_config


def test_paths_resolve_from_config(config_path, monkeypatch, tmp_path):
    with config_path.open("a", encoding="utf-8") as stream:
        stream.write("  path: ./data/logs/startup.jsonl\n")
    monkeypatch.chdir(tmp_path)

    config = load_config(config_path)
    assert config.storage.qdrant_path == config_path.parent / "data" / "qdrant"
    assert config.storage.sync_state_path.is_relative_to(config_path.parent / "data")
    assert config.source.credentials_path.parent == config_path.parent / "credentials"
    assert config.logging.path == config_path.parent / "data" / "logs" / "startup.jsonl"


@pytest.mark.parametrize(
    ("section", "key", "value", "error"),
    [
        ("source", "folder_id", None, "source.folder_id"),
        ("models", "batch_size", 0, "models.batch_size"),
        ("models", "embedding_revision", "main", "models.embedding_revision"),
        ("retrieval", "final_top_k", 31, "retrieval.final_top_k"),
    ],
)
def test_invalid_config_identifies_field(config_path, section, key, value, error):
    document = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if value is None:
        document[section].pop(key)
    else:
        document[section][key] = value
    config_path.write_text(yaml.safe_dump(document), encoding="utf-8")

    with pytest.raises(ConfigError, match=error):
        load_config(config_path)
    assert not (config_path.parent / "data").exists()
