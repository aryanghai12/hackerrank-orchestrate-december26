"""Tool declarations exposed to the model and their dispatch to deterministic implementations."""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from datetime import date
from typing import Any

from pydantic import BaseModel

from agent.schemas import Exclusion, FixedOption, SharedCap, UnitValue
from guardrails.sanitizer import wrap_untrusted
from tools.allocation import plan_allocation
from tools.comparisons import compare_variants, get_comparison
from tools.context import CaseContext
from tools.creative import inspect_creative
from tools.limits import scope_limit_views
from tools.performance import case_pairs
from tools.references import check_reference
from tools.test_design import price_test

SUBMIT_PLAN = "submit_plan"

_PAIR = {"type": "object", "properties": {"ad_id": {"type": "string"}, "scope_id": {"type": "string"}},
         "required": ["ad_id", "scope_id"]}
_STR_LIST = {"type": "array", "items": {"type": "string"}}
_EXCLUSION_EVIDENCE = {"type": "array", "items": {"type": "string"}, "description": (
    "IDs that justify the exclusion. creative_requirement_unmet needs BOTH the requirement's source (its ad-limit "
    "ID, or the case_id if the question states it) AND the creative evidence (the ad ID or video-segment ID from "
    "inspect_creative / creative_for_requirements).")}

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "get_performance",
        "description": (
            "Settled performance per (ad, scope) at the cutoff, computed from raw counts: spend, qualifying "
            "outcomes, primary metric and status, secondary numerator/denominator/rate and whether it meets the "
            "limit, funnel counts (leading indicators only), and rejected snapshots with reasons (reported after "
            "cutoff, dashboards, planning decks, superseded). Call it in the first turn for every case. "
            "Set include_ineligible=true when the question cites results from a scope that cannot be booked."
        ),
        "parameters": {"type": "object", "properties": {
            "include_ineligible": {"type": "boolean"}, "scope_ids": _STR_LIST}},
    },
    {
        "name": "get_spend_limits",
        "description": (
            "Spend caps as known at the cutoff: each scope's cap and, per ad, the effective ad-specific limit "
            "(latest effective on or before as_of), superseded limits, and future windows that cannot be used "
            "today. Use it whenever you explain caps, binding constraints, or what would change the plan."
        ),
        "parameters": {"type": "object", "properties": {"scope_ids": _STR_LIST}},
    },
    {
        "name": "get_comparison",
        "description": (
            "A completed A/B comparison: arms, their deliveries, pooled spend, qualifying outcomes, secondary "
            "rates, what changed and what was held fixed, and statistics. Use it when comparisons_available is "
            "non-empty or the question mentions a test, lift, deck or credited edit. Do not use it to rank "
            "allocations."
        ),
        "parameters": {"type": "object", "properties": {"comparison_id": {"type": "string"}},
                       "required": ["comparison_id"]},
    },
    {
        "name": "compare_variants",
        "description": (
            "Statistical comparison of two (ad, scope) pairs: outcomes-per-dollar rate ratio with a 95% interval, "
            "probability of being best, Wilson intervals for the secondary rate, and a verdict "
            "(clear_winner, likely_winner, inconclusive, insufficient_data). Use it before claiming one variant "
            "beats another. Verdicts support claims only; they never change allocations."
        ),
        "parameters": {"type": "object", "properties": {"first": _PAIR, "second": _PAIR},
                       "required": ["first", "second"]},
    },
    {
        "name": "inspect_creative",
        "description": (
            "What viewers saw: ad copy, CTA, cached per-shot media description (framing, on-screen text, "
            "language, product visibility) filtered to the played window, and video segment engagement "
            "(CTA clicks per 100 playbacks, retention). Use it when a decision, requirement, test idea or "
            "creative recommendation depends on the creative. Timestamps are ms from the start of the original file."
        ),
        "parameters": {"type": "object", "properties": {
            "ad_id": {"type": "string"}, "window_start_ms": {"type": "integer"}, "window_end_ms": {"type": "integer"}},
            "required": ["ad_id"]},
    },
    {
        "name": "check_reference",
        "description": (
            "Checks whether a reference extract, past report or peer ad is a usable benchmark for this client: "
            "scope eligibility, peer status, whether it measures the client's qualifying outcome, and settlement. "
            "Use it when the question names a delivery, a past report, or a peer brand."
        ),
        "parameters": {"type": "object",
                       "properties": {"delivery_id": {"type": "string"}, "ad_id": {"type": "string"}}},
    },
    {
        "name": "plan_allocation",
        "description": (
            "Computes the rollout allocation deterministically: only eligible scopes with room, confirmed primary "
            "results and a met secondary limit; ranked on the client's objective; capped by scope cap, effective "
            "ad limit, shared caps and budget. Call it exactly once in the first turn. Pass exclusions only for "
            "judgement the data cannot encode (creative requirement unmet, copy naming another market, language "
            "mismatch, a request rule, a failed audit), each with the evidence IDs that justify it. Overrides "
            "replace the extracted request rules and must use numbers stated in the question."
        ),
        "parameters": {"type": "object", "properties": {
            "exclusions": {"type": "array", "items": {"type": "object", "properties": {
                "ad_id": {"type": "string"}, "scope_id": {"type": "string"},
                "reason_code": {"type": "string", "enum": ["creative_requirement_unmet", "language_mismatch",
                                                           "names_other_market", "request_rule", "audit_failure"]},
                "evidence_ids": _EXCLUSION_EVIDENCE, "note": {"type": "string"}},
                "required": ["ad_id", "scope_id", "reason_code", "evidence_ids", "note"]}},
            "min_confirmed_outcomes": {"type": "integer"},
            "unit_values": {"type": "array", "items": {"type": "object", "properties": {
                "ad_id": {"type": "string"}, "value_usd": {"type": "number"}, "effective_on": {"type": "string"}},
                "required": ["ad_id", "value_usd"]}},
            "shared_caps": {"type": "array", "items": {"type": "object", "properties": {
                "ad_ids": _STR_LIST, "cap_usd": {"type": "number"}, "effective_on": {"type": "string"}},
                "required": ["ad_ids", "cap_usd"]}},
        }},
    },
    {
        "name": "price_test",
        "description": (
            "Feasibility of a proposed A/B test: estimated cost (arms x per-arm media + one-time fees) against "
            "the budget left after the rollout from plan_allocation, whether it can read out by a deadline, and "
            "outcomes needed per arm. Use it whenever you propose a test and the request gives prices or a "
            "result date. Omit arguments to use the prices extracted from the request."
        ),
        "parameters": {"type": "object", "properties": {
            "per_arm_usd": {"type": "number"}, "arm_count": {"type": "integer"},
            "one_time_usd": {"type": "number"}, "slot_date": {"type": "string"},
            "readout_deadline": {"type": "string"}, "report_lag_days": {"type": "integer"}}},
    },
]

