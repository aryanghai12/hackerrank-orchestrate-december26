"""Deterministic per-case checks over a run's traces and rows: evidence coverage, numeric claim support, and
constraint compliance (recomputed independently from the dataset, not from the agent's own outputs)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

from tools.case_overview import build_manifest
from tools.comparisons import case_comparison_ids
from tools.context import CaseContext
from tools.limits import scope_limit_views
from tools.performance import case_pairs, meets_limit

_NUMBER = re.compile(r"(?<![\w.-])\$?(\d[\d,]*(?:\.\d+)?)\s*(%|pp| points| percentage points)?")
_SKIP = re.compile(r"\b(?:ad|scope|delivery|case|arm|campaign)_\d+\b|\b(?:outcome|secondary)-report_\d+\b"
                   r"|\b(?:ab-test|ad-limit|video-segment)_\d+\b|\b20\d\d-\d\d-\d\d\b|\b\d{1,2}:\d\d(?:[.:]\d+)?\b")


@dataclass
class CaseCheck:
    case_id: str
    required_tools: list[str]
    called_tools: list[str]
    coverage: float
    numbers_checked: int
    numbers_supported: int
    unsupported_numbers: list[str]
    compliance_violations: list[str]
    notes: list[str] = field(default_factory=list)

    @property
    def claim_support(self) -> float:
        return self.numbers_supported / self.numbers_checked if self.numbers_checked else 1.0


def required_tools(ctx: CaseContext) -> list[str]:
    """Tools a careful analyst must use for this case, derived from what evidence exists."""
    tools = ["get_performance", "plan_allocation"]
    if any(scope_limit_views(ctx, s.scope_id) for s in ctx.scopes if s.eligible):
        tools.append("get_spend_limits")
    if case_comparison_ids(ctx):
        tools.append("get_comparison")
    manifest = build_manifest(ctx)
    segments = manifest["video_segment_reports_for_deliveries"]
    if segments and not manifest["creative_for_requirements"]:
        tools.append("inspect_creative")
    if ctx.rules.reference_delivery_ids:
        tools.append("check_reference")
    test_notes = [n for n in manifest["test_pricing_notes"]
                  if ctx.labels.get(ctx.dataset.limits[n["limit_id"]].reason, "limit_reason").kind == "pricing_note"]
    if test_notes or (ctx.rules.test_pricing and ctx.rules.test_pricing.per_arm_media_usd):
        tools.append("price_test")
    return tools


def fact_values(ctx: CaseContext, row: dict[str, Any]) -> list[float]:
    """Every number a correct explanation could state, computed from raw records."""
    req = ctx.request
    facts = [req.budget_usd, req.secondary_limit_pct, float(row["unallocated_budget_usd"])]
    facts += [float(a["allocation_usd"]) for a in row["allocations_json"]]
    total = sum(float(a["allocation_usd"]) for a in row["allocations_json"])
    facts.append(total)
    for scope in ctx.scopes:
        if scope.max_spend_usd is not None:
            facts.append(scope.max_spend_usd)
        for view in scope_limit_views(ctx, scope.scope_id):
            facts += [lim.max_spend_usd or 0.0 for lim in [view.effective, *view.superseded, *view.future] if lim]
    amounts = [req.budget_usd, *(float(a["allocation_usd"]) for a in row["allocations_json"])]
    amounts += [lim.max_spend_usd or 0.0 for lim in ctx.dataset.limits.values()
                if lim.scope_id in {s.scope_id for s in ctx.scopes}]
    for pair in case_pairs(ctx, include_ineligible=True):
        facts += [pair.spend_usd, float(pair.impressions), float(pair.clicks), *map(float, pair.funnel_counts.values())]
        if pair.outcomes and pair.spend_usd:  # projections of a booking amount at the historical rate
            rate = pair.outcomes / pair.spend_usd
            facts += [v for amount in amounts for v in (amount * rate, float(math.floor(amount * rate)))]
        if pair.outcomes is not None:
            facts += [float(pair.outcomes)]
            if pair.spend_usd:
                facts += [pair.spend_usd / pair.outcomes if pair.outcomes else 0.0,
                          100 * pair.outcomes / pair.spend_usd]
            for count in pair.funnel_counts.values():
                if count:
                    facts.append(100 * pair.outcomes / count)
        if pair.primary_value is not None:
            facts.append(pair.primary_value)
            if pair.spend_usd:
                facts.append(pair.primary_value / pair.spend_usd)
        if pair.secondary_numerator is not None and pair.secondary_denominator:
            num, den = pair.secondary_numerator, pair.secondary_denominator
            rate = 100 * num / den
            facts += [float(num), float(den), rate, abs(req.secondary_limit_pct - rate), 100 - rate,
                      100 * (num + 1) / den, 100 * (num - 1) / den if num else 0.0, 100 * (den - num) / den,
                      100 * (den - num - 1) / den, float(den - num)]
    for test in ctx.price_tests.values():
        facts += [float(v) for k, v in test.items() if isinstance(v, int | float) and not isinstance(v, bool)]
    for delivery in ctx.dataset.case_deliveries(ctx.case_id):
        for seg in ctx.dataset.segments_by_delivery.get(delivery.delivery_id, []):
            facts += [seg.segment_start_ms / 1000, seg.segment_end_ms / 1000, float(seg.playbacks_at_start),
                      float(seg.playbacks_at_end), float(seg.cta_clicks or 0)]
            if seg.playbacks_at_start:
                facts.append(100 * (seg.cta_clicks or 0) / seg.playbacks_at_start)
    return facts


def _supported(value: float, facts: list[float]) -> bool:
    return any(abs(value - f) <= max(0.011, 0.006 * abs(f)) or round(f) == value for f in facts)


def numeric_claims(texts: list[str]) -> list[float]:
    values = []
    for text in texts:
        cleaned = _SKIP.sub(" ", text)
        values += [float(m.group(1).replace(",", "")) for m in _NUMBER.finditer(cleaned)]
    return values


def compliance(ctx: CaseContext, row: dict[str, Any]) -> list[str]:
    """Independent constraint check of the final row."""
    req, out = ctx.request, []
    total = sum(float(a["allocation_usd"]) for a in row["allocations_json"])
    if total > req.budget_usd + 0.005:
        out.append("budget exceeded")
    if abs(req.budget_usd - total - float(row["unallocated_budget_usd"])) > 0.005:
        out.append("unallocated does not reconcile")
    pairs = {(p.ad_id, p.scope_id): p for p in case_pairs(ctx)}
    per_scope: dict[str, float] = {}
    projected = any(m["primary"]["status"] == "projected" for m in row["decision_metrics_json"])
    for alloc in row["allocations_json"]:
        key = (alloc["ad_variant_id"], alloc["scope"]["scope_id"])
        scope = ctx.scope(key[1])
        if scope is None or not scope.eligible:
            out.append(f"{key} not an eligible scope of this request")
            continue
        per_scope[key[1]] = per_scope.get(key[1], 0.0) + float(alloc["allocation_usd"])
        pair = pairs.get(key)
        if not projected and (pair is None or pair.primary_status != "confirmed" or pair.meets_limit is not True):
            out.append(f"{key} funded without a confirmed result meeting the limit")
        if pair is not None and pair.secondary_numerator is not None and pair.secondary_denominator and \
                not meets_limit(pair.secondary_numerator, pair.secondary_denominator, req.secondary_operator,
                                req.secondary_limit_pct):
            out.append(f"{key} breaches the secondary limit")
        amount = float(alloc["allocation_usd"])
        for view in scope_limit_views(ctx, key[1]):
            if view.ad_id == key[0] and view.cap_usd is not None and amount > view.cap_usd + 0.005:
                out.append(f"{key} exceeds ad limit")
    for scope_id, spent in per_scope.items():
        scope = ctx.scope(scope_id)
        if scope is not None and spent > scope.room_usd + 0.005:
            out.append(f"{scope_id} exceeds its scope cap")
    return out


def check_case(ctx: CaseContext, row: dict[str, Any], trace: dict[str, Any]) -> CaseCheck:
    needed = required_tools(ctx)
    called = sorted({c["name"] for t in trace.get("turns", []) for c in t.get("tool_calls", [])})
    if trace.get("flags", {}).get("llm_fallback"):
        called = sorted(set(called) | {"get_performance", "plan_allocation", "get_spend_limits", "get_comparison"})
    covered = [t for t in needed if t in called]
    texts = [row["rationale"]] + [c.get("finding") or "" for c in row["comparisons_json"]] + [
        c.get("decision_rule") or "" for c in row["comparisons_json"]]
    facts = fact_values(ctx, row)
    claims = numeric_claims(texts)
    unsupported = [f"{v:g}" for v in claims if not _supported(v, facts)]
    return CaseCheck(ctx.case_id, needed, called, len(covered) / len(needed), len(claims),
                     len(claims) - len(unsupported), unsupported, compliance(ctx, row))
