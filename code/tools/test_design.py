"""Feasibility of a proposed A/B test: cost against the post-rollout balance, timing against a deadline."""

from __future__ import annotations

import statistics
from datetime import date, timedelta
from typing import Any

from tools.context import CaseContext
from tools.grounding import date_in_text, numbers_in
from tools.stats import outcomes_needed_per_arm


def typical_report_lag_days(ctx: CaseContext) -> int:
    """Median days from delivery to the last settled report for this case's deliveries (outcome or secondary)."""
    lags = []
    for delivery in ctx.dataset.case_deliveries(ctx.case_id):
        dates = [r.reported_on for r in ctx.dataset.outcomes_by_delivery.get(delivery.delivery_id, [])
                 if r.count is not None]
        dates += [r.reported_on for r in ctx.dataset.secondary_by_delivery.get(delivery.delivery_id, [])
                  if r.numerator is not None]
        if dates:
            lags.append((max(dates) - delivery.delivery_date).days)
    return int(statistics.median(lags)) if lags else 7


def _stated_terms(ctx: CaseContext) -> tuple[set[float], str]:
    """Numbers and text the client actually stated: the question plus visible limit notes for this case."""
    notes = [lim.reason for scope in ctx.scopes for lim in ctx.dataset.limits_by_scope.get(scope.scope_id, [])
             if lim.reported_on <= ctx.request.as_of]
    text = " ".join([ctx.request.question, *notes])
    return numbers_in(text), text


def price_test(
    ctx: CaseContext,
    per_arm_usd: float | None = None,
    arm_count: int = 2,
    one_time_usd: float | None = None,
    available_usd: float | None = None,
    slot_date: str | None = None,
    readout_deadline: str | None = None,
    report_lag_days: int | None = None,
    target_relative_lift: float = 0.25,
) -> dict[str, Any]:
    numbers, stated = _stated_terms(ctx)
    unstated = [f"{name}={value:g}" for name, value in (("per_arm_usd", per_arm_usd), ("one_time_usd", one_time_usd))
                if value is not None and float(value) not in numbers]
    unstated += [f"{name}={value}" for name, value in (("slot_date", slot_date), ("readout_deadline", readout_deadline))
                 if value is not None and not date_in_text(date.fromisoformat(value), stated)]
    if unstated:
        return {"error": f"{', '.join(unstated)} not stated in the request or a signed note; omit prices/dates the "
                         "client did not give (a proposed test without prices needs no price_test)"}
    pricing = ctx.rules.test_pricing
    per_arm = per_arm_usd if per_arm_usd is not None else (pricing.per_arm_media_usd if pricing else None)
    fees = one_time_usd if one_time_usd is not None else (pricing.one_time_fees_usd if pricing else 0.0)
    if available_usd is None and ctx.allocations:
        available_usd = list(ctx.allocations.values())[-1].unallocated_usd
    result: dict[str, Any] = {
        "price_test_id": f"test-{len(ctx.price_tests) + 1}",
        "outcomes_needed_per_arm_for_lift": {
            "relative_lift": target_relative_lift,
            "outcomes_per_arm": outcomes_needed_per_arm(target_relative_lift),
        },
    }
    if per_arm is not None:
        cost = round(per_arm * arm_count + (fees or 0.0), 2)
        result.update({"estimated_cost_usd": cost, "available_for_test_usd": available_usd})
        if available_usd is not None:
            result["fits_budget"] = cost <= available_usd + 1e-9
    deadline = readout_deadline or (pricing.readout_deadline.isoformat()
                                    if pricing and pricing.readout_deadline else None)
    start = slot_date or (pricing.slot_date.isoformat() if pricing and pricing.slot_date else None)
    if deadline:
        lag = report_lag_days if report_lag_days is not None else typical_report_lag_days(ctx)
        start_day = date.fromisoformat(start) if start else ctx.request.decision_deadline
        ready = start_day + timedelta(days=lag)
        result.update({"result_ready_on": ready.isoformat(), "report_lag_days": lag,
                       "readout_deadline": deadline, "fits_deadline": ready <= date.fromisoformat(deadline)})
    ctx.price_tests[result["price_test_id"]] = result
    return result
