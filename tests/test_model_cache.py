import sys

import pytest

from business_rag.config import ConfigError, load_config
from business_rag.model_runtime import ModelRuntime


def test_model_runtime_does_not_import_model_libraries_at_startup(config_path, tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("HF_HUB_CACHE", raising=False)
    before = set(sys.modules)
    runtime = ModelRuntime(load_config(config_path))
    assert runtime.cache == tmp_path / "cache" / "hub"
    assert not runtime.cache.exists()
    assert not {"FlagEmbedding", "huggingface_hub", "torch"}.intersection(set(sys.modules) - before)


def test_model_cache_cannot_use_project_data_area(config_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(config_path.parent / "data" / "models"))
    monkeypatch.delenv("HF_HUB_CACHE", raising=False)
    with pytest.raises(ConfigError, match="outside project data"):
        ModelRuntime(load_config(config_path))
