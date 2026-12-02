"""Validate the input shared by framework and project evaluation."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, model_validator

from business_rag.config import ConfigSection

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Split = Literal["reference", "tuning", "acceptance"]
EvidenceLevel = Literal["section", "rule"]
Scenario = Literal["semantic", "identifier", "exception", "multi_document",
                   "revision", "missing_evidence", "access"]


class EvidenceRef(ConfigSection):
    document_id: Text
    evidence_id: Text
    source_version: Text | None = None

    @property
    def identity(self) -> tuple[str, str]:
        return self.document_id, self.evidence_id


class Relevance(EvidenceRef):
    grade: int = Field(strict=True, gt=0)


class Conditions(ConfigSection):
    required: tuple[EvidenceRef, ...] = ()
    forbidden: tuple[EvidenceRef, ...] = ()
    status: Literal["ok", "insufficient_evidence"] | None = None

    @model_validator(mode="after")
    def validate_expectations(self):
        if not (self.required or self.forbidden or self.status):
            raise ValueError("Empty conditions")
        if self.required and self.status == "insufficient_evidence":
            raise ValueError("Required evidence conflicts with insufficient evidence")
        if any(
            required.identity == forbidden.identity
            and (required.source_version is None or forbidden.source_version is None
                 or required.source_version == forbidden.source_version)
            for required in self.required for forbidden in self.forbidden
        ):
            raise ValueError("Required evidence overlaps forbidden evidence")
        return self


class Case(ConfigSection):
    id: Text
    query: Text = Field(repr=False)
    split: Split
    scenario: Scenario
    level: EvidenceLevel
    module: Text | None = None
    relevance: tuple[Relevance, ...] = ()
    conditions: Conditions | None = None

    @model_validator(mode="after")
    def validate_expectations(self):
        if not self.relevance and self.conditions is None:
            raise ValueError("Expected relevance or conditions")
        if len({ref.identity for ref in self.relevance}) != len(self.relevance):
            raise ValueError("Duplicate relevance identity")
        if self.relevance and self.conditions and self.conditions.status == "insufficient_evidence":
            raise ValueError("Relevant evidence conflicts with insufficient evidence")
        return self


class Dataset(ConfigSection):
    version: Text
    cases: tuple[Case, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_splits(self):
        if len({case.id for case in self.cases}) != len(self.cases):
            raise ValueError("Duplicate case ID")
        splits = {case.split for case in self.cases}
        if "reference" in splits and len(splits) != 1:
            raise ValueError("Reference and project cases must use separate datasets")
        tuning = {(case.query.casefold(), case.module) for case in self.cases if case.split == "tuning"}
        acceptance = {(case.query.casefold(), case.module) for case in self.cases if case.split == "acceptance"}
        if tuning & acceptance:
            raise ValueError("A query appears in tuning and acceptance")
        return self

    def select(self, split: Split) -> tuple[Case, ...]:
        cases = tuple(case for case in self.cases if case.split == split)
        if not cases:
            raise ValueError("Selected split has no cases")
        return cases


def load_dataset(path: Path) -> Dataset:
    return Dataset.model_validate_json(path.read_bytes())