SUBMIT_PLAN_SPEC: dict[str, Any] = {
    "name": SUBMIT_PLAN,
    "description": (
        "Submit the final plan. Allocation amounts and decision metrics are filled in from allocation_id; do not "
        "restate them as data. Cite only evidence IDs that tools returned. Use completed comparisons with their "
        "real comparison and arm IDs; propose a test only when more evidence would change the decision."
    ),
    "parameters": {"type": "object", "properties": {
        "allocation_id": {"type": "string"},
        "exclusions": {"type": "array", "items": {"type": "object", "properties": {
            "ad_id": {"type": "string"}, "scope_id": {"type": "string"},
            "reason_code": {"type": "string", "enum": ["creative_requirement_unmet", "language_mismatch",
                                                       "names_other_market", "request_rule", "audit_failure"]},
            "evidence_ids": _EXCLUSION_EVIDENCE, "note": {"type": "string"}},
            "required": ["ad_id", "scope_id", "reason_code", "evidence_ids", "note"]}},
        "requirement_decisions": {"type": "array", "description": (
            "REQUIRED when the manifest lists requirement_checks: exactly one entry per listed (requirement_id, "
            "ad_id, scope_id). Compare the requirement with what viewers actually saw (served_window_frames, shots, "
            "copy) in creative_for_requirements. meets=false excludes that ad from that scope; the allocation is "
            "recomputed automatically."), "items": {"type": "object", "properties": {
                "requirement_id": {"type": "string"}, "ad_id": {"type": "string"}, "scope_id": {"type": "string"},
                "meets": {"type": "boolean"},
                "evidence_ids": {"type": "array", "items": {"type": "string"},
                                 "description": "the ad ID and/or video-segment IDs whose creative you checked"},
                "note": {"type": "string", "description": "what the creative shows versus what is required"}},
                "required": ["requirement_id", "ad_id", "scope_id", "meets", "evidence_ids", "note"]}},
        "creative_recommendations": {"type": "array", "items": {"type": "object", "properties": {
            "ad_variant_id": {"type": "string", "description": "Base ad, or empty for a brand-new creative."},
            "element": {"type": "string"}, "proposed_change": {"type": "string"},
            "reference": {"type": "string", "description": "Timestamp, image detail or exact copy line."},
            "reason": {"type": "string"}, "source_id": {"type": "string"}},
            "required": ["element", "proposed_change"]}},
        "comparisons": {"type": "array", "items": {"type": "object", "properties": {
            "status": {"type": "string", "enum": ["analyzed", "proposed"]},
            "comparison_id": {"type": "string", "description": "Recorded ID for analyzed; empty for proposed."},
            "arms": {"type": "array", "items": {"type": "string"},
                     "description": "analyzed: exactly the arm_id values from get_comparison (e.g. arm_01, arm_02); "
                                    "proposed: short arm names"},
            "varied": _STR_LIST, "held_fixed": _STR_LIST,
            "finding": {"type": "string"}, "decision_rule": {"type": "string"},
            "price_test_id": {"type": "string"}},
            "required": ["status", "arms", "varied", "held_fixed"]}},
        "evidence_refs": {"type": "array", "items": {"type": "object", "properties": {
            "source_id": {"type": "string"}, "detail": {"type": "string"}}, "required": ["source_id", "detail"]}},
        "rationale": {"type": "string", "description": "20-60 words: goal, budget, secondary limit, held-back money."},
        "what_would_change_plan": {"type": "string"},
    }, "required": ["allocation_id", "evidence_refs", "rationale"]},
}


