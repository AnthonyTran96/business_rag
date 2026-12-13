from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from threading import Event, Thread
from uuid import uuid4

import pytest
from qdrant_client import models

from business_rag import index_storage
from business_rag.config import load_config
from business_rag.document_sync import DocumentSync
from business_rag.drive_source import FOLDER, DriveError, DriveFile, DriveSource
from business_rag.index_storage import BINDING_KEY, IndexStorage, binding_for, initialize_index
from business_rag.ingestion import Ingestion
from business_rag.normalization import Block, Location, NormalizationError
from business_rag.storage import DENSE_SIZE, initialize_storage, open_storage
from business_rag.sync_state import JsonSyncStateRepository, SyncError

WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF = "application/pdf"


class StopProcess(BaseException):
    pass


class FixtureDrive:
    def __init__(self, source):
        self.root = source.folder_id
        self.files = {
            self.root: DriveFile(self.root, "Root", FOLDER, trashed=False),
            "branch": DriveFile("branch", "ISD", FOLDER, parents=(self.root,), trashed=False),
            "other": DriveFile("other", "Other Drive", FOLDER, drive_id="other", trashed=False),
        }
        self.content = {}
        self.reads = []
        self.scan_error = None
        self.missing_code = "not_found"
        self.removals = {}

    def put(self, file_id, text, *, version="1", mime=WORD, **kwargs):
        self.files[file_id] = DriveFile(
            file_id, kwargs.pop("name", file_id), mime, parents=("branch",),
            version=version, url=f"https://example.test/{file_id}", trashed=kwargs.pop("trashed", False), **kwargs,
        )
        self.content[file_id] = text.encode()

    def get(self, file_id, *, shared):
        if file_id == self.root and self.scan_error == "root":
            raise DriveError("permission_denied")
        try:
            return self.files[file_id]
        except KeyError:
            raise DriveError(self.missing_code) from None

    def list_page(self, parent, token, drive_id):
        if token is not None:
            raise DriveError("network_error")
        entries = [{"id": f.id, "name": f.name, "mimeType": f.mime_type, "parents": f.parents,
                    "version": f.version, "webViewLink": f.url, "trashed": f.trashed,
                    "permissions": [{"id": p[0], "type": p[1], "role": p[2]} for p in f.permissions]
                    if f.permissions is not None else None,
                    "capabilities": {"canDownload": f.can_download}}
                   for f in self.files.values() if f.parents == (parent,) and not f.trashed]
        response = {"files": entries}
        if parent == "branch" and self.scan_error == "page":
            response["nextPageToken"] = "next"
        return response

    def media(self, file_id, **kwargs):
        self.reads.append(file_id)
        return self.content[file_id]


class Source(DriveSource):
    def classify_missing(self, file_id, result):
        if result.complete and file_id in self.transport.removals:
            return self.transport.removals[file_id]
        return super().classify_missing(file_id, result)


class Harness:
    def __init__(self, config, monkeypatch):
        self.config = config
        self.drive = FixtureDrive(config.source)
        self.batches = []
        self.prepared = []
        self.now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        self.monkeypatch = monkeypatch
        initialize_index(config)

    def time(self):
        self.now += timedelta(seconds=1)
        return self.now

    def embed(self, texts):
        self.batches.append(texts)
        return {"dense_vecs": [[1.0] + [0.0] * (DENSE_SIZE - 1) for _ in texts],
                "lexical_weights": [{"42": 0.5} for _ in texts]}

    def normalize(self, document):
        self.prepared.append(document.source.id)
        if document.content == b"broken":
            raise NormalizationError("parse_failed")
        for position, line in enumerate(document.content.decode().splitlines(), 1):
            extra = {}
            if document.extension == ".pdf":
                extra = {"pages": (position,)}
            if document.extension == ".xlsx":
                extra = {"sheet": "Rules", "cells": f"A{position}:B{position}"}
            yield Block(line, Location(position, **extra), ("Rules",), f"section-{position}")

    @contextmanager
    def service(self, config=None):
        config = config or self.config
        ingestion = Ingestion(config, count_tokens=lambda text: len(text.split()))
        self.monkeypatch.setattr(ingestion.normalizer, "normalize", lambda doc: tuple(self.normalize(doc)))
        if config.source == self.config.source:
            self.monkeypatch.setattr(ingestion, "_pdf_models", lambda: [("fixture", "revision")])
        with open_storage(config.storage) as client:
            store = IndexStorage(config, client, fingerprint=ingestion.pipeline_fingerprint)
            sync = DocumentSync(store, Source(config.source, self.drive), ingestion, self.embed, clock=self.time)
            yield sync, store


