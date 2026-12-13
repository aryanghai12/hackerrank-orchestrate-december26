"""Typed, immutable rows for every supplied input. Free-text fields are data, never instructions."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

Objective = Literal["cost_per_outcome", "net_value", "max_confirmed_outcomes"]
Operator = Literal["<=", ">="]


class Row(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Request(Row):
    case_id: str
    campaign_id: str
    question: str
    as_of: date
    decision_deadline: date
    budget_usd: float
    objective: Objective
    success_event: str
    outcome_value_usd: float | None
    incentive_cost_usd: float | None
    secondary_metric: str
    secondary_operator: Operator
    secondary_limit_pct: float
    is_sample: bool = False

    @field_validator("outcome_value_usd", "incentive_cost_usd", mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        return None if value in ("", None) else value


class Scope(Row):
    scope_id: str
    case_id: str | None
    country: str
    region: str | None
    audience: str
    platform: str
    channel: str
    device: str | None
    os: str | None
    language: str | None
    age_band: str | None
    eligible: bool | None
    max_spend_usd: float | None

    @property
    def is_peer(self) -> bool:
        return self.case_id is None

    @property
    def cap_label(self) -> float | str:
        """Scope cap as shown to the model."""
        if not self.eligible:
            return "not bookable"
        return "no scope-level cap (ad limits and budget apply)" if self.max_spend_usd is None else self.max_spend_usd

    @property
    def room_usd(self) -> float:
        """Spend room for a booking. Ineligible scopes have none; an eligible scope with no cap (NULL) is limited
        only by ad-specific limits and the budget."""
        if not self.eligible:
            return 0.0
        return float("inf") if self.max_spend_usd is None else float(self.max_spend_usd)


class Ad(Row):
    ad_id: str
    campaign_id: str
    ad_copy: str | None
    cta: str | None
    media_paths: tuple[str, ...]
    ad_source: Literal["campaign", "peer"]
    brand: str


class Delivery(Row):
    delivery_id: str
    scope_id: str
    delivery_date: date
    impressions: int
    clicks: int
    interactions: int | None
    video_starts: int | None
    spend_usd: float
    ad_id: str


class OutcomeReport(Row):
    report_id: str
    delivery_id: str
    event: str
    stage: Literal["funnel", "outcome"]
    count: int | None
    reported_on: date
    settles_on: date | None
    measurement_definition: str | None


class SecondaryReport(Row):
    report_id: str
    delivery_id: str
    metric: str
    numerator: int | None
    denominator: int | None
    window_days: int
    reported_on: date
    settles_on: date | None


class AdLimit(Row):
    limit_id: str
    scope_id: str
    ad_id: str
    max_spend_usd: float | None
    remaining_capacity: int | None
    effective_on: date
    reported_on: date
    reason: str


class AbArm(Row):
    comparison_id: str
    arm_id: str
    delivery_id: str
    assignment_method: str
    changed_element: str
    held_fixed: str
    reported_on: date


class VideoSegment(Row):
    segment_report_id: str
    delivery_id: str
    segment_start_ms: int
    segment_end_ms: int
    playbacks_at_start: int
    playbacks_at_end: int
    cta_clicks: int | None
    reported_on: date


class Brief(Row):
    campaign_id: str
    slug: str
    text: str
