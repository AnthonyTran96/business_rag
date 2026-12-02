"""Compare an approved acceptance run with the project's agreed criteria."""

import re
from pathlib import Path
from typing import Annotated, get_args

from pydantic import Field, model_validator

from business_rag.config import ConfigSection
from evaluation.dataset import Scenario, Text

Score = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Seconds = Annotated[float, Field(gt=0, allow_inf_nan=False)]


class Check(ConfigSection):
    passed: bool = Field(strict=True)
    reference: Text


class AcceptanceCriteria(ConfigSection):
    dataset_fingerprint: Text
    reviewer: Text
    approval_reference: Text
    minimum_metrics: dict[Text, Score] = Field(min_length=1)
    max_warm_p95_seconds: Seconds
    max_initial_sync_seconds: Seconds
    max_no_op_sync_seconds: Seconds
    permissions: Check | None = None
    idempotency: Check | None = None
    recovery: Check | None = None
    coding: Check | None = None

    @model_validator(mode="after")
    def validate_metrics(self):
        names = {name.partition("@")[0] for name in self.minimum_metrics}
        if any(not re.fullmatch(r"(recall|hit_rate|mrr|ndcg)@[1-9][0-9]*", name)
               for name in self.minimum_metrics):
            raise ValueError("Expected metric names with a positive cutoff")
        if "recall" not in names or not names.intersection({"mrr", "ndcg"}):
            raise ValueError("Acceptance requires recall and MRR or nDCG thresholds")
        return self


def load_criteria(path: Path) -> AcceptanceCriteria:
    return AcceptanceCriteria.model_validate_json(path.read_bytes())


def assess(
    report: dict, criteria: AcceptanceCriteria | None, sync: dict | None = None,
) -> dict:
    if criteria is None:
        return {"status": "pending", "missing": ["approved_criteria"], "failed": []}
    row = next(iter(report["results"].values()))
    retrieval = row["report"]
    missing, failed = [], []
    observed = {}

    def compare(name, actual, threshold, *, minimum=False):
        observed[name] = {"actual": actual, "threshold": threshold}
        if actual is None:
            missing.append(name)
        elif (actual < threshold if minimum else actual > threshold):
            failed.append(name)

    if retrieval["split"] != "acceptance" or retrieval["dataset_fingerprint"] != criteria.dataset_fingerprint:
        missing.append("approved_acceptance_dataset")
    if set(retrieval["dataset_splits"]) != {"tuning", "acceptance"}:
        missing.append("dataset_splits")
    if set(get_args(Scenario)) - set(retrieval["dataset_scenarios"]):
        missing.append("dataset_scenario_coverage")
    if not retrieval["valid"] or row["warm"]["failed"] or row["cold"]["failed"]:
        failed.append("retrieval_operational_errors")
    if any(case["conditions_passed"] is False for case in retrieval["cases"]):
        failed.append("dataset_conditions")
    for metric, minimum in criteria.minimum_metrics.items():
        compare(metric, retrieval["metrics"].get(metric), minimum, minimum=True)
    compare("warm_p95_seconds", row["warm"]["p95_seconds"], criteria.max_warm_p95_seconds)
    runs = {}
    if sync and sync.get("source_fingerprint") == retrieval["snapshot"]["source"]:
        runs = sync["runs"]
        if not sync["no_op"]:
            failed.append("sync_no_op")
    compare("initial_sync_seconds", runs.get("initial", {}).get("elapsed_seconds"), criteria.max_initial_sync_seconds)
    compare("no_op_sync_seconds", runs.get("repeat", {}).get("elapsed_seconds"), criteria.max_no_op_sync_seconds)
    for name in ("permissions", "idempotency", "recovery", "coding"):
        check = getattr(criteria, name)
        if check is None:
            missing.append(name)
        elif not check.passed:
            failed.append(name)
    return {
        "status": "failed" if failed else "pending" if missing else "passed",
        "missing": missing, "failed": failed, "observed": observed,
        "criteria": criteria.model_dump(mode="json"),
    }
