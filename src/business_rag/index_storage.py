"""Link the synchronization manifest to a dedicated Qdrant collection."""

from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from importlib.metadata import version
from uuid import UUID, uuid4

from qdrant_client import QdrantClient, models

from business_rag.access import require_access
from business_rag.config import ProjectConfig
from business_rag.ingestion import MAX_TOKENS, PIPELINE_VERSION, Chunk, Ingestion, PreparedDocument, _digest
from business_rag.model_runtime import EMBEDDING_MODEL, EMBEDDING_PASSAGE_MAX_LENGTH
from business_rag.storage import DENSE_SIZE, StorageError, _check_collection, _initialize_storage
from business_rag.sync_state import (
    Binding, JsonSyncStateRepository, PointVersion, SyncError, SyncState, SyncStateRepository,
)

BINDING_KEY = "business_rag"
PIPELINE_SYNC_REQUIRED = "document_pipeline_sync_required"


def binding_for(config: ProjectConfig, index_id: UUID) -> Binding:
    source = config.source
    normalization = config.normalization
    pipeline = _digest({
        "drive_scope": "full_folder_tree",
        "shared_drive": source.shared_drive,
        "export_types": source.export_mime_types,
        "revision": PIPELINE_VERSION,
        "docling": version("docling"),
        "model": EMBEDDING_MODEL,
        "embedding_revision": config.models.embedding_revision,
        "embedding_passage_max_length": EMBEDDING_PASSAGE_MAX_LENGTH,
        "dimensions": DENSE_SIZE,
        "max_tokens": MAX_TOKENS,
        "word_conversion": normalization.word_conversion,
        "ocr_enabled": normalization.pdf.ocr_enabled,
        "exclude_sheets": sorted(normalization.exclude_sheets),
        "exclude_ranges": {key: sorted(value) for key, value in normalization.exclude_ranges.items()},
        "access_policy": config.acl.policy,
    })
    return Binding(
        index_id=index_id, project_id=config.project_id, folder_id=source.folder_id,
        collection=config.storage.collection, pipeline=pipeline,
    )


def chunk_payload(document: PreparedDocument, chunk: Chunk, embedding_revision: str) -> dict:
    file = document.source
    return {
        "project_id": document.project_id,
        "document_id": file.id,
        "chunk_id": str(chunk.point_id),
        "section_id": chunk.section_id,
        "section": list(chunk.headings),
        "content": chunk.text,
        "content_hash": chunk.content_hash,
        "locations": [asdict(position) for position in chunk.positions],
        "pages": list(chunk.pages),
        "source_url": file.url,
        "source_name": file.name,
        "source_version": file.version,
        "source_modified_time": file.modified_time,
        "module": "unknown",
        "rule_id": None,
        "version": "unknown",
        "status": "unknown",
        "active": False,
        "acl": file.permissions,
        "acl_known": file.permissions is not None,
        "embedding_version": embedding_revision,
    }


def version_payload(payload: dict, generation: UUID, updated_at: datetime) -> dict:
    return {
        **payload, "generation": str(generation), "payload_hash": _digest(payload),
        "updated_at": updated_at.isoformat(),
    }


def document_pipeline(fingerprint: Callable[[str], str], extension: str) -> str:
    try:
        return fingerprint(extension)
    except (OSError, RuntimeError, ValueError):
        raise SyncError("pipeline_fingerprint_unavailable") from None


