"""Persistent state for one configured synchronization scope."""

import os
from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal, Protocol
from uuid import UUID

from filelock import FileLock, Timeout
from pydantic import AwareDatetime, Field, ValidationError, model_validator

from business_rag.config import ConfigSection

SyncStatus = Literal["updated", "up_to_date", "partial_failure", "failed", "in_progress"]
Change = Literal["added", "updated", "metadata_updated", "removed"]


class SyncError(RuntimeError):
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


class SyncIssue(ConfigSection):
    code: str
    file_id: str | None = None


class Binding(ConfigSection):
    schema_version: Literal[1] = 1
    index_id: UUID
    project_id: str
    folder_id: str
    collection: str
    pipeline: str


class PointVersion(ConfigSection):
    generation: UUID
    content_hash: str
    payload_hash: str


class IndexedFile(ConfigSection):
    version: str | None
    modified_time: str | None
    checksum: str | None
    source_hash: str
    extension: str
    pipeline: str
    content_hash: str
    metadata_hash: str
    points: dict[UUID, PointVersion]

    @model_validator(mode="before")
    @classmethod
    def discard_legacy_mapping_hash(cls, value):
        if isinstance(value, dict) and "mapping_hash" in value:
            value = value.copy()
            del value["mapping_hash"]
        return value


class PendingOperation(ConfigSection):
    change: Change
    previous: IndexedFile | None
    target: IndexedFile | None
    observed: dict[UUID, PointVersion]

    @model_validator(mode="after")
    def check_target(self):
        if (self.change == "removed") != (self.target is None):
            raise ValueError("Pending target does not match operation")
        if (self.change == "added") != (self.previous is None) and self.change != "removed":
            raise ValueError("Pending operation does not match prior state")
        return self


class SyncState(ConfigSection):
    binding: Binding
    initializing: bool = False
    status: SyncStatus | None = None
    last_checked_at: AwareDatetime | None = None
    last_success_at: AwareDatetime | None = None
    documents: dict[str, IndexedFile] = Field(default_factory=dict)
    pending_operations: dict[str, PendingOperation] = Field(default_factory=dict)
    issues: tuple[SyncIssue, ...] = ()

    @model_validator(mode="after")
    def check_consistency(self):
        if self.initializing and any((
            self.documents, self.pending_operations, self.status,
            self.last_checked_at, self.last_success_at, self.issues,
        )):
            raise ValueError("Unfinished storage initialization contains synchronization state")
        if any(self.documents.get(file_id) != op.previous
               for file_id, op in self.pending_operations.items()):
            raise ValueError("Pending operations do not match committed documents")
        if self.last_success_at is not None and self.last_checked_at is None:
            raise ValueError("Missing last check time")
        return self


class SyncStateRepository(Protocol):
    def lock(self) -> AbstractContextManager[None]: ...

    def load(self) -> SyncState | None: ...

    def save(self, state: SyncState) -> None: ...


class JsonSyncStateRepository:
    def __init__(self, path: Path, timeout: float):
        self.path = path
        self.timeout = timeout

    @contextmanager
    def lock(self) -> Iterator[None]:
        try:
            # Separate lock instances prevent reentrant calls from entering the same scope.
            guard = FileLock(self.path.with_name(self.path.name + ".lock"))
            guard.acquire(timeout=self.timeout)
        except Timeout:
            raise SyncError("in_progress") from None
        except OSError:
            raise SyncError("state_lock_failed") from None
        try:
            yield
        finally:
            guard.release()

    def load(self) -> SyncState | None:
        try:
            data = self.path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError:
            raise SyncError("state_read_failed") from None
        try:
            return SyncState.model_validate_json(data)
        except ValidationError:
            raise SyncError("manifest_invalid_restore_or_rebuild") from None

    def save(self, state: SyncState) -> None:
        temporary = None
        try:
            data = state.model_dump_json()
            SyncState.model_validate_json(data)
            with NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            temporary = None
            if hasattr(os, "O_DIRECTORY"):
                directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
        except (OSError, ValidationError):
            raise SyncError("state_write_failed") from None
        finally:
            if temporary is not None:
                with suppress(OSError):
                    temporary.unlink(missing_ok=True)
