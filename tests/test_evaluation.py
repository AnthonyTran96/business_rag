import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from business_rag.index_storage import IndexStorage
from business_rag.ingestion import Ingestion, SourcePosition
from business_rag.normalization import Location
from business_rag.retrieval import Evidence, RetrievalResult, SearchMode
from business_rag.storage import StorageError, open_storage
from business_rag.sync_state import PendingOperation, SyncError
from evaluation.acceptance import AcceptanceCriteria, assess
from evaluation.benchmark import _latency, measure_sync, percentile95, scratch_config
from evaluation.dataset import Case, Dataset, Scenario, load_dataset
from evaluation.metrics import check_conditions, ranked_evidence, score_ranking
from evaluation.reference import RULES, reference_dataset, reference_source
from evaluation.runner import run_project, snapshot, write_report
from test_document_sync import config, h
from test_retrieval import FakeModel


EXAMPLE = Path(__file__).resolve().parents[1] / "evaluation" / "dataset.example.json"


def test_dataset_example_and_empty_split():
    dataset = load_dataset(EXAMPLE)
    assert dataset.select("tuning")[0].relevance[0].grade == 2
    assert dataset.select("acceptance")[0].conditions.required[0].source_version == "5"
    with pytest.raises(ValueError, match="no cases"):
        dataset.select("reference")


@pytest.mark.parametrize("failure", ["missing", "duplicate", "overlap", "two_splits", "invalid_grade"])
def test_invalid_dataset(failure):
    data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    first, second = data["cases"]
    if failure == "missing":
        del first["query"]
    elif failure == "duplicate":
        second["id"] = first["id"]
    elif failure == "overlap":
        second.update(query=first["query"].upper(), module=first["module"])
    elif failure == "two_splits":
        first["split"] = ["tuning", "acceptance"]
    else:
        first["relevance"][0]["grade"] = 0
    with pytest.raises(ValidationError):
        Dataset.model_validate(data)


def evidence(document_id, section_id="section-1", version="5"):
    return Evidence(document_id=document_id, section_id=section_id, rule_id="R-1",
                    chunk_id=uuid4(), module="example", source_version=version,
                    version=version, source_url="https://example.test", content="dummy",
                    locations=(SourcePosition(Location(1), (0, 5)),))


def test_unique_ranking_by_document_and_level():
    first = evidence("a")
    duplicate = evidence("a")
    second = evidence("b")
    third = evidence("a", section_id="section-2")
    assert ranked_evidence([first, duplicate, second, third], "section") == (first, second, third)
    assert ranked_evidence([first, duplicate, second, third], "rule") == (first, second)


def test_rank_metrics_missing_revision_and_empty_cases():
    case = Case(id="graded", query="case", split="reference", scenario="revision", level="section",
                relevance=[{"document_id": "a", "evidence_id": "section-1", "grade": 2, "source_version": "5"},
                           {"document_id": "b", "evidence_id": "section-1", "grade": 1}])
    empty = case.model_copy(update={"id": "empty"})
    complete = case.model_copy(update={"id": "complete"})
    condition = load_dataset(EXAMPLE).select("acceptance")[0]
    results = {"graded": RetrievalResult("ok", (evidence("a", version="4"), evidence("b"))),
               "empty": RetrievalResult("insufficient_evidence"),
               "complete": RetrievalResult("ok", (evidence("a"), evidence("b")))}
    scores = score_ranking([case, empty, complete, condition], results, 2)
    assert scores.by_case["graded"] == pytest.approx({
        "recall@2": 0.5, "hit_rate@2": 1.0, "mrr@2": 0.5, "ndcg@2": (1 / 1.5849625) / (2 + 1 / 1.5849625),
    })
    assert scores.by_case["complete"] == dict.fromkeys(scores.average, 1.0)
    assert scores.by_case["empty"] == dict.fromkeys(scores.average, 0.0)
    assert scores.average["recall@2"] == 0.5
    assert scores.missed == {"graded": (0,), "empty": (0, 1), "complete": ()}


