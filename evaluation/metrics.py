"""Measure retrieval against judged evidence and observable conditions."""

import json
from collections.abc import Iterable
from dataclasses import dataclass

from ranx import Qrels, Run, evaluate

from business_rag.retrieval import Evidence, RetrievalResult
from evaluation.dataset import Case, EvidenceLevel, EvidenceRef


def evidence_identity(item: Evidence, level: EvidenceLevel) -> tuple[str, str] | None:
    identifier = item.section_id if level == "section" else item.rule_id
    return (item.document_id, identifier) if identifier is not None else None


def _matches(ref: EvidenceRef, item: Evidence, level: EvidenceLevel) -> bool:
    return ref.identity == evidence_identity(item, level) and (
        ref.source_version is None or ref.source_version == item.source_version
    )


def ranked_evidence(items: Iterable[Evidence], level: EvidenceLevel) -> tuple[Evidence, ...]:
    unique = {}
    for item in items:
        if (key := evidence_identity(item, level)) is not None:
            unique.setdefault(key, item)
    return tuple(unique.values())


def _key(identity: tuple[str, str], *, wrong_revision: bool = False) -> str:
    return json.dumps((*identity, wrong_revision), ensure_ascii=True, separators=(",", ":"))


@dataclass(frozen=True)
class RankingScores:
    average: dict[str, float]
    by_case: dict[str, dict[str, float]]
    missed: dict[str, tuple[int, ...]]


def score_ranking(cases: Iterable[Case], results: dict[str, RetrievalResult], k: int) -> RankingScores:
    if k < 1:
        raise ValueError("K must be positive")
    qrels, runs, missed = {}, {}, {}
    for case in cases:
        if not case.relevance:
            continue
        labels = {ref.identity: ref for ref in case.relevance}
        qrels[case.id] = {_key(ref.identity): ref.grade for ref in case.relevance}
        ranked = ranked_evidence(results[case.id].evidence, case.level)[:k]
        run = {}
        for rank, item in enumerate(ranked):
            identity = evidence_identity(item, case.level)
            ref = labels.get(identity)
            key = _key(identity, wrong_revision=ref is not None and not _matches(ref, item, case.level))
            run[key] = float(k - rank)
        runs[case.id] = run
        missed[case.id] = tuple(i for i, ref in enumerate(case.relevance) if _key(ref.identity) not in run)
    if not qrels:
        return RankingScores({}, {}, {})
    names = [f"{metric}@{k}" for metric in ("recall", "hit_rate", "mrr", "ndcg")]
    by_case = {case_id: dict.fromkeys(names, 0.0) for case_id in qrels}
    answered = {case_id: run for case_id, run in runs.items() if run}
    if answered:
        judgments = Qrels({case_id: qrels[case_id] for case_id in answered})
        scores = evaluate(judgments, Run(answered), names, return_mean=False)
        for metric in names:
            for case_id, score in zip(judgments.get_query_ids(), scores[metric], strict=True):
                by_case[case_id][metric] = float(score)
    average = {metric: sum(row[metric] for row in by_case.values()) / len(by_case) for metric in names}
    return RankingScores(average, by_case, missed)


def operational_error(result: RetrievalResult) -> str | None:
    if result.status not in ("ok", "insufficient_evidence"):
        return result.status
    return result.issue


def check_conditions(case: Case, result: RetrievalResult) -> tuple[str, ...]:
    conditions = case.conditions
    if conditions is None:
        return ()
    failures = []
    if operational_error(result):
        failures.append("operational_error")
    if conditions.status and (
        conditions.status != result.status
        or (conditions.status == "insufficient_evidence" and result.evidence)
    ):
        failures.append("unexpected_status")
    for index, ref in enumerate(conditions.required):
        if not any(_matches(ref, item, case.level) for item in result.evidence):
            failures.append(f"required_missing:{index}")
    for index, ref in enumerate(conditions.forbidden):
        if any(_matches(ref, item, case.level) for item in result.evidence):
            failures.append(f"forbidden_present:{index}")
    return tuple(failures)
