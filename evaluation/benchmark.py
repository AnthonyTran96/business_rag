"""Measure retrieval and synchronization in separate Windows processes."""

import argparse
import json
import os
import platform
import subprocess
import sys
from dataclasses import asdict
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import psutil

from business_rag.access import require_access
from business_rag.config import load_config
from business_rag.document_sync import DocumentSync, sync_project
from business_rag.index_storage import IndexStorage, initialize_index
from business_rag.ingestion import Ingestion
from business_rag.model_runtime import ModelRuntime
from business_rag.retrieval import SearchMode
from business_rag.storage import StorageError, open_storage
from business_rag.sync_state import SyncError
from evaluation.acceptance import assess, load_criteria
from evaluation.dataset import load_dataset
from evaluation.reference import reference_dataset, reference_source
from evaluation.runner import run_project, snapshot, write_report


def percentile95(samples: list[float]) -> float | None:
    return sorted(samples)[ceil(0.95 * len(samples)) - 1] if samples else None


def peak_mib() -> float:
    memory = psutil.Process().memory_info()
    return getattr(memory, "peak_wset", memory.rss) / 2**20


def environment(threads: int) -> dict:
    return {
        "os": platform.platform(), "python": platform.python_version(),
        "cpu": os.environ.get("PROCESSOR_IDENTIFIER", platform.processor()),
        "logical_cpus": os.cpu_count(), "ram_mib": round(psutil.virtual_memory().total / 2**20),
        "torch_threads": threads,
    }


def scratch_config(config, work: Path, *, reference: bool):
    work = work.resolve()
    protected = (config.storage.qdrant_path, config.storage.sync_state_path.parent)
    if any(work.is_relative_to(path) or path.is_relative_to(work) for path in protected):
        raise ValueError("Benchmark requires a separate workspace")
    storage = config.storage.model_copy(update={
        "qdrant_path": work / "qdrant", "sync_state_path": work / "state" / "sync_state.json",
    })
    if reference:
        source = config.source.model_copy(update={
            "folder_id": "reference-root", "allowed_branches": ("ISD",), "shared_drive": False,
        })
        return config.model_copy(update={"project_id": "reference", "source": source, "storage": storage})
    return config.model_copy(update={"storage": storage})


def measure_sync(config, *, reference: bool, runtime=None, ingestion=None) -> dict:
    require_access(config, "sync", config.project_id)
    if config.storage.qdrant_path.exists() or config.storage.sync_state_path.exists():
        raise ValueError("Sync benchmark requires a fresh index")
    initialize_index(config)
    rows = {}
    source_fingerprint = None
    with open_storage(config.storage) as client:
        runtime = runtime if runtime is not None else ModelRuntime(config)
        if reference:
            ingestion = ingestion if ingestion is not None else Ingestion(config)
            service = DocumentSync(IndexStorage(config, client), reference_source(config), ingestion,
                                   runtime.embed_batch)
            sync = service.sync
        else:
            def sync():
                return sync_project(config, client, runtime=runtime)
        for label in ("initial", "repeat"):
            start = perf_counter()
            report = sync()
            counts = asdict(report)
            counts.pop("issues")
            rows[label] = {
                **counts, "last_checked_at": str(report.last_checked_at) if report.last_checked_at else None,
                "last_success_at": str(report.last_success_at) if report.last_success_at else None,
                "issues": [issue.code for issue in report.issues],
                "elapsed_seconds": perf_counter() - start, "process_peak_mib": peak_mib(),
            }
            if label == "initial" and report.status != "updated":
                break
        if rows.get("initial", {}).get("status") == "updated":
            with IndexStorage(config, client).read_evidence() as state:
                source_fingerprint = snapshot(state)["source"]
    repeat = rows.get("repeat", {})
    return {"runs": rows, "source_fingerprint": source_fingerprint,
            "no_op": repeat.get("status") == "up_to_date" and repeat.get("embedded_chunks") == 0}


def _worker(args) -> dict:
    import torch

    torch.set_num_threads(args.threads)
    config = load_config(args.config)
    if args.work_dir:
        config = scratch_config(config, args.work_dir, reference=args.reference)
    if args.kind == "sync":
        return measure_sync(config, reference=args.reference)
    dataset = reference_dataset() if args.reference else load_dataset(args.dataset)
    verifier = reference_source(config, denied=True).verify_read_access if args.reference else None
    runtime = ModelRuntime(config)
    if args.kind == "warm":
        _ = runtime.embedder
        if args.mode == SearchMode.HYBRID_RERANK:
            _ = runtime.reranker
    report = run_project(config, dataset, args.split, args.mode, args.k, runtime=runtime, verify_access=verifier,
                         warmup=args.kind == "warm", first_only=args.kind == "cold")
    return {"report": report, "process_peak_mib": peak_mib()}


def _run_worker(args, kind: str, work: Path, output: Path, mode: SearchMode) -> dict:
    command = [sys.executable, "-m", "evaluation.benchmark", "_worker", "--kind", kind,
               "--config", str(args.config.resolve()), "--report", str(output), "--mode", mode.value,
               "--threads", str(args.threads), "--k", str(args.k), "--split", args.split]
    if work:
        command.extend(("--work-dir", str(work)))
    if args.reference:
        command.append("--reference")
    if args.dataset:
        command.extend(("--dataset", str(args.dataset.resolve())))
    env = dict(os.environ, HF_HUB_OFFLINE="1", OMP_NUM_THREADS=str(args.threads), MKL_NUM_THREADS=str(args.threads))
    subprocess.run(command, env=env, check=True)
    return json.loads(output.read_text(encoding="utf-8"))


