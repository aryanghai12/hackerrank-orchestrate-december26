"""Pydantic schemas for LLM-produced artifacts and the agent's final plan."""

from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ModelOutput(BaseModel):
    """Base for schemas filled by an LLM: a JSON null for a list field means an empty list."""

    @field_validator("*", mode="before")
    @classmethod
    def _null_list(cls, value: object, info: object) -> object:
        field = cls.model_fields.get(getattr(info, "field_name", "") or "")
        if isinstance(value, str) and value.strip().lower() in {"null", "none", "n/a"}:
            value = None
        if value is None and field is not None and "list" in str(field.annotation):
            return []
        if value is None and field is not None and field.annotation is str:
            return ""
        if value is None and field is not None and not field.is_required() and field.default is not None:
            return field.default
        return value

# ---------------------------------------------------------------- P1: text labels

TextType = Literal["measurement_definition", "limit_reason", "ab_change"]

VALID_OUTCOME_KINDS = frozenset(
    {"standard", "final_reconciled", "signed_reconciliation", "signed_replacing", "pilot_final", "outcome_definition"}
)
INVALID_OUTCOME_KINDS = frozenset(
    {
        "pending_review",
        "operational_dashboard",
        "placeholder",
        "planning_attribution",
        "outbound_clicks",
        "funnel_denominator",
        "other_metric",
    }
)
LIMIT_KINDS = frozenset(
    {
        "signed_clearance",
        "current_ceiling",
        "placement_approval",
        "provisional",
        "superseded",
        "future_window",
        "backup_capacity",
        "stock_cap",
        "creative_requirement",
        "pricing_note",
        "operational_update",
        "other",
    }
)


class TextLabel(ModelOutput):
    model_config = ConfigDict(extra="ignore")

    text_type: TextType
    kind: str
    qualifies_as_outcome: bool | None = None
    requirement_text: str | None = None
    prices_usd: list[float] = Field(default_factory=list)
    dates: list[str] = Field(default_factory=list)
    varied_elements: list[str] = Field(default_factory=list)
    single_element: bool | None = None
    source: Literal["llm", "heuristic"] = "llm"


class ContributionTerm(ModelOutput):
    """Signed per-outcome contribution stated in a limit note (P1c)."""

    contribution_per_outcome_usd: float | None = None
    basis: Literal["before_incentive", "after_incentive", "unspecified"] = "unspecified"
    booking_price_usd: float | None = None
    applies_to_current_booking: bool = True


# ---------------------------------------------------------------- P2: request rules


class UnitValue(ModelOutput):
    ad_id: str
    value_usd: float
    effective_on: date | None = None


class FixedLine(ModelOutput):
    ad_id: str
    market: str
    spend_usd: float
    projected_outcomes: float
    projected_secondary_numerator: float | None = None
    projected_secondary_denominator: float | None = None


class FixedOption(ModelOutput):
    name: str
    lines: list[FixedLine]


class SharedCap(ModelOutput):
    ad_ids: list[str]
    cap_usd: float
    effective_on: date | None = None


class TestPricing(ModelOutput):
    per_arm_media_usd: float | None = None
    arm_count: int = 2
    one_time_fees_usd: float = 0.0
    slot_date: date | None = None
    readout_deadline: date | None = None


class RequestRules(ModelOutput):
    """Request-specific terms extracted from the question text. Every number must appear in the question."""

    model_config = ConfigDict(extra="ignore")

    min_confirmed_outcomes: int | None = None
    unit_values: list[UnitValue] = Field(default_factory=list)
    offer_credit_per_outcome_usd: float | None = None
    fixed_booking_options: list[FixedOption] = Field(default_factory=list)
    shared_caps: list[SharedCap] = Field(default_factory=list)
    test_pricing: TestPricing | None = None
    required_creative_elements: list[str] = Field(default_factory=list)
    conditional_notes: list[str] = Field(default_factory=list)
    requested_computations: list[str] = Field(default_factory=list)
    reference_delivery_ids: list[str] = Field(default_factory=list)
    named_markets: list[str] = Field(default_factory=list)
    dropped_fields: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------- P3: media descriptions


class Shot(ModelOutput):
    start_ms: int
    end_ms: int
    framing: str
    subject: str
    product_visibility: str
    setting: str
    on_screen_text: str = ""


class CreativeDescription(ModelOutput):
    media_path: str
    media_type: Literal["image", "video"]
    duration_ms: int | None = None
    language: str
    summary: str
    shots: list[Shot]
    cta_text_visible: str | None = None
    offer_or_price_claims: list[str] = Field(default_factory=list)
    audio_summary: str | None = None
    legibility_issues: list[str] = Field(default_factory=list)
    text_addressing_ai: str | None = None


