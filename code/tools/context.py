"""Per-case context shared by every tool, plus the evidence ledger that records what the agent retrieved."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent.schemas import ContributionTerm, CreativeDescription, RequestRules, UnitValue, WindowDescription
from data_access.loader import Dataset
from data_access.models import Request, Scope
from tools.text_labels import TextLabelStore


@dataclass
class LedgerEntry:
    evidence_id: str
    tool: str
    note: str


@dataclass
class EvidenceLedger:
    """Every source ID a tool returned to the model. Citations must come from here."""

    entries: dict[str, LedgerEntry] = field(default_factory=dict)

    def add(self, evidence_id: str | None, tool: str, note: str = "") -> None:
        if evidence_id and evidence_id not in self.entries:
            self.entries[evidence_id] = LedgerEntry(evidence_id=evidence_id, tool=tool, note=note)

    def add_many(self, evidence_ids: list[str], tool: str) -> None:
        for evidence_id in evidence_ids:
            self.add(evidence_id, tool)

    def __contains__(self, evidence_id: object) -> bool:
        return evidence_id in self.entries

    def as_list(self) -> list[dict[str, str]]:
        return [vars(e) for e in self.entries.values()]


@dataclass
class CaseContext:
    dataset: Dataset
    request: Request
    labels: TextLabelStore
    rules: RequestRules
    media: dict[str, CreativeDescription]
    windows: dict[str, WindowDescription] = field(default_factory=dict)
    contribution_terms: dict[str, ContributionTerm] = field(default_factory=dict)
    model_unit_values: list[UnitValue] = field(default_factory=list)
    ledger: EvidenceLedger = field(default_factory=EvidenceLedger)
    allocations: dict[str, Any] = field(default_factory=dict)
    price_tests: dict[str, Any] = field(default_factory=dict)

    @property
    def case_id(self) -> str:
        return self.request.case_id

    @property
    def scopes(self) -> list[Scope]:
        return self.dataset.scopes_by_case.get(self.case_id, [])

    def scope(self, scope_id: str) -> Scope | None:
        scope = self.dataset.scopes.get(scope_id)
        return scope if scope is not None and scope.case_id == self.case_id else None