def test_conditions_check_required_revision_and_forbidden_evidence():
    case = load_dataset(EXAMPLE).select("acceptance")[0]
    assert check_conditions(case, RetrievalResult("ok", (evidence("example-guide"),))) == ()
    assert check_conditions(case, RetrievalResult("ok", (evidence("example-guide", version="4"),))) == (
        "required_missing:0",
    )
    forbidden = Case(id="acl", query="?", split="reference", scenario="access", level="rule",
                     conditions={"forbidden": [{"document_id": "blocked", "evidence_id": "R-1"}]})
    assert check_conditions(forbidden, RetrievalResult("ok", (evidence("blocked"),))) == ("forbidden_present:0",)


def test_conditions_distinguish_empty_and_incomplete_verification():
    case = Case(id="missing", query="?", split="reference", scenario="missing_evidence", level="section",
                conditions={"status": "insufficient_evidence"})
    assert check_conditions(case, RetrievalResult("insufficient_evidence")) == ()
    for result in (RetrievalResult("insufficient_evidence", issue="drive_verification_incomplete"),
                   RetrievalResult("ok", (evidence("a"),), issue="drive_verification_incomplete"),
                   RetrievalResult("rerank_failed")):
        assert "operational_error" in check_conditions(case, result)


def test_project_report_is_read_only_and_contains_no_source_data(h, tmp_path):
    h.drive.put("a", "fixture-private-text", can_download=True)
    h.drive.put("blocked-document-id", "fixture-denied-text", can_download=True)
    with h.service() as (sync, store):
        assert sync.sync().status == "updated"
        original = snapshot(store.state.load())
        assert sync.sync().status == "up_to_date"
        assert original == snapshot(store.state.load())
    state_bytes = h.config.storage.sync_state_path.read_bytes()
    reads = list(h.drive.reads)
    h.drive.files["blocked-document-id"] = replace(h.drive.files["blocked-document-id"], can_download=False)
    dataset = Dataset(version="v", cases=[
        Case(id="case", query="fixture-private-query", split="tuning", level="section", scenario="access",
             relevance=[{"document_id": "a", "evidence_id": "section-1", "grade": 1}],
             conditions={"forbidden": [{"document_id": "blocked-document-id", "evidence_id": "section-1"}]}),
    ])
    report = run_project(h.config, dataset, "tuning", SearchMode.HYBRID_RERANK, 1,
                         runtime=FakeModel(), verify_access=sync.source.verify_read_access)
    assert report["snapshot"] == original and report["metrics"]["recall@1"] == 1
    assert report["cases"][0]["conditions_passed"]
    path = tmp_path / "report.json"
    write_report(path, report)
    content = path.read_text(encoding="utf-8")
    assert all(value not in content for value in ("fixture-private", "fixture-denied", "blocked-document-id",
                                                   str(h.config.source.credentials_path)))
    assert h.config.storage.sync_state_path.read_bytes() == state_bytes
    assert h.drive.reads == reads
    filtered_case = dataset.cases[0].model_copy(update={"module": "other"})
    filtered = run_project(h.config, Dataset(version="v", cases=(filtered_case,)), "tuning", SearchMode.DENSE, 1,
                           runtime=FakeModel(), verify_access=sync.source.verify_read_access)
    assert filtered["cases"][0]["diagnosis"] == "filter"
    h.drive.files["blocked-document-id"] = replace(h.drive.files["blocked-document-id"], can_download=True)
    h.drive.put("a", "updated", version="2", can_download=True)
    with h.service() as (sync, store):
        assert sync.sync().status == "updated"
        assert snapshot(store.state.load()) != original


def test_project_rejects_invalid_index_and_closes_after_error(h):
    dataset = load_dataset(EXAMPLE)
    with h.service() as (sync, store):
        h.drive.put("a", "body", can_download=True)
        assert sync.sync().status == "updated"
        state = store.state.load()
        with pytest.raises(StorageError):
            run_project(h.config, dataset, "tuning", SearchMode.DENSE, 1)
        pending = PendingOperation(change="removed", previous=state.documents["a"], target=None, observed={})
        store.state.save(state.model_copy(update={"pending_operations": {"a": pending}}))
    with pytest.raises(SyncError, match="recovery_required"):
        run_project(h.config, dataset, "tuning", SearchMode.DENSE, 1)
    with h.service() as (_, store):
        store.state.save(state)
    incompatible = h.config.model_copy(update={"project_id": "unrelated"})
    with pytest.raises(SyncError, match="binding_changed"):
        run_project(incompatible, dataset, "tuning", SearchMode.DENSE, 1)
    with open_storage(h.config.storage):
        pass
    with pytest.raises(ValueError, match="final_top_k"):
        run_project(h.config, dataset, "tuning", SearchMode.DENSE, 99)


