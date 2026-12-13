"""Completed A/B comparisons and statistical comparison of any two (ad, scope) pairs."""

from __future__ import annotations

from typing import Any

from data_access.models import AbArm
from guardrails.sanitizer import wrap_untrusted
from tools.context import CaseContext
from tools.performance import pair_metrics, select_outcome, select_secondary
from tools.stats import compare_outcome_rates, newcombe_difference, prob_lowest_proportion, wilson_interval


def case_comparison_ids(ctx: CaseContext) -> list[str]:
    ids = {arm.comparison_id for d in ctx.dataset.case_deliveries(ctx.case_id)
           for arm in ctx.dataset.arms_by_delivery.get(d.delivery_id, [])}
    return sorted(ids)


def _arm_summary(ctx: CaseContext, arm_id: str, rows: list[AbArm]) -> dict[str, Any]:
    deliveries = [ctx.dataset.deliveries[r.delivery_id] for r in rows]
    outcomes = [select_outcome(ctx, d) for d in deliveries]
    secondaries = [select_secondary(ctx, d) for d in deliveries]
    settled = all(o.status == "confirmed" for o in outcomes)
    sec_settled = all(s.status == "confirmed" for s in secondaries)
    spend = round(sum(d.spend_usd for d in deliveries), 2)
    count = sum(o.count or 0 for o in outcomes) if settled else None
    num = sum(s.numerator or 0 for s in secondaries) if sec_settled else None
    den = sum(s.denominator or 0 for s in secondaries) if sec_settled else None
    ids = [o.report_id for o in outcomes if o.report_id] + [s.report_id for s in secondaries if s.report_id]
    ctx.ledger.add_many([*[d.delivery_id for d in deliveries], *ids], "get_comparison")
    first = rows[0]
    return {
        "arm_id": arm_id,
        "delivery_ids": [d.delivery_id for d in deliveries],
        "ad_ids": sorted({d.ad_id for d in deliveries}),
        "scope_ids": sorted({d.scope_id for d in deliveries}),
        "spend_usd": spend,
        "qualifying_outcomes": count,
        "primary_status": "confirmed" if settled else "pending",
        "cost_per_outcome_usd": round(spend / count, 2) if count else None,
        "secondary": {"numerator": num, "denominator": den,
                      "rate_pct": round(100 * num / den, 2) if num is not None and den else None,
                      "status": "confirmed" if sec_settled else "pending"},
        "report_ids": ids,
        "assignment_method": wrap_untrusted(first.assignment_method, f"{first.comparison_id}/{arm_id}"),
        "changed_element": wrap_untrusted(first.changed_element, f"{first.comparison_id}/{arm_id}"),
        "held_fixed": wrap_untrusted(first.held_fixed, f"{first.comparison_id}/{arm_id}"),
    }


def get_comparison(ctx: CaseContext, comparison_id: str) -> dict[str, Any]:
    rows = ctx.dataset.arms_by_comparison.get(comparison_id)
    if not rows:
        return {"error": f"unknown comparison_id {comparison_id}"}
    if min(r.reported_on for r in rows) > ctx.request.as_of:
        return {"comparison_id": comparison_id, "available": False, "reason": "reported after the cutoff"}
    ctx.ledger.add(comparison_id, "get_comparison")
    by_arm: dict[str, list[AbArm]] = {}
    for row in rows:
        by_arm.setdefault(row.arm_id, []).append(row)
    arms = [_arm_summary(ctx, arm_id, arm_rows) for arm_id, arm_rows in sorted(by_arm.items())]
    change = ctx.labels.get(rows[0].changed_element, "ab_change")
    return {
        "comparison_id": comparison_id,
        "available": True,
        "reported_on": max(r.reported_on for r in rows).isoformat(),
        "arms": arms,
        "change_label": {"varied_elements": change.varied_elements, "single_element": change.single_element,
                         "label_source": change.source},
        "statistics": _arm_statistics(arms, seed=7),
    }


def _arm_statistics(arms: list[dict[str, Any]], seed: int) -> dict[str, Any]:
    if len(arms) != 2:
        return {}
    a, b = arms
    stats: dict[str, Any] = {}
    if a["qualifying_outcomes"] is not None and b["qualifying_outcomes"] is not None:
        stats["outcomes_per_dollar"] = compare_outcome_rates(
            (a["qualifying_outcomes"], a["spend_usd"]), (b["qualifying_outcomes"], b["spend_usd"]), seed
        ).as_dict()
    sa, sb = a["secondary"], b["secondary"]
    if sa["numerator"] is not None and sb["numerator"] is not None and sa["denominator"] and sb["denominator"]:
        diff, low, high = newcombe_difference(sa["numerator"], sa["denominator"], sb["numerator"], sb["denominator"])
        stats["secondary_difference_pct_points"] = {
            "diff": round(100 * diff, 2), "ci_low": round(100 * low, 2), "ci_high": round(100 * high, 2),
            "prob_lower": prob_lowest_proportion(
                [(sa["numerator"], sa["denominator"]), (sb["numerator"], sb["denominator"])], seed=seed),
        }
    return stats


def compare_variants(ctx: CaseContext, first: dict[str, str], second: dict[str, str]) -> dict[str, Any]:
    """Statistical comparison of two (ad, scope) pairs on the primary and secondary metric."""
    m1 = pair_metrics(ctx, first["scope_id"], first["ad_id"])
    m2 = pair_metrics(ctx, second["scope_id"], second["ad_id"])
    for m in (m1, m2):
        ctx.ledger.add_many([*m.outcome_report_ids, *m.secondary_report_ids, *m.delivery_ids], "compare_variants")
    result: dict[str, Any] = {"first": first, "second": second}
    if m1.outcomes is not None and m2.outcomes is not None:
        result["outcomes_per_dollar"] = compare_outcome_rates(
            (m1.outcomes, m1.spend_usd), (m2.outcomes, m2.spend_usd), seed=7).as_dict()
    else:
        result["outcomes_per_dollar"] = {"verdict": "insufficient_data", "reason": "a primary result is not settled"}
    for name, m in (("first", m1), ("second", m2)):
        if m.secondary_numerator is not None and m.secondary_denominator:
            low, high = wilson_interval(m.secondary_numerator, m.secondary_denominator)
            result[f"{name}_secondary_wilson_pct"] = [round(100 * low, 2), round(100 * high, 2)]
    result["note"] = "Use these verdicts for comparison claims only; allocation follows plan_allocation."
    return result