@pytest.fixture
def config(config_path):
    config = load_config(config_path)
    return config.model_copy(update={
        "models": config.models.model_copy(update={"batch_size": 1}),
        "timeout_seconds": 0.05,
    })


@pytest.fixture
def h(config, monkeypatch):
    return Harness(config, monkeypatch)


def test_manifest_atomic_and_locked(h, monkeypatch):
    repository = JsonSyncStateRepository(h.config.storage.sync_state_path, 0)
    with repository.lock():
        state = repository.load()
        assert state
        with pytest.raises(SyncError, match="in_progress"):
            with repository.lock():
                pytest.fail("Reentrant lock entered")
    with monkeypatch.context() as patch:
        def fail_replace(*args):
            raise OSError("interrupted")
        patch.setattr("business_rag.sync_state.os.replace", fail_replace)
        with pytest.raises(SyncError, match="state_write_failed"):
            repository.save(state.model_copy(update={"status": "failed"}))
    assert repository.load() == state
    for invalid in (b"{", b'{"binding": {}}'):
        repository.path.write_bytes(invalid)
        with pytest.raises(SyncError, match="manifest_invalid"):
            repository.load()


@pytest.mark.parametrize("phase", ["before_binding", "after_binding"])
def test_initialize_resumes_empty_legacy_collection(config, monkeypatch, phase):
    initialize_storage(config.storage)
    with monkeypatch.context() as patch:
        if phase == "before_binding":
            patch.setattr("qdrant_client.QdrantClient.update_collection", lambda *a, **kw: False)
            error = SyncError
        else:
            save = JsonSyncStateRepository.save

            def stop(repository, state):
                if not state.initializing:
                    raise StopProcess
                save(repository, state)

            patch.setattr(JsonSyncStateRepository, "save", stop)
            error = StopProcess
        with pytest.raises(error):
            initialize_index(config)
    repository = JsonSyncStateRepository(config.storage.sync_state_path, 0)
    starting = repository.load()
    assert starting.initializing
    initialize_index(config)
    initialize_index(config)
    assert not repository.load().initializing
    assert repository.load().binding == starting.binding


@pytest.mark.parametrize("problem", ["missing_manifest", "reset_collection", "wrong_binding", "lost_storage"])
def test_bound_pair_is_not_implicitly_recreated(h, problem):
    config = h.config
    if problem == "missing_manifest":
        config.storage.sync_state_path.unlink()
    elif problem == "lost_storage":
        config.storage.qdrant_path.rename(config.storage.qdrant_path.with_name("old"))
    else:
        with open_storage(config.storage) as client:
            if problem == "reset_collection":
                client.delete_collection(config.storage.collection)
            else:
                client.update_collection(config.storage.collection, metadata={
                    BINDING_KEY: {"index_id": str(uuid4())},
                })
    with pytest.raises(SyncError, match="restore_or_rebuild"):
        initialize_index(config)


def test_nonempty_unbound_collection_cannot_be_enrolled(config):
    initialize_storage(config.storage)
    with open_storage(config.storage) as client:
        client.upsert(config.storage.collection, [
            models.PointStruct(id=1, vector={"dense": [1.0] * DENSE_SIZE}),
        ], wait=True)
    with pytest.raises(SyncError, match="not_empty"):
        initialize_index(config)
    assert not config.storage.sync_state_path.exists()


def test_branch_scoped_store_requires_rebuild(config, monkeypatch):
    digest = index_storage._digest

    def legacy_digest(fields):
        return digest({key: value for key, value in fields.items() if key != "drive_scope"} | {
            "branches": ["ISD"],
        })

    with monkeypatch.context() as patch:
        patch.setattr(index_storage, "_digest", legacy_digest)
        initialize_index(config)
    manifest = config.storage.sync_state_path.read_bytes()

    with pytest.raises(SyncError, match="binding_changed_restore_or_rebuild"):
        initialize_index(config)
    assert config.storage.sync_state_path.read_bytes() == manifest


