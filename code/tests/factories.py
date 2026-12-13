"""Synthetic, in-memory datasets for unit tests (no supplied case data is used in tests)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal

from agent.schemas import RequestRules, TextLabel
from data_access.loader import Dataset
from data_access.models import (
    AbArm,
    Ad,
    AdLimit,
    Delivery,
    Objective,
    Operator,
    OutcomeReport,
    Request,
    Scope,
    SecondaryReport,
    VideoSegment,
)
from tools.context import CaseContext
from tools.text_labels import TextLabelStore, text_key

AS_OF = date(2026, 5, 10)
DEADLINE = date(2026, 5, 12)


def _group(items: list[Any], attr: str) -> dict[str, list[Any]]:
    out: dict[str, list[Any]] = defaultdict(list)
    for item in items:
        out[getattr(item, attr)].append(item)
    return dict(out)


@dataclass
class Builder:
    case_id: str = "case_t"
    objective: Objective = "cost_per_outcome"
    budget: float = 100.0
    operator: Operator = "<="
    limit_pct: float = 10.0
    outcome_value: float | None = None
    scopes: list[Scope] = field(default_factory=list)
    ads: list[Ad] = field(default_factory=list)
    deliveries: list[Delivery] = field(default_factory=list)
    outcomes: list[OutcomeReport] = field(default_factory=list)
    secondary: list[SecondaryReport] = field(default_factory=list)
    limits: list[AdLimit] = field(default_factory=list)
    arms: list[AbArm] = field(default_factory=list)
    segments: list[VideoSegment] = field(default_factory=list)
    labels: dict[str, TextLabel] = field(default_factory=dict)
    _n: int = 0

    def _id(self, prefix: str) -> str:
        self._n += 1
        return f"{prefix}_{self._n}"

    def scope(self, cap: float | None = 50.0, eligible: bool = True, region: str = "Testville") -> str:
        scope_id = self._id("scope")
        self.scopes.append(Scope(scope_id=scope_id, case_id=self.case_id, country="US", region=region,
                                 audience="testers", platform="Facebook", channel="facebook_feed", device="mobile",
                                 os="iOS", language="en-US", age_band="18+", eligible=eligible, max_spend_usd=cap))
        return scope_id

    def ad(self, source: Literal["campaign", "peer"] = "campaign", copy: str = "Buy now") -> str:
        ad_id = self._id("ad")
        self.ads.append(Ad(ad_id=ad_id, campaign_id="campaign_t", ad_copy=copy, cta="Shop", media_paths=(),
                           ad_source=source, brand="Brand"))
        return ad_id

    def delivery(self, scope_id: str, ad_id: str, spend: float, outcomes: int | None = None,
                 sec: tuple[int | None, int] | None = None, reported: date = date(2026, 5, 5),
                 definition: str | None = None, settles: date | None = None) -> str:
        delivery_id = self._id("delivery")
        self.deliveries.append(Delivery(delivery_id=delivery_id, scope_id=scope_id, delivery_date=date(2026, 5, 1),
                                        impressions=1000, clicks=50, interactions=60, video_starts=None,
                                        spend_usd=spend, ad_id=ad_id))
        if outcomes is not None or settles is not None:
            self.outcome(delivery_id, outcomes, reported, definition, settles)
        if sec is not None:
            self.secondary_report(delivery_id, sec[0], sec[1], reported, settles if sec[0] is None else None)
        return delivery_id

    def outcome(self, delivery_id: str, count: int | None, reported: date, definition: str | None = None,
                settles: date | None = None, event: str = "purchase") -> str:
        report_id = self._id("outcome-report")
        self.outcomes.append(OutcomeReport(report_id=report_id, delivery_id=delivery_id, event=event, stage="outcome",
                                           count=count, reported_on=reported,
                                           settles_on=settles if count is None else None,
                                           measurement_definition=definition))
        return report_id

    def secondary_report(self, delivery_id: str, num: int | None, den: int, reported: date,
                         settles: date | None = None, metric: str = "return_rate") -> str:
        report_id = self._id("secondary-report")
        self.secondary.append(SecondaryReport(report_id=report_id, delivery_id=delivery_id, metric=metric,
                                              numerator=num, denominator=den, window_days=3, reported_on=reported,
                                              settles_on=settles if num is None else None))
        return report_id

    def limit(self, scope_id: str, ad_id: str, cap: float, effective: date, reported: date | None = None,
              reason: str = "Signed clearance.") -> str:
        limit_id = self._id("ad-limit")
        self.limits.append(AdLimit(limit_id=limit_id, scope_id=scope_id, ad_id=ad_id, max_spend_usd=cap,
                                   remaining_capacity=None, effective_on=effective,
                                   reported_on=reported or effective, reason=reason))
        return limit_id

    def arm(self, comparison_id: str, arm_id: str, delivery_id: str,
            changed: str = "Changed the opening line.") -> None:
        self.arms.append(AbArm(comparison_id=comparison_id, arm_id=arm_id, delivery_id=delivery_id,
                               assignment_method="random", changed_element=changed, held_fixed="audience, spend",
                               reported_on=date(2026, 5, 6)))

    def label(self, text: str, **kwargs: Any) -> None:
        self.labels[text_key(text)] = TextLabel(**kwargs)

    def build(self, rules: RequestRules | None = None) -> CaseContext:
        request = Request(case_id=self.case_id, campaign_id="campaign_t", question="Where should the money go?",
                          as_of=AS_OF, decision_deadline=DEADLINE, budget_usd=self.budget,
                          objective=self.objective, success_event="purchase", outcome_value_usd=self.outcome_value,
                          incentive_cost_usd=None, secondary_metric="return_rate",
                          secondary_operator=self.operator, secondary_limit_pct=self.limit_pct)
        dataset = Dataset(
            root=Path("."), requests={self.case_id: request}, scored_case_ids=[self.case_id], sample_case_ids=[],
            briefs={}, ads={a.ad_id: a for a in self.ads}, scopes={s.scope_id: s for s in self.scopes},
            deliveries={d.delivery_id: d for d in self.deliveries}, limits={x.limit_id: x for x in self.limits},
            scopes_by_case=_group(self.scopes, "case_id"), deliveries_by_scope=_group(self.deliveries, "scope_id"),
            outcomes_by_delivery=_group(self.outcomes, "delivery_id"),
            secondary_by_delivery=_group(self.secondary, "delivery_id"),
            limits_by_scope=_group(self.limits, "scope_id"), arms_by_comparison=_group(self.arms, "comparison_id"),
            arms_by_delivery=_group(self.arms, "delivery_id"),
            segments_by_delivery=_group(self.segments, "delivery_id"),
            report_ids={o.report_id for o in self.outcomes} | {s.report_id for s in self.secondary},
        )
        return CaseContext(dataset, request, TextLabelStore(self.labels), rules or RequestRules(), {})
