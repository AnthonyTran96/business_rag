"""Run a manual retrieval evaluation on an already synchronized index."""

import argparse
import json
from collections.abc import Callable, Mapping
from pathlib import Path
from time import perf_counter

from pydantic import ValidationError

from business_rag.access import require_access
from business_rag.config import ConfigError, ProjectConfig, load_config
from business_rag.drive_source import ReadAccess
from business_rag.index_storage import IndexStorage
from business_rag.ingestion import _digest
from business_rag.model_runtime import EMBEDDING_MODEL, RERANKER_MODEL, ModelRuntime
from business_rag.retrieval import DocumentRetrieval, SearchMode
from business_rag.storage import StorageError, open_storage
from business_rag.sync_state import SyncError, SyncState
from evaluation.dataset import Case, Dataset, Split, load_dataset
from evaluation.metrics import check_conditions, operational_error, score_ranking


def snapshot(state: SyncState) -> dict:
    documents = sorted(state.documents.items())
    return {
        "source": _digest({
            "folder_id": state.binding.folder_id,
            "documents": [(file_id, file.version, file.source_hash, file.metadata_hash) for file_id, file in documents],
        }),
        "index": _digest({
            "binding": state.binding.model_dump(mode="json"),
            "documents": [(file_id, file.pipeline, sorted(
                (str(key), value.payload_hash) for key, value in file.points.items()
            )) for file_id, file in documents],
        }),
        "pipeline": state.binding.pipeline,
    }


def _diagnosis(error: str | None, failures: tuple[str, ...], missed: tuple[int, ...]) -> str | None:
    if error:
        return "rerank" if error.startswith("rerank_") else "operational"
    if any(failure.startswith("forbidden_present:") for failure in failures):
        return "access"
    if missed or failures:
        return "undetermined"
    return None


def _missing_stage(retrieval: DocumentRetrieval, case: Case, missed: tuple[int, ...]) -> str:
    if case.level != "section":
        return "undetermined"
    for index in missed:
        ref = case.relevance[index]
        section = retrieval.get_document_section(ref.document_id, ref.evidence_id)
        if operational_error(section):
            continue
        matching = [item for item in section.evidence
                    if ref.source_version is None or item.source_version == ref.source_version]
        if matching and case.module and all(item.module != case.module for item in matching):
            return "filter"
    return "undetermined"


def run_project(
    config: ProjectConfig, dataset: Dataset, split: Split, mode: SearchMode, k: int, *,
    runtime: ModelRuntime | None = None,
    verify_access: Callable[[tuple[str, ...]], Mapping[str, ReadAccess]] | None = None,
    warmup: bool = False, first_only: bool = False,
) -> dict:
    cases = dataset.select(split)
    if first_only:
        cases = (cases[0],)
    if not 1 <= k <= config.retrieval.final_top_k:
        raise ValueError("K must be within final_top_k")
    require_access(config, "read", config.project_id)
    with open_storage(config.storage) as client:
        store = IndexStorage(config, client)
        with store.read_evidence() as state:
            if state.last_success_at is None:
                raise SyncError("evaluation_index_not_synced")
            before = snapshot(state)
            sync_status = state.status
        retrieval = DocumentRetrieval(store, runtime=runtime, verify_access=verify_access, mode=mode)
        results, timings = {}, []
        if warmup:
            first = next((case for case in cases if case.relevance), cases[0])
            result = retrieval.search_documentation(first.query, config.project_id, {"module": first.module})
            if operational_error(result):
                raise SyncError("evaluation_warmup_failed")
        for case in cases:
            start = perf_counter()
            results[case.id] = retrieval.search_documentation(case.query, config.project_id, {"module": case.module})
            timings.append(perf_counter() - start)
        ranking = score_ranking(cases, results, k)
        diagnostics = {}
        for case in cases:
            result = results[case.id]
            failures = check_conditions(case, result)
            missed = ranking.missed.get(case.id, ())
            stage = _diagnosis(operational_error(result), failures, missed)
            if stage == "undetermined" and missed and case.module and not first_only:
                stage = _missing_stage(retrieval, case, missed)
            diagnostics[case.id] = (failures, missed, stage)
        with store.read_evidence() as state:
            if before != snapshot(state):
                raise SyncError("evaluation_snapshot_changed")

    rows = []
    for case, elapsed in zip(cases, timings, strict=True):
        result = results[case.id]
        failures, missed, stage = diagnostics[case.id]
        rows.append({
            "id": case.id, "scenario": case.scenario, "status": result.status, "issue": result.issue,
            "elapsed_seconds": elapsed, "evidence_count": len(result.evidence),
            "metrics": ranking.by_case.get(case.id), "missed_relevance": missed,
            "conditions_passed": not failures if case.conditions else None, "condition_failures": failures,
            "diagnosis": stage,
        })
    return {
        "project_id": config.project_id,
        "dataset_version": dataset.version,
        "dataset_fingerprint": _digest(dataset.model_dump(mode="json")),
        "dataset_scenarios": sorted({case.scenario for case in dataset.cases}),
        "dataset_splits": sorted({case.split for case in dataset.cases}),
        "split": split,
        "snapshot": before,
        "sync_status": sync_status,
        "models": {
            "embedding": EMBEDDING_MODEL, "embedding_revision": config.models.embedding_revision,
            "reranker": RERANKER_MODEL, "reranker_revision": config.models.reranker_revision,
            "batch_size": config.models.batch_size, "device": config.models.device,
        },
        "retrieval": {"mode": mode.value, "k": k, **config.retrieval.model_dump(mode="json", exclude={"rerank"})},
        "metrics": ranking.average,
        "valid": not any(operational_error(result) for result in results.values()),
        "cases": rows,
    }


def write_report(path: Path, report: dict) -> None:
    report_text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        output.write(report_text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--dataset", required=True, type=Path)
    parser.add_argument("--split", required=True, choices=("tuning", "acceptance"))
    parser.add_argument("--mode", type=SearchMode, choices=list(SearchMode), default=SearchMode.HYBRID_RERANK)
    parser.add_argument("--k", required=True, type=int)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        dataset = load_dataset(args.dataset)
        report = run_project(config, dataset, args.split, args.mode, args.k)
        write_report(args.report, report)
    except SyncError as exc:
        parser.exit(2, f"{exc.code}\n")
    except StorageError:
        parser.exit(2, "evaluation_storage_unavailable\n")
    except (ConfigError, ValidationError, ValueError, OSError):
        parser.exit(2, "evaluation_input_or_output_invalid\n")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
