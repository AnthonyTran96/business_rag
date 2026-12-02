"""On-demand reconciliation of Drive files and their local index."""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from itertools import batched
from math import isfinite
from operator import index
from uuid import UUID, uuid4

from qdrant_client import QdrantClient, models

from business_rag.config import ProjectConfig
from business_rag.drive_auth import DriveAuthError, load_credentials
from business_rag.drive_http import GoogleDriveTransport
from business_rag.drive_source import BINARY_FORMATS, DriveError, DriveFile, DriveSource, ScanResult
from business_rag.index_storage import (
    IndexStorage, check_document_pipelines, chunk_payload, document_pipeline, version_payload,
)
from business_rag.ingestion import Ingestion, _digest
from business_rag.model_runtime import ModelRuntime
from business_rag.normalization import NormalizationError
from business_rag.storage import DENSE_SIZE
from business_rag.sync_state import (
    Change, IndexedFile, PendingOperation, PointVersion, SyncError, SyncIssue, SyncState, SyncStatus,
)


@dataclass
class SyncReport:
    project_id: str
    status: SyncStatus = "failed"
    added: int = 0
    updated: int = 0
    metadata_updated: int = 0
    removed: int = 0
    embedded_chunks: int = 0
    last_checked_at: datetime | None = None
    last_success_at: datetime | None = None
    issues: list[SyncIssue] = field(default_factory=list)


@dataclass
class _Run:
    state: SyncState
    report: SyncReport
    pipelines: dict[str, str] = field(default_factory=dict)
    handled: int = 0


def _vectors(output: Mapping, count: int) -> list[dict]:
    try:
        dense_vectors, sparse_vectors = output["dense_vecs"], output["lexical_weights"]
        if len(dense_vectors) != count or len(sparse_vectors) != count:
            raise ValueError("Unexpected embedding count")
        vectors = []
        for dense, sparse in zip(dense_vectors, sparse_vectors, strict=True):
            dense = [float(value) for value in dense]
            weights = {
                int(token) if isinstance(token, str) else index(token): float(weight)
                for token, weight in sparse.items()
            }
            if (len(dense) != DENSE_SIZE or not all(map(isfinite, dense))
                    or len(weights) != len(sparse)
                    or any(not 0 <= token < 2**32 or not isfinite(weight)
                           for token, weight in weights.items())):
                raise ValueError("Invalid embedding")
            tokens = sorted(weights)
            vectors.append({"dense": dense, "sparse": models.SparseVector(
                indices=tokens, values=[weights[token] for token in tokens],
            )})
        return vectors
    except (KeyError, AttributeError, TypeError, ValueError, OverflowError):
        raise SyncError("embedding_invalid") from None