def _jsonable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _jsonable(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if isinstance(value, date):
        return value.isoformat()
    return value


def _get_performance(ctx: CaseContext, args: dict[str, Any]) -> Any:
    wanted = set(args.get("scope_ids") or [])
    rows = []
    for pair in case_pairs(ctx, include_ineligible=bool(args.get("include_ineligible"))):
        if wanted and pair.scope_id not in wanted:
            continue
        scope = ctx.dataset.scopes[pair.scope_id]
        ids = [*pair.delivery_ids, *pair.outcome_report_ids, *pair.secondary_report_ids,
               *[r["report_id"] for r in pair.rejected_snapshots]]
        ctx.ledger.add_many([pair.scope_id, pair.ad_id, *ids], "get_performance")
        row = pair.as_dict()
        row.update({"scope_eligible": bool(scope.eligible), "region": scope.region,
                    "ctr_pct": round(100 * pair.clicks / pair.impressions, 2) if pair.impressions else None})
        rows.append(row)
    return {"pairs": rows, "secondary_rule": f"{ctx.request.secondary_operator} {ctx.request.secondary_limit_pct:g}%"}


def _get_spend_limits(ctx: CaseContext, args: dict[str, Any]) -> Any:
    wanted = set(args.get("scope_ids") or [])
    out = []
    for scope in ctx.scopes:
        if wanted and scope.scope_id not in wanted:
            continue
        ctx.ledger.add(scope.scope_id, "get_spend_limits")
        ads = []
        for view in scope_limit_views(ctx, scope.scope_id):
            ids = [lim.limit_id for lim in [view.effective, *view.superseded, *view.future] if lim]
            ctx.ledger.add_many(ids, "get_spend_limits")
            ads.append({
                "ad_id": view.ad_id,
                "effective": _limit_dict(ctx, view.effective),
                "superseded": [_limit_dict(ctx, lim) for lim in view.superseded],
                "future_windows": [_limit_dict(ctx, lim) for lim in view.future],
            })
        out.append({"scope_id": scope.scope_id, "eligible": bool(scope.eligible),
                    "scope_cap_usd": scope.cap_label, "ad_limits": ads})
    return {"scopes": out}


def _limit_dict(ctx: CaseContext, lim: Any) -> dict[str, Any] | None:
    if lim is None:
        return None
    label = ctx.labels.get(lim.reason, "limit_reason")
    return {"limit_id": lim.limit_id, "max_spend_usd": lim.max_spend_usd,
            "remaining_capacity_units": lim.remaining_capacity, "effective_on": lim.effective_on.isoformat(),
            "reported_on": lim.reported_on.isoformat(), "kind": label.kind,
            "reason": wrap_untrusted(lim.reason, lim.limit_id)}


def _plan_allocation(ctx: CaseContext, args: dict[str, Any]) -> Any:
    if args.get("unit_values"):
        ctx.model_unit_values = [UnitValue(**u) for u in args["unit_values"]]
    shared = [SharedCap(**c) for c in args["shared_caps"]] if args.get("shared_caps") else None
    fixed = [FixedOption(**o) for o in args["fixed_booking_options"]] if args.get("fixed_booking_options") else None
    result = plan_allocation(
        ctx,
        exclusions=[Exclusion(**e) for e in args.get("exclusions") or []],
        min_outcomes=args.get("min_confirmed_outcomes"),
        fixed_options=fixed,
        shared_caps=shared,
    )
    ctx.ledger.add_many([c.ad_limit_id for c in result.candidates if c.ad_limit_id], "plan_allocation")
    return result


_DISPATCH: dict[str, Callable[[CaseContext, dict[str, Any]], Any]] = {
    "get_performance": _get_performance,
    "get_spend_limits": _get_spend_limits,
    "get_comparison": lambda ctx, a: get_comparison(ctx, a["comparison_id"]),
    "compare_variants": lambda ctx, a: compare_variants(ctx, a["first"], a["second"]),
    "inspect_creative": lambda ctx, a: inspect_creative(ctx, a["ad_id"], a.get("window_start_ms"),
                                                        a.get("window_end_ms")),
    "check_reference": lambda ctx, a: check_reference(ctx, a.get("delivery_id"), a.get("ad_id")),
    "plan_allocation": _plan_allocation,
    "price_test": lambda ctx, a: price_test(ctx, **{k: v for k, v in a.items() if v is not None}),
}
# Tools whose inputs depend on other tools' outputs run last, in this order.
_RUN_LAST = ("plan_allocation", "price_test")


def execution_order(calls: list[dict[str, Any]]) -> list[int]:
    """Indices of tool calls in execution order: independent tools first, then allocation, then test pricing."""
    rank = {name: i + 1 for i, name in enumerate(_RUN_LAST)}
    return sorted(range(len(calls)), key=lambda i: (rank.get(calls[i]["name"], 0), i))


def run_tool(ctx: CaseContext, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute one tool call; errors become tool results so the model can see them."""
    handler = _DISPATCH.get(name)
    if handler is None:
        return {"error": f"unknown tool {name}"}
    before = set(ctx.ledger.entries)
    try:
        result = _jsonable(handler(ctx, args or {}))
    except (KeyError, TypeError, ValueError) as exc:
        return {"error": f"{type(exc).__name__}: {exc}"}
    return {"evidence_ids": sorted(set(ctx.ledger.entries) - before), "result": result}


def dumps(value: Any) -> str:
    return json.dumps(_jsonable(value), ensure_ascii=False, separators=(",", ":"))