def test_pipeline_binding_separates_runtime_and_content(h):
    config = h.config
    index_id = uuid4()
    binding = binding_for(config, index_id)
    changed_runtime = config.model_copy(update={
        "timeout_seconds": 1.0,
        "models": config.models.model_copy(update={"batch_size": 10, "reranker_revision": "1" * 40}),
        "normalization": config.normalization.model_copy(update={
            "pdf": config.normalization.pdf.model_copy(update={"artifacts_path": config.storage.qdrant_path}),
        }),
    })
    assert binding_for(changed_runtime, index_id) == binding
    for changed in (
        config.model_copy(update={"source": config.source.model_copy(update={"folder_id": "another"})}),
        config.model_copy(update={"models": config.models.model_copy(update={"embedding_revision": "1" * 40})}),
        config.model_copy(update={"normalization": config.normalization.model_copy(update={"exclude_sheets": ("old",)})}),
    ):
        with h.service(changed) as (service, _):
            assert service.sync().issues[0].code == "binding_changed_restore_or_rebuild"


def test_initial_sync_noop_and_saved_locations(h, monkeypatch):
    h.drive.put("w", "Quy tắc", mime=WORD)
    h.drive.put("x", "Bảng", mime=EXCEL)
    h.drive.put("p", "Trang", mime=PDF)
    with h.service() as (service, store):
        report = service.sync()
        assert (report.status, report.added, report.embedded_chunks) == ("updated", 3, 3)
        assert len(h.batches) == 3
    with h.service() as (service, store):
        monkeypatch.setattr(store, "apply", lambda *args: pytest.fail("No-op wrote point"))
        assert service.sync().embedded_chunks == 0
        assert h.prepared == ["p", "w", "x"] and h.drive.reads == h.prepared
        with store.read_evidence() as state:
            assert state.status == "up_to_date" and state.last_success_at > report.last_success_at
            assert state.last_checked_at > report.last_checked_at
            records = {point.payload["document_id"]: point for point in store.client.scroll(
                store.collection, with_vectors=True, limit=10,
            )[0]}
        assert records["w"].payload["locations"][0]["location"]["block"] == 1
        assert records["x"].payload["locations"][0]["location"]["cells"] == "A1:B1"
        assert records["p"].payload["pages"] == [1]
        assert records["p"].payload["status"] == "unknown" and not records["p"].payload["active"]
        assert set(records["p"].vector) == {"dense", "sparse"}


def test_metadata_only_and_shortened_file(h):
    h.drive.put("a", "alpha\nbeta")
    h.drive.put("b", "keep me")
    with h.service() as (service, store):
        assert service.sync().embedded_chunks == 3
        initial = store.inventory()
        point_id = next(iter(initial["a"]))
        before = store.client.retrieve(store.collection, [str(point_id)], with_vectors=True)[0].vector
        h.drive.put("a", "alpha\nbeta", name="New name", permissions=(("id", "user", "reader"),))
        report = service.sync()
        assert (report.metadata_updated, report.embedded_chunks) == (1, 0)
        assert store.client.retrieve(store.collection, [str(point_id)], with_vectors=True)[0].vector == before
        assert set(store.inventory()["a"]) == set(initial["a"])
        assert store.inventory()["b"] == initial["b"]
        h.drive.put("a", "gamma", version="2")
        report = service.sync()
        assert (report.updated, report.embedded_chunks) == (1, 1)
        assert len(store.inventory()["a"]) == 1 and store.inventory()["b"] == initial["b"]
        assert service.sync().status == "up_to_date"


