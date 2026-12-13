"""Per (ad, scope) performance at the cutoff, computed from raw counts.

Rules (all general, none case-specific):
- only rows reported on or before `as_of` exist for the decision;
- an outcome row counts only for the request's success event and only if its provenance label qualifies
  (dashboards, planning decks, placeholders and click exports never do);
- the latest qualifying snapshot wins; a NULL count means pending;
- ratios come from summed numerators and denominators across the pair's deliveries (A/B arms can pool two).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Literal

from agent.schemas import INVALID_OUTCOME_KINDS
from data_access.models import Delivery, OutcomeReport, SecondaryReport
from tools.context import CaseContext
from tools.limits import limit_view
from tools.text_labels import text_key

Status = Literal["confirmed", "pending", "unavailable"]
_KIND_PRIORITY = {"signed_replacing": 4, "final_reconciled": 3, "pilot_final": 3, "signed_reconciliation": 2}


@dataclass
class OutcomeChoice:
    count: int | None
    status: Status
    report_id: str | None
    settles_on: date | None
    rejected: list[dict[str, str]] = field(default_factory=list)


@dataclass
class SecondaryChoice:
    numerator: int | None
    denominator: int | None
    status: Status
    report_id: str | None
    settles_on: date | None
    window_days: int | None


@dataclass
class PairMetrics:
    ad_id: str
    scope_id: str
    delivery_ids: list[str]
    spend_usd: float
    impressions: int
    clicks: int
    outcomes: int | None
    primary_status: Status
    primary_value: float | None
    primary_unit: str
    outcome_report_ids: list[str]
    outcome_settles_on: str | None
    secondary_numerator: int | None
    secondary_denominator: int | None
    secondary_rate_pct: float | None
    secondary_status: Status
    secondary_report_ids: list[str]
    secondary_settles_on: str | None
    meets_limit: bool | None
    settles_after_deadline: bool
    funnel_counts: dict[str, int]
    rejected_snapshots: list[dict[str, str]]

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _outcome_kind(ctx: CaseContext, row: OutcomeReport) -> str:
    if not row.measurement_definition:
        return "standard"
    return ctx.labels.get(row.measurement_definition, "measurement_definition").kind


def select_outcome(ctx: CaseContext, delivery: Delivery) -> OutcomeChoice:
    as_of = ctx.request.as_of
    rejected: list[dict[str, str]] = []
    valid: list[tuple[OutcomeReport, str]] = []
    for row in ctx.dataset.outcomes_by_delivery.get(delivery.delivery_id, []):
        if row.event != ctx.request.success_event:
            continue
        kind = _outcome_kind(ctx, row)
        if row.reported_on > as_of:
            rejected.append({"report_id": row.report_id, "reason": f"reported {row.reported_on} after cutoff"})
        elif kind in INVALID_OUTCOME_KINDS and not (kind == "pending_review" and row.count is None):
            rejected.append({"report_id": row.report_id, "reason": f"not a qualifying count ({kind})"})
        else:
            valid.append((row, kind))
    if not valid:
        return OutcomeChoice(None, "unavailable", None, None, rejected)
    latest, _ = max(valid, key=lambda rk: (rk[0].reported_on, _KIND_PRIORITY.get(rk[1], 0)))
    for row, _kind in valid:
        if row is not latest:
            rejected.append({"report_id": row.report_id, "reason": f"superseded by {latest.report_id}"})
    if latest.count is None:
        return OutcomeChoice(None, "pending", latest.report_id, latest.settles_on, rejected)
    return OutcomeChoice(latest.count, "confirmed", latest.report_id, None, rejected)


def select_secondary(ctx: CaseContext, delivery: Delivery) -> SecondaryChoice:
    rows: list[SecondaryReport] = [
        r
        for r in ctx.dataset.secondary_by_delivery.get(delivery.delivery_id, [])
        if r.metric == ctx.request.secondary_metric and r.reported_on <= ctx.request.as_of
    ]
    if not rows:
        return SecondaryChoice(None, None, "unavailable", None, None, None)
    latest = max(rows, key=lambda r: r.reported_on)
    if latest.numerator is None:
        return SecondaryChoice(
            None, latest.denominator, "pending", latest.report_id, latest.settles_on, latest.window_days
        )
    if not latest.denominator:
        return SecondaryChoice(latest.numerator, latest.denominator, "unavailable", latest.report_id, None, None)
    return SecondaryChoice(
        latest.numerator, latest.denominator, "confirmed", latest.report_id, None, latest.window_days
    )


def meets_limit(numerator: int, denominator: int, operator: str, limit_pct: float) -> bool:
    """Inclusive comparison on exact counts (no rounding): num/den*100 <= limit (or >=)."""
    lhs, rhs = numerator * 100.0, limit_pct * denominator
    return lhs <= rhs + 1e-9 if operator == "<=" else lhs >= rhs - 1e-9


def signed_contribution(ctx: CaseContext, ad_id: str, scope_id: str) -> tuple[float, bool] | None:
    """(contribution per outcome, already net of incentive?) from the effective signed limit note, if any."""
    view = limit_view(ctx, scope_id, ad_id)
    if view.effective is None:
        return None
    term = ctx.contribution_terms.get(text_key(view.effective.reason))
    if term is None or term.contribution_per_outcome_usd is None or not term.applies_to_current_booking:
        return None
    return term.contribution_per_outcome_usd, term.basis == "after_incentive"


def unit_value_for(ctx: CaseContext, ad_id: str, scope_id: str) -> tuple[float | None, bool]:
    """Contribution per qualifying outcome and whether it is already net of the incentive.

    Precedence: signed limit-note terms, then terms stated in the request, then values the model supplied,
    then the request's outcome_value_usd column."""
    signed = signed_contribution(ctx, ad_id, scope_id)
    if signed is not None:
        return signed
    for source in (ctx.rules.unit_values, ctx.model_unit_values):
        for term in source:
            if term.ad_id == ad_id and (term.effective_on is None or term.effective_on <= ctx.request.as_of):
                return term.value_usd, False
    return ctx.request.outcome_value_usd, False


