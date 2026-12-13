"""Assemble one output.csv record from a validated plan and the deterministic tool results."""

from __future__ import annotations

from typing import Any

from agent.schemas import PlanSubmission
from tools.allocation import AllocationResult, money
from tools.citations import deterministic_refs, merge_refs
from tools.context import CaseContext
from tools.performance import PairMetrics, case_pairs


def _metric_row(ctx: CaseContext, pair: PairMetrics) -> dict[str, Any]:
    req = ctx.request
    return {
        "ad_variant_id": pair.ad_id,
        "scope": {"scope_id": pair.scope_id},
        "spend_usd": pair.spend_usd,
        "qualifying_outcomes": pair.outcomes,
        "primary": {"name": req.objective, "value": pair.primary_value, "unit": pair.primary_unit,
                    "status": pair.primary_status},
        "secondary": {"name": req.secondary_metric, "value": pair.secondary_rate_pct, "unit": "percent",
                      "status": pair.secondary_status, "operator": req.secondary_operator,
                      "limit": req.secondary_limit_pct, "meets_limit": pair.meets_limit},
    }


def _projected_rows(ctx: CaseContext, allocation: AllocationResult) -> list[dict[str, Any]]:
    """Fixed-quote bookings: report the quote's projected primary and secondary for each funded line."""
    req, rows = ctx.request, []
    for option in ctx.rules.fixed_booking_options:
        for line in option.lines:
            funded = next((a for a in allocation.allocations
                           if a.ad_id == line.ad_id and abs(a.amount_usd - line.spend_usd) < 0.01), None)
            if funded is None:
                continue
            num, den = line.projected_secondary_numerator, line.projected_secondary_denominator
            value = line.projected_outcomes if req.objective == "max_confirmed_outcomes" else (
                round(line.spend_usd / line.projected_outcomes, 2) if line.projected_outcomes else None)
            rows.append({
                "ad_variant_id": line.ad_id, "scope": {"scope_id": funded.scope_id},
                "spend_usd": line.spend_usd, "qualifying_outcomes": line.projected_outcomes,
                "primary": {"name": req.objective, "value": value,
                            "unit": "count" if req.objective == "max_confirmed_outcomes" else "USD",
                            "status": "projected"},
                "secondary": {"name": req.secondary_metric,
                              "value": round(100 * num / den, 2) if num is not None and den else None,
                              "unit": "percent", "status": "projected", "operator": req.secondary_operator,
                              "limit": req.secondary_limit_pct,
                              "meets_limit": None if num is None or not den else
                              (100 * num / den <= req.secondary_limit_pct if req.secondary_operator == "<="
                               else 100 * num / den >= req.secondary_limit_pct)},
            })
    return rows


def decision_metrics(ctx: CaseContext, allocation: AllocationResult) -> list[dict[str, Any]]:
    rows = [_metric_row(ctx, pair) for pair in case_pairs(ctx)]
    if allocation.mode == "fixed_quotes":
        rows += _projected_rows(ctx, allocation)
    return rows


def _comparison(ctx: CaseContext, entry: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": entry.status,
        "comparison_id": entry.comparison_id or None if entry.status == "analyzed" else None,
        "arms": entry.arms, "varied": entry.varied, "held_fixed": entry.held_fixed,
    }
    if entry.finding:
        out["finding"] = entry.finding
    if entry.decision_rule:
        out["decision_rule"] = entry.decision_rule
    test = ctx.price_tests.get(entry.price_test_id or "")
    if test and entry.status == "proposed":
        for key in ("estimated_cost_usd", "available_for_test_usd", "fits_budget", "fits_deadline"):
            if key in test:
                out[key] = test[key]
    return out


def build_row(ctx: CaseContext, plan: PlanSubmission, allocation: AllocationResult) -> dict[str, Any]:
    rationale = plan.rationale.strip()
    change = plan.what_would_change_plan.strip()
    if change and len((rationale + " " + change).split()) <= 80 and change.lower() not in rationale.lower():
        rationale = f"{rationale} {change}"
    return {
        "case_id": ctx.case_id,
        "allocations_json": [{"ad_variant_id": a.ad_id, "scope": {"scope_id": a.scope_id},
                              "allocation_usd": money(a.amount_usd)} for a in allocation.allocations],
        "unallocated_budget_usd": money(allocation.unallocated_usd),
        "decision_metrics_json": decision_metrics(ctx, allocation),
        "creative_recommendations_json": [
            {k: v for k, v in {**rec.model_dump(), "ad_variant_id": rec.ad_variant_id or None}.items()
             if v is not None or k == "ad_variant_id"}
            for rec in plan.creative_recommendations],
        "comparisons_json": [_comparison(ctx, c) for c in plan.comparisons],
        "evidence_refs_json": [r.model_dump() for r in merge_refs(plan.evidence_refs,
                                                                  deterministic_refs(ctx, allocation))],
        "rationale": rationale,
    }