class IndexStorage:
    def __init__(
        self, config: ProjectConfig, client: QdrantClient, repository: SyncStateRepository | None = None,
        *, fingerprint: Callable[[str], str] | None = None,
    ):
        self.config = config
        self.client = client
        self.collection = config.storage.collection
        self.fingerprint = fingerprint or Ingestion(config, count_tokens=len).pipeline_fingerprint
        self.state = repository if repository is not None else JsonSyncStateRepository(
            config.storage.sync_state_path, config.timeout_seconds,
        )

    def _metadata(self) -> dict:
        try:
            _check_collection(self.client, self.collection)
            return self.client.get_collection(self.collection).config.metadata or {}
        except (StorageError, ValueError, RuntimeError, OSError):
            raise SyncError("index_invalid_restore_or_rebuild") from None

    def _check_binding(self, state: SyncState) -> None:
        if state.binding != binding_for(self.config, state.binding.index_id):
            raise SyncError("binding_changed_restore_or_rebuild")
        if self._metadata().get(BINDING_KEY) != state.binding.model_dump(mode="json"):
            raise SyncError("index_binding_missing_or_changed_restore_or_rebuild")

    def load(self) -> SyncState:
        state = self.state.load()
        if state is None:
            raise SyncError("manifest_missing_initialize_or_restore")
        if state.initializing:
            raise SyncError("initialization_incomplete")
        self._check_binding(state)
        return state

    def initialize(self, state: SyncState | None) -> None:
        current = self._metadata()
        if state is not None and not state.initializing:
            self._check_binding(state)
            self.check_inventory(state)
            return
        if self.client.count(self.collection, exact=True).count:
            raise SyncError("unbound_index_not_empty")
        if state is None:
            if BINDING_KEY in current:
                raise SyncError("manifest_missing_restore_or_rebuild")
            state = SyncState(binding=binding_for(self.config, uuid4()), initializing=True)
            self.state.save(state)
        if state.binding != binding_for(self.config, state.binding.index_id):
            raise SyncError("binding_changed_restore_or_rebuild")
        metadata = state.binding.model_dump(mode="json")
        if BINDING_KEY in current and current[BINDING_KEY] != metadata:
            raise SyncError("index_binding_missing_or_changed_restore_or_rebuild")
        if BINDING_KEY not in current:
            if not self.client.update_collection(self.collection, metadata={BINDING_KEY: metadata}):
                raise SyncError("index_binding_write_failed")
        self._check_binding(state)
        self.state.save(state.model_copy(update={"initializing": False}))

    def inventory(self, file_id: str | None = None) -> dict[str, dict[UUID, PointVersion]]:
        points = defaultdict(dict)
        offset = None
        query_filter = None
        if file_id is not None:
            query_filter = models.Filter(must=[models.FieldCondition(
                key="document_id", match=models.MatchValue(value=file_id),
            )])
        while True:
            try:
                records, offset = self.client.scroll(
                    self.collection, scroll_filter=query_filter, offset=offset, limit=256,
                    with_vectors=False, with_payload=[
                        "project_id", "document_id", "chunk_id", "generation", "content_hash", "payload_hash",
                    ],
                )
            except (ValueError, RuntimeError, OSError):
                raise SyncError("index_read_failed") from None
            for record in records:
                payload = record.payload or {}
                try:
                    owner = payload["document_id"]
                    point_id = UUID(str(record.id))
                    if (not isinstance(owner, str) or not owner or
                            payload.get("project_id") != self.config.project_id or
                            payload.get("chunk_id") != str(point_id)):
                        raise ValueError("Invalid point owner")
                    points[owner][point_id] = PointVersion(
                        generation=payload["generation"], content_hash=payload["content_hash"],
                        payload_hash=payload["payload_hash"],
                    )
                except (KeyError, ValueError):
                    raise SyncError("index_points_invalid_restore_or_rebuild") from None
            if offset is None:
                return dict(points)

    def check_inventory(self, state: SyncState) -> dict[str, dict[UUID, PointVersion]]:
        actual = self.inventory()
        for file_id in actual.keys() | state.documents.keys():
            if file_id in state.pending_operations:
                continue
            record = state.documents.get(file_id)
            if actual.get(file_id, {}) != (record.points if record else {}):
                raise SyncError("index_points_mismatch_restore_or_rebuild")
        return actual

    def stale_documents(self, state: SyncState) -> set[str]:
        current: dict[str, str | None] = {}
        stale = set()
        for file_id, record in state.documents.items():
            extension = record.extension
            if extension not in current:
                try:
                    current[extension] = document_pipeline(self.fingerprint, extension)
                except SyncError:
                    # A missing converter must not expose its old output.
                    current[extension] = None
            if current[extension] != record.pipeline:
                stale.add(file_id)
        return stale

    @contextmanager
    def read_compatible(self) -> Iterator[tuple[SyncState, set[str]]]:
        """Hold the inventory lock and identify IDs to exclude before querying."""
        with self.state.lock():
            state = self.load()
            if state.pending_operations:
                raise SyncError("recovery_required")
            self.check_inventory(state)
            yield state, self.stale_documents(state)

    @contextmanager
    def read_evidence(self) -> Iterator[SyncState]:
        """Evaluation requires a complete, compatible snapshot."""
        with self.read_compatible() as (state, stale):
            if stale:
                raise SyncError(PIPELINE_SYNC_REQUIRED)
            yield state

    def read_status(self, project_id: str | None = None) -> SyncState:
        require_access(self.config, "read", self.config.project_id if project_id is None else project_id)
        with self.state.lock():
            state = self.load()
            self.check_inventory(state)
            return state

    def _write(self, method, **kwargs) -> None:
        try:
            result = method(self.collection, wait=True, **kwargs)
        except (ValueError, RuntimeError, OSError):
            raise SyncError("index_write_failed") from None
        if result.status != models.UpdateStatus.COMPLETED:
            raise SyncError("index_write_unconfirmed")

    def apply(
        self, observed: dict[UUID, PointVersion], payloads: dict[UUID, dict],
        vectors: dict[UUID, dict] | None,
    ) -> None:
        # Check new IDs even when they are absent from the current file inventory.
        new_ids = payloads.keys() - observed.keys()
        if new_ids:
            try:
                collisions = self.client.retrieve(
                    self.collection, ids=[str(point_id) for point_id in new_ids],
                    with_payload=False, with_vectors=False,
                )
            except (ValueError, RuntimeError, OSError):
                raise SyncError("index_read_failed") from None
            if collisions:
                raise SyncError("index_point_id_collision")
        if vectors is not None and payloads:
            self._write(self.client.upsert, points=[
                models.PointStruct(id=str(point_id), payload=payload, vector=vectors[point_id])
                for point_id, payload in payloads.items()
            ])
        elif payloads:
            for point_id, payload in payloads.items():
                self._write(self.client.overwrite_payload, payload=payload, points=[str(point_id)])
        stale = observed.keys() - payloads.keys()
        if stale:
            self._write(self.client.delete, points_selector=[str(point_id) for point_id in stale])


def initialize_index(config: ProjectConfig) -> None:
    repository = JsonSyncStateRepository(config.storage.sync_state_path, config.timeout_seconds)
    with repository.lock():
        state = repository.load()
        # Once a manifest exists, absence of the collection is a recovery condition.
        try:
            with _initialize_storage(config.storage, allow_create=state is None) as client:
                IndexStorage(config, client, repository).initialize(state)
        except StorageError as exc:
            if state is not None and "already in use" not in str(exc):
                raise SyncError("index_invalid_restore_or_rebuild") from None
            raise