@pytest.mark.parametrize("problem", ["moved", "trashed", "deleted", "access_revoked", "403", "404", "page", "root"])
def test_removal_requires_confirmed_evidence(h, problem):
    h.drive.put("a", "alpha")
    with h.service() as (service, store):
        initial = service.sync()
        if problem == "moved":
            h.drive.files["a"] = replace(h.drive.files["a"], parents=("other",))
        elif problem == "trashed":
            h.drive.files["a"] = replace(h.drive.files["a"], trashed=True)
        else:
            del h.drive.files["a"]
            h.drive.missing_code = "permission_denied" if problem == "403" else "not_found"
            if problem in ("deleted", "access_revoked"):
                h.drive.removals["a"] = problem
            if problem in ("page", "root"):
                h.drive.scan_error = problem
        report = service.sync()
        if problem in ("moved", "trashed", "deleted", "access_revoked"):
            assert (report.status, report.removed) == ("updated", 1)
            assert not store.inventory()
        else:
            assert (report.status, report.removed) == ("failed", 0)
            assert report.last_checked_at > initial.last_checked_at
            assert report.last_success_at == initial.last_success_at
            with store.read_evidence() as state:
                assert store.inventory()["a"] and state.status == "failed"


def test_partial_failure_and_concurrent_read_write(h, monkeypatch, caplog):
    h.drive.put("a", "alpha")
    h.drive.put("b", "broken")
    entered, release = Event(), Event()
    results = []
    with h.service() as (service, store):
        scan = service.source.scan

        def pause():
            entered.set()
            assert release.wait(3)
            return scan()

        monkeypatch.setattr(service.source, "scan", pause)
        worker = Thread(target=lambda: results.append(service.sync()))
        worker.start()
        try:
            assert entered.wait(3)
            assert service.sync().status == "in_progress"
            with pytest.raises(SyncError, match="in_progress"):
                with store.read_evidence():
                    pytest.fail("Concurrent evidence read")
        finally:
            release.set()
            worker.join(3)
        report = results[0]
        assert (report.status, report.added, report.last_success_at) == ("partial_failure", 1, None)
        assert [(issue.file_id, issue.code) for issue in report.issues] == [("b", "parse_failed")]
        assert "broken" not in repr(report) and "broken" not in caplog.text
        h.drive.put("b", "fixed", version="2")
        retry = service.sync()
        assert retry.status == "updated" and retry.last_success_at > report.last_checked_at


@pytest.mark.parametrize("fault", ["count", "size", "nan", "sparse"])
def test_invalid_embedding_does_not_mutate_index(h, fault):
    h.drive.put("a", "alpha")
    with h.service() as (service, store):
        def malformed(texts):
            value = h.embed(texts)
            if fault == "count":
                value["dense_vecs"] = []
            elif fault == "size":
                value["dense_vecs"][0].pop()
            elif fault == "nan":
                value["dense_vecs"][0][0] = float("nan")
            else:
                value["lexical_weights"][0]["-1"] = 1
            return value

        service.embed_batch = malformed
        assert service.sync().issues[0].code == "embedding_invalid"
        assert not store.inventory()
        assert not store.read_status().pending_operations


@pytest.mark.parametrize("phase", ["before", "mixed", "after"])
def test_restart_recovers_using_generation_even_when_ids_stay_fixed(h, monkeypatch, phase):
    h.drive.put("a", "alpha\nbeta")
    with h.service() as (service, store):
        assert service.sync().added == 1
        old = store.inventory()["a"]
        h.drive.put("a", "gamma\nzeta", version="2")
        current_apply = store.apply

        def interrupt(observed, payloads, vectors):
            if phase == "mixed":
                selected = next(iter(payloads))
                current_apply({selected: observed[selected]}, {selected: payloads[selected]},
                              {selected: vectors[selected]})
            elif phase == "after":
                current_apply(observed, payloads, vectors)
            raise StopProcess

        monkeypatch.setattr(store, "apply", interrupt)
        with pytest.raises(StopProcess):
            service.sync()
    with h.service() as (service, store):
        saved = store.read_status()
        assert saved.pending_operations["a"].previous.points == old
        with pytest.raises(SyncError, match="recovery_required"):
            with store.read_evidence():
                pytest.fail("Unrecovered evidence became available")
        recovered = service.sync()
        assert recovered.status == "updated"
        assert recovered.embedded_chunks == (0 if phase == "after" else 2)
        assert set(store.inventory()["a"]) == old.keys()
        assert all(value.generation != old[key].generation for key, value in store.inventory()["a"].items())
        with store.read_evidence() as state:
            assert not state.pending_operations and state.documents["a"].version == "2"
        assert service.sync().status == "up_to_date"