def test_reference_parsing_sync_and_current_permissions(h, tmp_path):
    config = scratch_config(h.config, tmp_path / "reference", reference=True)
    with pytest.raises(ValueError, match="separate"):
        scratch_config(h.config, h.config.storage.qdrant_path, reference=True)
    source = reference_source(config)
    scan = source.scan()
    parsed = Ingestion(config, count_tokens=lambda text: len(text.split()))
    for key, (_, text, _) in RULES.items():
        document = parsed.prepare(source.download(key, scan))
        assert any(chunk.section_id == "section-1" and text in chunk.text for chunk in document.chunks)
    sync = measure_sync(config, reference=True, runtime=SimpleNamespace(embed_batch=h.embed), ingestion=parsed)
    assert sync["no_op"] and sync["runs"]["initial"]["added"] == len(RULES)
    assert sync["runs"]["repeat"]["embedded_chunks"] == 0
    verifier = reference_source(config, denied=True).verify_read_access
    for mode in SearchMode:
        report = run_project(config, reference_dataset(), "reference", mode, 3,
                             runtime=FakeModel(), verify_access=verifier)
        access = next(case for case in report["cases"] if case["scenario"] == "access")
        assert access["conditions_passed"] and access["evidence_count"] == 3
        assert report["snapshot"]["source"] == sync["source_fingerprint"]


def test_percentile_and_failed_samples():
    assert percentile95([]) is None
    assert percentile95(list(range(1, 21))) == 19
    assert _latency([])["samples"] == 0
    runs = [{"process_peak_mib": 123, "report": {"cases": [
        {"elapsed_seconds": 10, "status": "ok", "issue": "drive_verification_incomplete"},
        {"elapsed_seconds": 1, "status": "ok", "issue": None},
    ]}}]
    assert _latency(runs) == {"samples": 1, "failed": 1, "p95_seconds": 1, "process_peak_mib": 123}


def test_acceptance_requires_approval_thresholds_and_checks():
    from typing import get_args

    data = {"dataset_fingerprint": "approved", "reviewer": "fixture reviewer", "approval_reference": "approval",
            "minimum_metrics": {"recall@3": 0.8, "mrr@3": 0.8}, "max_warm_p95_seconds": 4,
            "max_initial_sync_seconds": 10, "max_no_op_sync_seconds": 2}
    report = {"results": {"dense": {
        "warm": {"failed": 0, "p95_seconds": 3}, "cold": {"failed": 0},
        "report": {"split": "acceptance", "dataset_fingerprint": "approved", "valid": True,
                   "dataset_scenarios": get_args(Scenario),
                   "dataset_splits": ["acceptance", "tuning"],
                   "metrics": {"recall@3": 1, "mrr@3": 1}, "cases": [], "snapshot": {"source": "source"}},
    }}}
    sync = {"source_fingerprint": "source", "no_op": True,
            "runs": {"initial": {"elapsed_seconds": 9}, "repeat": {"elapsed_seconds": 1}}}
    assert assess(report, None, sync)["status"] == "pending"
    pending = assess(report, AcceptanceCriteria.model_validate(data), sync)
    assert pending["missing"] == ["permissions", "idempotency", "recovery", "coding"]
    verified = {name: {"passed": True, "reference": "test report"}
                for name in ("permissions", "idempotency", "recovery", "coding")}
    criteria = AcceptanceCriteria.model_validate({**data, **verified})
    assert assess(report, criteria, sync)["status"] == "passed"
    assert assess(report, criteria, {**sync, "source_fingerprint": "different"})["status"] == "pending"
    assert assess(report, criteria, {**sync, "no_op": False})["failed"] == ["sync_no_op"]