def _latency(runs: list[dict]) -> dict:
    cases = [case for run in runs for case in run["report"]["cases"]]
    samples = [case["elapsed_seconds"] for case in cases
               if not case["issue"] and case["status"] in ("ok", "insufficient_evidence")]
    return {"samples": len(samples), "failed": len(cases) - len(samples), "p95_seconds": percentile95(samples),
            "process_peak_mib": max((run["process_peak_mib"] for run in runs), default=None)}


def _baseline(results: dict) -> dict | None:
    eligible = [(mode, row) for mode, row in results.items()
                if row["report"]["valid"] and row["warm"]["samples"]
                and not row["cold"]["failed"] and not row["warm"]["failed"]
                and all(case["conditions_passed"] is not False for case in row["report"]["cases"])]
    if not eligible:
        return None
    mode, _ = max(eligible, key=lambda item: (
        next(value for metric, value in item[1]["report"]["metrics"].items() if metric.startswith("recall@")),
        next(value for metric, value in item[1]["report"]["metrics"].items() if metric.startswith("ndcg@")),
        -item[1]["warm"]["p95_seconds"],
    ))
    return {"mode": mode, "basis": ["required conditions", "recall", "ndcg", "warm p95"]}


def _compare_misses(results: dict) -> None:
    def cases(mode):
        return {case["id"]: case for case in results[mode.value]["report"]["cases"]}

    dense = cases(SearchMode.DENSE)
    hybrid = cases(SearchMode.HYBRID)
    for case_id, case in cases(SearchMode.HYBRID_RERANK).items():
        missing = set(case["missed_relevance"])
        if case["diagnosis"] == "undetermined" and missing - set(hybrid[case_id]["missed_relevance"]):
            case["diagnosis"] = "rerank"
    for case_id, case in hybrid.items():
        missing = set(case["missed_relevance"])
        if case["diagnosis"] == "undetermined" and missing - set(dense[case_id]["missed_relevance"]):
            case["diagnosis"] = "retrieval"


def _benchmark(args) -> dict:
    work = args.work_dir.resolve() if args.work_dir else None
    if work:
        scratch_config(load_config(args.config), work, reference=args.reference)
        work.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(prefix="business-rag-eval-") as temporary:
        outputs = Path(temporary)
        sync = None
        if args.reference or args.command == "sync":
            sync = _run_worker(args, "sync", work, outputs / "sync.json", args.mode)
        report = {"environment": environment(args.threads), "cache": "preloaded snapshots; offline",
                  "sync": sync}
        if args.command == "sync" or (sync is not None and not sync["no_op"]):
            return report
        results = {}
        for mode in (list(SearchMode) if args.reference else [args.mode]):
            print(f"Measuring {mode.value}", file=sys.stderr, flush=True)
            cold = [_run_worker(args, "cold", work, outputs / f"{mode}-cold-{i}.json", mode)
                    for i in range(args.cold_samples)]
            warm = _run_worker(args, "warm", work, outputs / f"{mode}-warm.json", mode)
            if any(run["report"]["snapshot"] != warm["report"]["snapshot"] for run in cold):
                raise SyncError("evaluation_snapshot_changed")
            results[mode.value] = {"report": warm["report"], "cold": _latency(cold), "warm": _latency([warm])}
        if len({row["report"]["snapshot"]["index"] for row in results.values()}) != 1:
            raise SyncError("evaluation_snapshot_changed")
        if args.reference:
            _compare_misses(results)
        report.update(results=results, baseline=_baseline(results) if args.reference else None)
        return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("framework", "project", "sync", "_worker"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path)
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--mode", type=SearchMode, choices=list(SearchMode), default=SearchMode.HYBRID_RERANK)
    parser.add_argument("--split", choices=("reference", "tuning", "acceptance"), default="tuning")
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--cold-samples", type=int, default=3)
    parser.add_argument("--criteria", type=Path, help="Approved criteria for a project acceptance run")
    parser.add_argument("--sync-report", type=Path, help="Sync benchmark report on the same project source")
    parser.add_argument("--kind", choices=("sync", "cold", "warm"), help=argparse.SUPPRESS)
    parser.add_argument("--reference", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.reference and args.command != "_worker":
        parser.error("Use the framework command for the reference corpus")
    if args.command == "framework":
        args.reference = True
        args.split = "reference"
    if args.threads < 1 or args.cold_samples < 0:
        parser.error("Threads must be positive and cold-samples nonnegative")
    if args.command in ("framework", "sync") and not args.work_dir:
        parser.error("This command requires --work-dir for a fresh index")
    if args.command == "project" and (not args.dataset or args.work_dir or args.split == "reference"):
        parser.error("Project benchmark requires a project dataset and its configured index")
    if (args.criteria or args.sync_report) and (args.command != "project" or args.split != "acceptance"):
        parser.error("Acceptance criteria and sync reports require project --split acceptance")
    try:
        criteria = load_criteria(args.criteria) if args.criteria else None
        sync_report = json.loads(args.sync_report.read_text(encoding="utf-8"))["sync"] if args.sync_report else None
        report = _worker(args) if args.command == "_worker" else _benchmark(args)
        if args.command == "project" and args.split == "acceptance":
            report["acceptance"] = assess(report, criteria, sync_report)
        write_report(args.report, report)
    except SyncError as exc:
        parser.exit(2, f"{exc.code}\n")
    except (KeyError, OSError, StorageError, ValueError, subprocess.CalledProcessError):
        parser.exit(2, "evaluation_benchmark_failed\n")
    if args.command in ("framework", "sync") and not report["sync"]["no_op"]:
        return 1
    if args.command == "framework":
        return 0 if report["baseline"] else 1
    if args.command == "project":
        if args.split == "acceptance":
            return 0 if report["acceptance"]["status"] == "passed" else 1
        return 0 if next(iter(report["results"].values()))["report"]["valid"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