class WindowFrame(ModelOutput):
    t_ms: int
    camera_view: str
    subject_orientation: str
    product_visibility: str
    setting: str
    on_screen_text: str = ""


class WindowDescription(ModelOutput):
    """What viewers saw in one served window of a video (P3b), from dense keyframes."""

    media_path: str
    start_ms: int
    end_ms: int
    frames: list[WindowFrame]
    window_summary: str


# ---------------------------------------------------------------- final plan (submit_plan arguments)

ExclusionReason = Literal[
    "creative_requirement_unmet", "language_mismatch", "names_other_market", "request_rule", "audit_failure"
]


class Exclusion(ModelOutput):
    ad_id: str
    scope_id: str
    reason_code: ExclusionReason
    evidence_ids: list[str]
    note: str


class RequirementDecision(ModelOutput):
    requirement_id: str
    ad_id: str
    scope_id: str
    meets: bool
    evidence_ids: list[str] = Field(default_factory=list)
    note: str = ""


class CreativeRecommendation(ModelOutput):
    ad_variant_id: str | None = None
    element: str
    proposed_change: str
    reference: str | None = None
    reason: str | None = None
    source_id: str | None = None


class ComparisonEntry(ModelOutput):
    status: Literal["analyzed", "proposed"]
    comparison_id: str | None = None
    arms: list[str]
    varied: list[str]
    held_fixed: list[str]
    finding: str | None = None
    decision_rule: str | None = None
    price_test_id: str | None = None


class EvidenceRef(ModelOutput):
    source_id: str
    detail: str


_INTERNAL_ID = re.compile(r"^(?:alloc|test)-\d+$")  # tool-run handles, not source records


def _split_ids(value: str) -> list[str]:
    return [part for part in re.split(r"[\s,;]+", value.strip()) if part and not _INTERNAL_ID.match(part)]


class PlanSubmission(ModelOutput):
    allocation_id: str
    exclusions: list[Exclusion] = Field(default_factory=list)
    requirement_decisions: list[RequirementDecision] = Field(default_factory=list)
    creative_recommendations: list[CreativeRecommendation] = Field(default_factory=list)
    comparisons: list[ComparisonEntry] = Field(default_factory=list)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)
    rationale: str
    what_would_change_plan: str = ""

    @field_validator("evidence_refs", mode="after")
    @classmethod
    def _one_id_per_ref(cls, refs: list[EvidenceRef]) -> list[EvidenceRef]:
        """A citation naming several records ("a, b") becomes one citation per record with the same detail."""
        return [EvidenceRef(source_id=sid, detail=ref.detail) for ref in refs for sid in _split_ids(ref.source_id)]

    def with_requirement_exclusions(self) -> PlanSubmission:
        """Every 'does not meet' decision becomes an exclusion citing the requirement and its evidence."""
        decided = {(d.ad_id, d.scope_id): d for d in self.requirement_decisions if not d.meets}
        explicit = [e.model_copy(update={"evidence_ids": list(dict.fromkeys([
            *e.evidence_ids, *([decided[(e.ad_id, e.scope_id)].requirement_id] if (e.ad_id, e.scope_id) in decided
                               else []), e.ad_id]))}) if e.reason_code == "creative_requirement_unmet" else e
            for e in self.exclusions]
        known = {(e.ad_id, e.scope_id) for e in explicit}
        # The decision is about that ad's creative, so the ad itself is cited as the inspected evidence.
        derived = [Exclusion(ad_id=d.ad_id, scope_id=d.scope_id, reason_code="creative_requirement_unmet",
                             evidence_ids=list(dict.fromkeys([d.requirement_id, d.ad_id, *d.evidence_ids])),
                             note=d.note or "requirement not met")
                   for d in self.requirement_decisions if not d.meets and (d.ad_id, d.scope_id) not in known]
        return self.model_copy(update={"exclusions": [*explicit, *derived]})

    @field_validator("comparisons", mode="after")
    @classmethod
    def _proposed_has_no_id(cls, entries: list[ComparisonEntry]) -> list[ComparisonEntry]:
        return [e.model_copy(update={"comparison_id": None}) if e.status == "proposed" else e for e in entries]

    @field_validator("exclusions", mode="after")
    @classmethod
    def _one_id_per_evidence(cls, exclusions: list[Exclusion]) -> list[Exclusion]:
        return [e.model_copy(update={"evidence_ids": [s for i in e.evidence_ids for s in _split_ids(i)]})
                for e in exclusions]