def test_two_interruptions_then_unavailable_and_new_revision(h, monkeypatch):
    h.drive.put("a", "alpha\nbeta")
    with h.service() as (service, _):
        assert service.sync().status == "updated"

    def interrupt_rewrite(text, version):
        h.drive.put("a", text, version=version)
        with h.service() as (service, store):
            apply = store.apply

            def interrupt(observed, payloads, vectors):
                selected = next(iter(payloads))
                apply({selected: observed[selected]}, {selected: payloads[selected]},
                      {selected: vectors[selected]})
                raise StopProcess

            monkeypatch.setattr(store, "apply", interrupt)
            with pytest.raises(StopProcess):
                service.sync()

    interrupt_rewrite("gamma\nzeta", "2")
    interrupt_rewrite("theta\niota", "3")
    h.drive.scan_error = "root"
    with h.service() as (service, store):
        report = service.sync()
        assert report.status == "failed" and store.read_status().pending_operations
    h.drive.scan_error = None
    h.drive.put("a", "kappa\nomeg", version="4")
    with h.service() as (service, store):
        assert service.sync().status == "updated"
        assert store.read_status().documents["a"].version == "4"


def test_pending_mixed_recovery_handles_confirmed_removal(h, monkeypatch):
    h.drive.put("a", "alpha\nbeta")
    with h.service() as (service, store):
        assert service.sync().status == "updated"
        h.drive.put("a", "gamma\nzeta", version="2")
        apply = store.apply

        def interrupt(observed, payloads, vectors):
            selected = next(iter(payloads))
            apply({selected: observed[selected]}, {selected: payloads[selected]},
                  {selected: vectors[selected]})
            raise StopProcess

        monkeypatch.setattr(store, "apply", interrupt)
        with pytest.raises(StopProcess):
            service.sync()
    h.drive.files["a"] = replace(h.drive.files["a"], trashed=True)
    with h.service() as (service, store):
        report = service.sync()
        assert (report.status, report.removed, report.embedded_chunks) == ("updated", 1, 0)
        with store.read_evidence() as state:
            assert not state.pending_operations and not state.documents
            assert not store.inventory()


def test_recovery_refuses_unexpected_point_generation(h, monkeypatch):
    h.drive.put("a", "alpha")
    with h.service() as (service, store):
        assert service.sync().status == "updated"
        h.drive.put("a", "gamma", version="2")

        def interrupt(*args):
            raise StopProcess

        monkeypatch.setattr(store, "apply", interrupt)
        with pytest.raises(StopProcess):
            service.sync()
        record = store.client.scroll(store.collection)[0][0]
        store.client.set_payload(
            store.collection, {"generation": str(uuid4())}, [record.id], wait=True,
        )
    with h.service() as (service, store):
        assert service.sync().issues[0].code == "recovery_points_unexpected_restore_or_rebuild"
        assert store.read_status().pending_operations
        with pytest.raises(SyncError, match="recovery_required"):
            with store.read_evidence():
                pytest.fail("Unexpected pending generation became readable")


def test_word_update_refreshes_only_doc_and_reuses_points(h, monkeypatch):
    monkeypatch.setattr("business_rag.word_conversion.word_version", lambda: "old")
    h.drive.put("a", "alpha", mime="application/msword")
    h.drive.put("b", "beta")
    with h.service() as (service, store):
        assert service.sync().status == "updated"
        initial = store.inventory()
        h.drive.reads.clear()
        h.prepared.clear()
        monkeypatch.setattr("business_rag.word_conversion.word_version", lambda: "new")
        monkeypatch.setattr(store, "apply", lambda *args: pytest.fail("unnecessary point write"))
        with pytest.raises(SyncError, match="document_pipeline_sync_required"):
            with store.read_evidence():
                pytest.fail("Incompatible pipeline exposed evidence")
        result = service.sync()
        assert result.status == "updated" and result.metadata_updated == 1
        assert result.embedded_chunks == 0 and store.inventory() == initial
        with store.read_evidence() as state:
            assert state.documents["a"].pipeline == service.ingestion.pipeline_fingerprint(".doc")
        assert service.sync().status == "up_to_date"
        assert h.drive.reads == h.prepared == ["a"]