class DocumentSync:
    def __init__(
        self, store: IndexStorage, source: DriveSource, ingestion: Ingestion,
        embed_batch: Callable[[list[str]], Mapping],
        *, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ):
        self.store = store
        self.config = store.config
        if source.config != self.config.source or ingestion.config != self.config:
            raise SyncError("sync_scope_mismatch")
        self.source = source
        self.ingestion = ingestion
        self.embed_batch = embed_batch
        self.clock = clock

    def _save(self, run: _Run, **changes) -> None:
        state = run.state.model_copy(update=changes)
        self.store.state.save(state)
        run.state = state

    def _pipeline(self, run: _Run, extension: str) -> str:
        if extension not in run.pipelines:
            run.pipelines[extension] = document_pipeline(self.ingestion.pipeline_fingerprint, extension)
        return run.pipelines[extension]

    def sync(self) -> SyncReport:
        report = SyncReport(self.config.project_id)
        try:
            with self.store.state.lock():
                self._sync_locked(report)
        except SyncError as exc:
            report.status = "in_progress" if exc.code == "in_progress" else "failed"
            report.issues.append(SyncIssue(code=exc.code))
        return report

    def _sync_locked(self, report: SyncReport) -> None:
        state = self.store.load()
        report.last_checked_at = state.last_checked_at
        report.last_success_at = state.last_success_at
        actual = self.store.check_inventory(state)
        run = _Run(state, report, check_document_pipelines(state, self.ingestion.pipeline_fingerprint))

        checked = self.clock()
        self._save(run, last_checked_at=checked)
        report.last_checked_at = checked
        try:
            scan = self.source.scan()
        except DriveError as exc:
            scan = ScanResult(issues=[(exc.file_id or self.config.source.folder_id, exc.code)])
        report.issues.extend(SyncIssue(code=code, file_id=file_id) for file_id, code in scan.issues)
        for file_id, operation in state.pending_operations.items():
            if not self._handle(run, file_id, self._recover, operation, actual.get(file_id, {}), scan):
                self._finish(run)
                return

        mapping_hash = _digest(self.config.normalization.business_mapping)
        file_ids = scan.files.keys() | run.state.documents.keys()
        for file_id in sorted(file_ids):
            if not self._handle(run, file_id, self._reconcile, scan, mapping_hash):
                # A write that reached Qdrant needs recovery before further writes.
                if file_id in run.state.pending_operations:
                    break
        self._finish(run)

    def _handle(self, run: _Run, file_id: str, operation, *args) -> bool:
        try:
            run.handled += int(operation(run, file_id, *args))
        except (DriveError, NormalizationError, SyncError) as exc:
            if exc.code == "state_write_failed":
                raise
            run.report.issues.append(SyncIssue(code=exc.code, file_id=file_id))
            return False
        return True

    def _finish(self, run: _Run) -> None:
        report = run.report
        if report.issues:
            report.status = "partial_failure" if run.handled else "failed"
        else:
            changed = report.added + report.updated + report.metadata_updated + report.removed
            report.status = "updated" if changed else "up_to_date"
        success = run.state.last_success_at if report.issues else self.clock()
        self._save(run, status=report.status, last_success_at=success, issues=tuple(report.issues))
        report.last_success_at = success

    def _commit(self, run: _Run, file_id: str, operation: PendingOperation) -> None:
        documents = dict(run.state.documents)
        if operation.target is None:
            documents.pop(file_id, None)
        else:
            documents[file_id] = operation.target
        pending = dict(run.state.pending_operations)
        del pending[file_id]
        self._save(run, documents=documents, pending_operations=pending)
        category = operation.change
        setattr(run.report, category, getattr(run.report, category) + 1)

    def _apply(
        self, run: _Run, file_id: str, previous: IndexedFile | None, target: IndexedFile | None,
        observed: dict[UUID, PointVersion], change: Change, payloads: dict[UUID, dict],
        vectors: dict[UUID, dict] | None,
    ) -> None:
        operation = PendingOperation(change=change, previous=previous, target=target, observed=observed)
        self._save(run, pending_operations={**run.state.pending_operations, file_id: operation})
        self.store.apply(observed, payloads, vectors)
        expected = target.points if target else {}
        if self.store.inventory(file_id).get(file_id, {}) != expected:
            raise SyncError("index_target_unconfirmed")
        self._commit(run, file_id, operation)

    def _recover(
        self, run: _Run, file_id: str, operation: PendingOperation,
        observed: dict[UUID, PointVersion], scan: ScanResult,
    ) -> bool:
        previous = operation.previous.points if operation.previous else {}
        target = operation.target.points if operation.target else {}
        if observed == target:
            self._commit(run, file_id, operation)
            return True
        if observed == previous:
            pending = dict(run.state.pending_operations)
            del pending[file_id]
            self._save(run, pending_operations=pending)
            return False
        if not (operation.observed.keys() & target.keys()) <= observed.keys():
            raise SyncError("recovery_points_missing_restore_or_rebuild")
        for point_id, point in observed.items():
            if point not in (previous.get(point_id), target.get(point_id), operation.observed.get(point_id)):
                raise SyncError("recovery_points_unexpected_restore_or_rebuild")
        if file_id not in scan.files:
            self._verify_removal(file_id, scan)
            self._apply(run, file_id, operation.previous, None, observed, "removed", {}, None)
        else:
            self._prepare(run, file_id, scan, _digest(self.config.normalization.business_mapping),
                          observed, recovery=True)
        return True

    def _verify_removal(self, file_id: str, scan: ScanResult) -> None:
        if not scan.complete or self.source.classify_missing(file_id, scan) not in (
            "outside", "deleted", "access_revoked",
        ):
            raise SyncError("source_file_unverified")

    def _reconcile(self, run: _Run, file_id: str, scan: ScanResult, mapping_hash: str) -> bool:
        previous = run.state.documents.get(file_id)
        if file_id not in scan.files:
            self._verify_removal(file_id, scan)
            self._apply(run, file_id, previous, None, previous.points, "removed", {}, None)
            return True
        file = scan.files[file_id]
        mime = self.config.source.export_mime_types.get(file.mime_type, file.mime_type)
        if mime not in BINARY_FORMATS and previous is None:
            return False
        if file.can_download is False:
            raise SyncError("permission_denied")
        if (previous and (file.version or file.modified_time or file.md5_checksum)
                and previous.source_hash == _digest(asdict(file)) and previous.mapping_hash == mapping_hash):
            return True
        self._prepare(run, file_id, scan, mapping_hash, previous.points if previous else {})
        return True

    def _prepare(
        self, run: _Run, file_id: str, scan: ScanResult, mapping_hash: str,
        observed: dict[UUID, PointVersion], *, recovery: bool = False,
    ) -> None:
        download = self.source.download(file_id, scan)
        document = self.ingestion.prepare(
            download, pipeline_fingerprint=self._pipeline(run, download.extension),
        )
        if document.project_id != self.config.project_id or document.source.id != file_id:
            raise SyncError("document_scope_mismatch")
        if not document.chunks:
            raise SyncError("empty_document")
        if document.pipeline_fingerprint != self._pipeline(run, download.extension):
            raise SyncError("document_pipeline_changed_restore_or_rebuild")
        generation = uuid4()
        updated_at = self.clock()
        payloads = {
            chunk.point_id: version_payload(
                chunk_payload(document, chunk, self.config.models.embedding_revision), generation, updated_at,
            ) for chunk in document.chunks
        }
        if len(payloads) != len(document.chunks):
            raise SyncError("duplicate_chunk_id")
        points = {
            point_id: PointVersion(generation=generation, content_hash=payload["content_hash"],
                                   payload_hash=payload["payload_hash"])
            for point_id, payload in payloads.items()
        }
        file = document.source
        target = IndexedFile(
            version=file.version, modified_time=file.modified_time, checksum=file.md5_checksum,
            source_hash=_digest(asdict(file)), mapping_hash=mapping_hash, extension=download.extension,
            pipeline=document.pipeline_fingerprint, content_hash=document.content_hash,
            metadata_hash=document.metadata_fingerprint, points=points,
        )
        previous = run.state.documents.get(file_id)
        same_content = (previous is not None and points.keys() == previous.points.keys()
                        and all(point.content_hash == previous.points[key].content_hash
                                for key, point in points.items()))
        can_reuse_vectors = points.keys() == observed.keys() and all(
            point.content_hash == observed[key].content_hash for key, point in points.items()
        )
        if can_reuse_vectors and previous:
            if not recovery and same_content and all(
                point.payload_hash == previous.points[key].payload_hash for key, point in points.items()
            ):
                self._save(run, documents={
                    **run.state.documents, file_id: target.model_copy(update={"points": previous.points}),
                })
                return
            change = "metadata_updated" if same_content else "updated"
            self._apply(run, file_id, previous, target, observed, change, payloads, None)
            return
        vectors = {}
        for batch in batched(document.chunks, self.config.models.batch_size):
            try:
                output = self.embed_batch([chunk.text for chunk in batch])
            except Exception:
                raise SyncError("embedding_failed") from None
            embedded = _vectors(output, len(batch))
            vectors.update((chunk.point_id, vector) for chunk, vector in zip(batch, embedded, strict=True))
            run.report.embedded_chunks += len(embedded)
        change = "updated" if previous else "added"
        self._apply(run, file_id, previous, target, observed, change, payloads, vectors)


def sync_project(config: ProjectConfig, client: QdrantClient) -> SyncReport:
    """Run synchronization with the configured Drive account and an open client."""
    try:
        credentials = load_credentials(config)
    except DriveAuthError:
        return SyncReport(config.project_id, issues=[SyncIssue(code="drive_authorization_required")])
    with GoogleDriveTransport(credentials, config.timeout_seconds) as transport:
        source = DriveSource(config.source, transport)
        runtime = ModelRuntime(config)
        return DocumentSync(IndexStorage(config, client), source, Ingestion(config), runtime.embed_batch).sync()
