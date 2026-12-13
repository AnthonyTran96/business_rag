"""Read consistent evidence after verifying live access to its Drive source."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from time import monotonic
from urllib.parse import quote
from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError
from qdrant_client import models

from business_rag.access import require_access
from business_rag.config import ConfigSection, ProjectConfig
from business_rag.drive_auth import DriveAuthError, load_credentials
from business_rag.drive_http import GoogleDriveTransport
from business_rag.drive_source import DriveError, DriveSource, ReadAccess
from business_rag.index_storage import PIPELINE_SYNC_REQUIRED, IndexStorage
from business_rag.ingestion import SourcePosition, _digest
from business_rag.model_runtime import ModelRuntime
from business_rag.storage import embedding_vectors, hybrid_search
from business_rag.sync_state import SyncError, SyncState, SyncStatus

_IDENTITY_FIELDS = ["project_id", "document_id", "section_id", "chunk_id"]
_DRIVE_ISSUE = "drive_verification_incomplete"


class SearchMode(StrEnum):
    DENSE = "dense"
    HYBRID = "hybrid"
    HYBRID_RERANK = "hybrid-rerank"


class SearchFilters(ConfigSection):
    module: str | None = Field(default=None, min_length=1)


class Freshness(ConfigSection):
    sync_status: SyncStatus | None
    last_checked_at: AwareDatetime | None
    last_success_at: AwareDatetime | None

    @classmethod
    def from_state(cls, state: SyncState):
        return cls(sync_status=state.status, last_checked_at=state.last_checked_at,
                   last_success_at=state.last_success_at)


class Evidence(ConfigSection):
    document_id: str
    chunk_id: UUID
    section_id: str
    rule_id: str | None
    module: str
    source_url: str
    version: str
    source_version: str | None
    locations: tuple[SourcePosition, ...] = Field(min_length=1)
    content: str = Field(repr=False, min_length=1)
    score: float | None = Field(default=None, allow_inf_nan=False)


@dataclass(frozen=True)
class RetrievalResult:
    status: str
    evidence: tuple[Evidence, ...] = ()
    freshness: Freshness | None = None
    issue: str | None = None


@dataclass(frozen=True)
class _Candidate:
    point_id: UUID
    document_id: str
    section_id: str


def _match(key: str, value: str | bool) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def _empty(key: str) -> models.IsEmptyCondition:
    return models.IsEmptyCondition(is_empty=models.PayloadField(key=key))


def _evidence_filter(project_id: str, **constraints: str) -> models.Filter:
    acl = models.Filter(should=[
        models.Filter(must=[_match("acl_known", False), _empty("acl")]),
        models.Filter(must=[_match("acl_known", True)], must_not=[_empty("acl")]),
    ])
    return models.Filter(
        must=[_match("project_id", project_id), acl, *(_match(key, value) for key, value in constraints.items())],
    )


def _verify_drive(config: ProjectConfig, ids: tuple[str, ...]) -> Mapping[str, ReadAccess]:
    deadline = monotonic() + config.timeout_seconds
    credentials = load_credentials(config, deadline=deadline)
    with GoogleDriveTransport(credentials, config.timeout_seconds, deadline=deadline) as transport:
        return DriveSource(config.source, transport).verify_read_access(ids)


class DocumentRetrieval:
    def __init__(
        self, store: IndexStorage, *,
        verify_access: Callable[[tuple[str, ...]], Mapping[str, ReadAccess]] | None = None,
        runtime: ModelRuntime | None = None,
        mode: SearchMode | None = None,
    ):
        self.store = store
        self.config = store.config
        self.verify_access = verify_access or self._verify_access
        self.runtime = runtime
        self.mode = mode if mode is not None else (
            SearchMode.HYBRID_RERANK if self.config.retrieval.rerank else SearchMode.HYBRID
        )

    def _verify_access(self, ids: tuple[str, ...]) -> Mapping[str, ReadAccess]:
        return _verify_drive(self.config, ids)

    def get_sync_status(self, project_id: str) -> Freshness:
        return Freshness.from_state(self.store.read_status(project_id))

    def search_business_rules(self, query: str, project_id: str, module: str | None = None) -> RetrievalResult:
        return self.search_documentation(query, project_id, {"module": module})

    def search_documentation(
        self, query: str, project_id: str, filters: Mapping[str, object] | None = None,
    ) -> RetrievalResult:
        freshness = None
        try:
            require_access(self.config, "read", project_id)
            query = _required_text(query)
            try:
                options = SearchFilters.model_validate({} if filters is None else filters)
                constraints = {"module": _required_text(options.module)} if options.module is not None else {}
            except ValidationError:
                raise SyncError("invalid_filters") from None
            query_filter = _evidence_filter(self.config.project_id, **constraints)
            with self.store.read_compatible() as (state, stale):
                freshness = Freshness.from_state(state)
                if len(stale) == len(state.documents):
                    return self._result([], freshness, False, bool(stale))
                if stale:
                    query_filter.must_not = [models.FieldCondition(
                        key="document_id", match=models.MatchAny(any=sorted(stale)),
                    )]
                candidates = self._search(query, query_filter)
                evidence, incomplete = self._read_authorized(state, candidates)
            if self.mode == SearchMode.HYBRID_RERANK:
                evidence = self._rerank(query, evidence)
            return self._result(evidence[:self.config.retrieval.final_top_k], freshness, incomplete, bool(stale))
        except SyncError as exc:
            return RetrievalResult(exc.code, freshness=freshness)

    def get_document_section(self, document_id: str, section_id: str) -> RetrievalResult:
        freshness = None
        try:
            require_access(self.config, "read", self.config.project_id)
            query_filter = _evidence_filter(
                self.config.project_id, document_id=_required_text(document_id), section_id=_required_text(section_id),
            )
            with self.store.read_compatible() as (state, stale):
                freshness = Freshness.from_state(state)
                if document_id.strip() in stale:
                    return self._result([], freshness, False, True)
                evidence, incomplete = self._read_authorized(state, self._section(query_filter))
                evidence.sort(key=lambda item: (
                    item.locations[0].location.block, item.locations[0].characters[0], item.chunk_id,
                ))
            return self._result(evidence, freshness, incomplete)
        except SyncError as exc:
            return RetrievalResult(exc.code, freshness=freshness)

    def _model(self) -> ModelRuntime:
        if self.runtime is None:
            self.runtime = ModelRuntime(self.config)
        return self.runtime

    def _search(self, query: str, query_filter: models.Filter) -> list[_Candidate]:
        try:
            result = self._model().embed(query)
        except Exception:
            raise SyncError("embedding_failed") from None
        try:
            batch = {key: [result[key]] for key in ("dense_vecs", "lexical_weights")}
        except (KeyError, TypeError):
            raise SyncError("embedding_invalid") from None
        vector, = embedding_vectors(batch, 1)
        try:
            if self.mode == SearchMode.DENSE:
                points = self.store.client.query_points(
                    self.store.collection, query=vector["dense"], using="dense", query_filter=query_filter,
                    limit=self.config.retrieval.dense_top_k, with_payload=_IDENTITY_FIELDS,
                ).points
            else:
                points = hybrid_search(
                    self.store.client, self.store.collection, vector["dense"], vector["sparse"],
                    self.config.retrieval, query_filter, with_payload=_IDENTITY_FIELDS,
                )
        except (ValueError, RuntimeError, OSError):
            raise SyncError("index_read_failed") from None
        return [self._candidate(point) for point in points]

    def _section(self, query_filter: models.Filter) -> list[_Candidate]:
        candidates = []
        offset = None
        while True:
            try:
                points, offset = self.store.client.scroll(
                    self.store.collection, scroll_filter=query_filter, offset=offset, limit=256,
                    with_vectors=False, with_payload=_IDENTITY_FIELDS,
                )
            except (ValueError, RuntimeError, OSError):
                raise SyncError("index_read_failed") from None
            candidates.extend(self._candidate(point) for point in points)
            if offset is None:
                return candidates

    def _candidate(self, point: models.Record | models.ScoredPoint) -> _Candidate:
        payload = point.payload or {}
        try:
            point_id = UUID(str(point.id))
            document_id, section_id = payload["document_id"], payload["section_id"]
            if (payload.get("project_id") != self.config.project_id or payload.get("chunk_id") != str(point_id)
                    or not isinstance(document_id, str) or not document_id
                    or not isinstance(section_id, str) or not section_id):
                raise ValueError
            return _Candidate(point_id, document_id, section_id)
        except (KeyError, ValueError):
            raise SyncError("index_points_invalid_restore_or_rebuild") from None

    def _read_authorized(self, state: SyncState, candidates: list[_Candidate]) -> tuple[list[Evidence], bool]:
        if not candidates:
            return [], False
        ids = tuple(dict.fromkeys(candidate.document_id for candidate in candidates))
        try:
            decisions = self.verify_access(ids)
        except (DriveAuthError, DriveError):
            return [], True
        allowed = [candidate for candidate in candidates if decisions.get(candidate.document_id) == "allowed"]
        incomplete = any(decisions.get(file_id) not in ("allowed", "denied", "outside") for file_id in ids)
        if not allowed:
            return [], incomplete
        try:
            records = self.store.client.retrieve(
                self.store.collection, ids=[str(candidate.point_id) for candidate in allowed], with_payload=True,
            )
        except (ValueError, RuntimeError, OSError):
            raise SyncError("index_read_failed") from None
        payloads = {UUID(str(record.id)): record for record in records}
        return [self._evidence(state, candidate, payloads.get(candidate.point_id)) for candidate in allowed], incomplete

    def _evidence(self, state: SyncState, candidate: _Candidate, record: models.Record | None) -> Evidence:
        if record is None or self._candidate(record) != candidate:
            raise SyncError("index_points_mismatch_restore_or_rebuild")
        payload = dict(record.payload)
        try:
            committed = state.documents[candidate.document_id].points[candidate.point_id]
            generation = payload.pop("generation")
            payload_hash = payload.pop("payload_hash")
            payload.pop("updated_at")
            if (generation != str(committed.generation) or payload["content_hash"] != committed.content_hash
                    or payload_hash != committed.payload_hash or _digest(payload) != payload_hash):
                raise ValueError
            return Evidence(
                document_id=candidate.document_id, chunk_id=candidate.point_id, section_id=candidate.section_id,
                rule_id=payload["rule_id"], module=payload["module"], version=payload["source_version"] or "unknown",
                source_version=payload["source_version"], locations=payload["locations"], content=payload["content"],
                source_url=payload["source_url"] or f"https://drive.google.com/open?id={quote(candidate.document_id, safe='')}",
            )
        except (KeyError, TypeError, ValueError):
            raise SyncError("index_points_invalid_restore_or_rebuild") from None

    def _rerank(self, query: str, evidence: list[Evidence]) -> list[Evidence]:
        ranked = []
        for item in evidence:
            try:
                score = float(self._model().rerank(query, item.content))
            except Exception:
                raise SyncError("rerank_failed") from None
            if not isfinite(score):
                raise SyncError("rerank_invalid")
            ranked.append(item.model_copy(update={"score": score}))
        ranked.sort(key=lambda item: item.score, reverse=True)
        return ranked

    @staticmethod
    def _result(
        evidence: list[Evidence], freshness: Freshness, incomplete: bool, stale: bool = False,
    ) -> RetrievalResult:
        status = "ok" if evidence else "insufficient_evidence"
        issue = PIPELINE_SYNC_REQUIRED if stale else None
        return RetrievalResult(status, tuple(evidence), freshness, _DRIVE_ISSUE if incomplete else issue)


def _required_text(value: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise SyncError("invalid_input")
    return value.strip()