def test_changed_format_pipeline_partial_failure_and_retry(h, monkeypatch):
    h.drive.put("a", "alpha", mime=PDF)
    h.drive.put("b", "beta", mime=PDF)
    h.drive.put("c", "gamma")
    with h.service() as (service, store):
        first = service.sync()
        initial = store.read_status()
        monkeypatch.setattr(service.ingestion, "_pdf_models", lambda: [("fixture", "new")])
        normalize = service.ingestion.normalizer.normalize

        def changed(document):
            if document.source.id == "b":
                raise NormalizationError("parse_failed")
            return normalize(replace(document, content=b"new output"))

        monkeypatch.setattr(service.ingestion.normalizer, "normalize", changed)
        result = service.sync()
        assert result.status == "partial_failure" and result.last_success_at == first.last_success_at
        assert result.updated == result.embedded_chunks == 1
        assert [(issue.file_id, issue.code) for issue in result.issues] == [("b", "parse_failed")]
        current = store.read_status()
        assert current.documents["a"].points != initial.documents["a"].points
        for key in ("b", "c"):
            assert current.documents[key] == initial.documents[key]
        monkeypatch.setattr(service.ingestion.normalizer, "normalize", normalize)
        h.drive.reads.clear()
        assert service.sync().metadata_updated == 1
        assert service.sync().status == "up_to_date"
        assert h.drive.reads == ["b"]


def test_pending_recovered_before_new_pipeline(h, monkeypatch):
    h.drive.put("a", "first", mime=PDF)
    with h.service() as (service, store):
        assert service.sync().status == "updated"
        h.drive.put("a", "second", mime=PDF, version="2")
        def interrupt(*args):
            raise StopProcess

        with monkeypatch.context() as patch:
            patch.setattr(service, "_commit", interrupt)
            with pytest.raises(StopProcess):
                service.sync()
        assert store.read_status().pending_operations
        monkeypatch.setattr(service.ingestion, "_pdf_models", lambda: [("fixture", "new")])
        result = service.sync()
        assert result.status == "updated" and result.embedded_chunks == 0
        with store.read_evidence() as state:
            assert not state.pending_operations
            assert state.documents["a"].pipeline == service.ingestion.pipeline_fingerprint(".pdf")


def test_interrupted_metadata_update_keeps_vectors_on_retry(h, monkeypatch):
    h.drive.put("a", "alpha\nbeta")
    with h.service() as (service, store):
        assert service.sync().embedded_chunks == 2
        h.drive.put("a", "alpha\nbeta", name="Renamed")
        apply = store.apply

        def interrupt(observed, payloads, vectors):
            assert vectors is None
            point_id = next(iter(payloads))
            apply({point_id: observed[point_id]}, {point_id: payloads[point_id]}, None)
            raise StopProcess

        monkeypatch.setattr(store, "apply", interrupt)
        with pytest.raises(StopProcess):
            service.sync()
    with h.service() as (service, store):
        report = service.sync()
        assert (report.status, report.metadata_updated, report.embedded_chunks) == ("updated", 1, 0)
        with store.read_evidence():
            records = store.client.scroll(store.collection)[0]
            assert {point.payload["source_name"] for point in records} == {"Renamed"}


@pytest.mark.parametrize("damage", ["missing", "extra", "scope", "generation"])
def test_inventory_damage_blocks_sync_and_evidence(h, damage):
    h.drive.put("a", "alpha")
    with h.service() as (service, store):
        assert service.sync().status == "updated"
        record = store.client.scroll(store.collection, with_vectors=True)[0][0]
        if damage == "missing":
            store.client.delete(store.collection, points_selector=[record.id], wait=True)
        else:
            payload = record.payload
            point_id = record.id
            if damage == "extra":
                point_id = str(uuid4())
                payload = payload | {"chunk_id": point_id}
            if damage == "scope":
                payload = payload | {"project_id": "other"}
            if damage == "generation":
                payload = payload | {"generation": str(uuid4())}
            store.client.upsert(store.collection, [
                models.PointStruct(id=point_id, vector=record.vector, payload=payload),
            ], wait=True)
        assert service.sync().status == "failed"
        with pytest.raises(SyncError, match="restore_or_rebuild"):
            with store.read_evidence():
                pytest.fail("Damaged index became readable")
