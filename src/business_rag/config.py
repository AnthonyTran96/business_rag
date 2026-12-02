"""Load project configuration without opening storage or loading models."""

from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError, field_validator, model_validator

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$")]
Revision = Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]
PositiveInt = Annotated[int, Field(gt=0, strict=True)]
BranchName = Annotated[str, Field(min_length=1, pattern=r"^\S(?:[^\r\n]*\S)?$")]
WorkspaceMime = Annotated[str, Field(pattern=r"^application/vnd\.google-apps\.[a-z-]+$")]
ExportMime = Literal[
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/pdf",
]


class ConfigError(ValueError):
    """A configuration file could not be read or validated."""


class ConfigSection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceConfig(ConfigSection):
    folder_id: Identifier
    credentials_path: Path
    token_path: Path | None = None
    allowed_branches: tuple[BranchName, ...] = ()
    shared_drive: StrictBool = False
    max_download_bytes: PositiveInt = 25 * 1024 * 1024
    export_mime_types: dict[WorkspaceMime, ExportMime] = Field(default_factory=dict)

    @field_validator("allowed_branches")
    @classmethod
    def unique_branches(cls, branches: tuple[str, ...]) -> tuple[str, ...]:
        if len(branches) != len(set(branches)):
            raise ValueError("branch names must be unique")
        return branches

    def require_scope(self) -> None:
        if not self.allowed_branches:
            raise ConfigError("source.allowed_branches must specify the Drive branches to scan")


class StorageConfig(ConfigSection):
    qdrant_path: Path
    sync_state_path: Path
    collection: Identifier


class AccessConfig(ConfigSection):
    policy: Literal["single-user"]
    can_read: StrictBool = True
    can_sync: StrictBool = True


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
    rerank: StrictBool = True


class LogConfig(ConfigSection):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"]
    path: Path | None = None


class PdfConfig(ConfigSection):
    artifacts_path: Path | None = None
    max_pages: PositiveInt = 100
    timeout_seconds: PositiveInt = 180
    ocr_enabled: StrictBool = False
    tesseract_command: Path | None = None
    tessdata_path: Path | None = None


class NormalizationConfig(ConfigSection):
    word_conversion: StrictBool = False
    word_timeout_seconds: PositiveInt = 60
    pdf: PdfConfig = Field(default_factory=PdfConfig)
    exclude_sheets: tuple[str, ...] = ()
    exclude_ranges: dict[str, tuple[str, ...]] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def discard_legacy_mapping(cls, value):
        if isinstance(value, dict) and "business_mapping" in value:
            value = value.copy()
            del value["business_mapping"]
        return value


class ProjectConfig(ConfigSection):
    project_id: Identifier
    source: SourceConfig
    storage: StorageConfig
    acl: AccessConfig
    models: ModelConfig
    timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False, strict=True)]
    retrieval: RetrievalConfig
    logging: LogConfig
    normalization: NormalizationConfig = Field(default_factory=NormalizationConfig)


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
    credentials_path = (base / config.source.credentials_path).resolve()
    token_path = (
        (base / config.source.token_path).resolve()
        if config.source.token_path is not None
        else credentials_path.with_name("token.json").resolve()
    )
    if token_path == credentials_path:
        raise ConfigError("source.token_path must be different from source.credentials_path")
    source = config.source.model_copy(
        update={"credentials_path": credentials_path, "token_path": token_path}
    )
    storage = config.storage.model_copy(
        update={
            "qdrant_path": (base / config.storage.qdrant_path).resolve(),
            "sync_state_path": (base / config.storage.sync_state_path).resolve(),
        }
    )
    logging = config.logging
    if logging.path is not None:
        logging = logging.model_copy(update={"path": (base / logging.path).resolve()})
    pdf = config.normalization.pdf
    pdf_paths = {
        field: (base / path).resolve()
        for field in ("artifacts_path", "tesseract_command", "tessdata_path")
        if (path := getattr(pdf, field)) is not None
    }
    normalization = config.normalization.model_copy(update={"pdf": pdf.model_copy(update=pdf_paths)})
    return config.model_copy(update={
        "source": source, "storage": storage, "logging": logging, "normalization": normalization,
    })
