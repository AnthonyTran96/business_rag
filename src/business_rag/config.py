"""Load project configuration without opening storage or loading models."""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$")]
Revision = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
PositiveInt = Annotated[int, Field(gt=0, strict=True)]


class ConfigError(ValueError):
    """A configuration file could not be read or validated."""


class ConfigSection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceConfig(ConfigSection):
    folder_id: Identifier
    credentials_path: Path


class StorageConfig(ConfigSection):
    qdrant_path: Path
    sync_state_path: Path
    collection: Identifier


class AccessConfig(ConfigSection):
    policy: Literal["single-user"]


class ModelConfig(ConfigSection):
    device: Literal["cpu"]
    embedding_revision: Revision
    reranker_revision: Revision
    batch_size: PositiveInt


class RetrievalConfig(ConfigSection):
    dense_top_k: PositiveInt
    sparse_top_k: PositiveInt
    fusion_top_k: PositiveInt
    final_top_k: PositiveInt


class LogConfig(ConfigSection):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"]
    path: Path | None = None


class ProjectConfig(ConfigSection):
    project_id: Identifier
    source: SourceConfig
    storage: StorageConfig
    acl: AccessConfig
    models: ModelConfig
    timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]
    retrieval: RetrievalConfig
    logging: LogConfig


def load_config(path: Path) -> ProjectConfig:
    try:
        config_path = path.resolve(strict=True)
        with config_path.open(encoding="utf-8-sig") as stream:
            config = ProjectConfig.model_validate(yaml.safe_load(stream))
    except ValidationError as exc:
        problems = []
        for error in exc.errors(include_input=False, include_url=False, include_context=False):
            field = ".".join(str(part) for part in error["loc"]) or "config"
            problems.append(f"{field}: {error['msg']}")
        raise ConfigError("\n".join(problems)) from None
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        location = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        raise ConfigError(f"Invalid YAML{location}") from None
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"Cannot read config: {path}") from exc

    if config.retrieval.final_top_k > config.retrieval.fusion_top_k:
        raise ConfigError("retrieval.final_top_k must be at most retrieval.fusion_top_k")

    base = config_path.parent
    source = config.source.model_copy(
        update={"credentials_path": (base / config.source.credentials_path).resolve()}
    )
    storage = config.storage.model_copy(
        update={
            "qdrant_path": (base / config.storage.qdrant_path).resolve(),
            "sync_state_path": (base / config.storage.sync_state_path).resolve(),
        }
    )
    if config.logging.path is None:
        return config.model_copy(update={"source": source, "storage": storage})
    logging = config.logging.model_copy(update={"path": (base / config.logging.path).resolve()})
    return config.model_copy(update={"source": source, "storage": storage, "logging": logging})