def offer_credit(ctx: CaseContext) -> float:
    if ctx.rules.offer_credit_per_outcome_usd is not None:
        return ctx.rules.offer_credit_per_outcome_usd
    return ctx.request.incentive_cost_usd or 0.0


def _primary_value(ctx: CaseContext, ad_id: str, scope_id: str, spend: float,
                   outcomes: int | None) -> tuple[float | None, str]:
    objective = ctx.request.objective
    if outcomes is None:
        return None, "USD" if objective != "max_confirmed_outcomes" else "count"
    if objective == "max_confirmed_outcomes":
        return float(outcomes), "count"
    if objective == "cost_per_outcome":
        return (round(spend / outcomes, 2) if outcomes > 0 else None), "USD"
    value, net_of_incentive = unit_value_for(ctx, ad_id, scope_id)
    if value is None:
        return None, "USD"
    credit = 0.0 if net_of_incentive else offer_credit(ctx)
    return round(outcomes * (value - credit) - spend, 2), "USD"


def _pool_status(statuses: list[Status]) -> Status:
    if all(s == "confirmed" for s in statuses):
        return "confirmed"
    return "pending" if "pending" in statuses else "unavailable"


def _latest(dates: list[date | None]) -> str | None:
    known = [d for d in dates if d is not None]
    return max(known).isoformat() if known else None


def pair_metrics(ctx: CaseContext, scope_id: str, ad_id: str) -> PairMetrics:
    deliveries = [d for d in ctx.dataset.deliveries_by_scope.get(scope_id, []) if d.ad_id == ad_id]
    outcomes = [select_outcome(ctx, d) for d in deliveries]
    secondaries = [select_secondary(ctx, d) for d in deliveries]
    spend = round(sum(d.spend_usd for d in deliveries), 2)
    primary_status = _pool_status([o.status for o in outcomes])
    count = sum(o.count or 0 for o in outcomes) if primary_status == "confirmed" else None
    sec_status = _pool_status([s.status for s in secondaries])
    num = sum(s.numerator or 0 for s in secondaries) if sec_status == "confirmed" else None
    den = sum(s.denominator or 0 for s in secondaries) if sec_status == "confirmed" else None
    req = ctx.request
    passes = meets_limit(num, den, req.secondary_operator, req.secondary_limit_pct) if num is not None and den else None
    settle_dates = [o.settles_on for o in outcomes] + [s.settles_on for s in secondaries]
    pending_settle = _latest(settle_dates)
    value, unit = _primary_value(ctx, ad_id, scope_id, spend, count)
    if primary_status == "confirmed" and value is None:
        primary_status = "unavailable"
    funnel: dict[str, int] = {}
    for d in deliveries:
        for row in ctx.dataset.outcomes_by_delivery.get(d.delivery_id, []):
            if row.stage == "funnel" and row.count is not None and row.reported_on <= req.as_of:
                funnel[row.event] = funnel.get(row.event, 0) + row.count
    return PairMetrics(
        ad_id=ad_id,
        scope_id=scope_id,
        delivery_ids=[d.delivery_id for d in deliveries],
        spend_usd=spend,
        impressions=sum(d.impressions for d in deliveries),
        clicks=sum(d.clicks for d in deliveries),
        outcomes=count,
        primary_status=primary_status,
        primary_value=value,
        primary_unit=unit,
        outcome_report_ids=[o.report_id for o in outcomes if o.report_id],
        outcome_settles_on=_latest([o.settles_on for o in outcomes]),
        secondary_numerator=num,
        secondary_denominator=den,
        secondary_rate_pct=round(100.0 * num / den, 2) if num is not None and den else None,
        secondary_status=sec_status,
        secondary_report_ids=[s.report_id for s in secondaries if s.report_id],
        secondary_settles_on=_latest([s.settles_on for s in secondaries]),
        meets_limit=passes,
        settles_after_deadline=pending_settle is not None and pending_settle > req.decision_deadline.isoformat(),
        funnel_counts=funnel,
        rejected_snapshots=[r for o in outcomes for r in o.rejected],
    )


def case_pairs(ctx: CaseContext, include_ineligible: bool = False) -> list[PairMetrics]:
    """Metrics for every (ad, scope) pair with a delivery in this case's scopes."""
    pairs: list[PairMetrics] = []
    for scope in ctx.scopes:
        if not include_ineligible and not scope.eligible:
            continue
        ad_ids = sorted({d.ad_id for d in ctx.dataset.deliveries_by_scope.get(scope.scope_id, [])})
        pairs.extend(pair_metrics(ctx, scope.scope_id, ad_id) for ad_id in ad_ids)
    return pairs
