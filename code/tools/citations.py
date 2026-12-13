"""Deterministic citations for the records behind every decision-metric row and binding limit."""

from __future__ import annotations

from agent.schemas import EvidenceRef
from tools.allocation import AllocationResult
from tools.context import CaseContext
from tools.performance import PairMetrics, case_pairs


def describe_primary(ctx: CaseContext, pair: PairMetrics) -> str:
    if pair.primary_value is None:
        status = pair.primary_status
        return f"qualifying result {status}" + (f" until {pair.outcome_settles_on}" if pair.outcome_settles_on else "")
    if ctx.request.objective == "cost_per_outcome":
        return f"${pair.primary_value:.2f} per qualifying outcome ({pair.outcomes} on ${pair.spend_usd:g})"
    if ctx.request.objective == "net_value":
        return f"${pair.primary_value:,.0f} net contribution on ${pair.spend_usd:g}"
    return f"{pair.outcomes} qualifying outcomes on ${pair.spend_usd:g}"


def _secondary(ctx: CaseContext, pair: PairMetrics) -> str:
    metric = ctx.request.secondary_metric.replace("_", " ")
    if pair.secondary_rate_pct is None:
        return f"{metric} {pair.secondary_status}" + (
            f", expected {pair.secondary_settles_on}" if pair.secondary_settles_on else "")
    verdict = "meets" if pair.meets_limit else "misses"
    return (f"{metric} {pair.secondary_numerator} of {pair.secondary_denominator} = {pair.secondary_rate_pct}%, "
            f"{verdict} the {ctx.request.secondary_operator} {ctx.request.secondary_limit_pct:g}% limit")


def deterministic_refs(ctx: CaseContext, allocation: AllocationResult) -> list[EvidenceRef]:
    req = ctx.request
    refs = [EvidenceRef(source_id=ctx.case_id, detail=f"Budget ${req.budget_usd:g}; objective {req.objective}; "
                        f"{req.secondary_metric} {req.secondary_operator} {req.secondary_limit_pct:g}%; "
                        f"evidence cutoff {req.as_of}.")]
    for scope in ctx.scopes:
        if not scope.eligible:
            continue
        cap = "no scope-level cap" if scope.max_spend_usd is None else f"spend cap ${scope.max_spend_usd:g}"
        refs.append(EvidenceRef(source_id=scope.scope_id, detail=f"Eligible placement in {scope.region}; {cap}."))
    for pair in case_pairs(ctx):
        region = ctx.dataset.scopes[pair.scope_id].region
        for rid in pair.outcome_report_ids:
            refs.append(EvidenceRef(source_id=rid, detail=f"{pair.ad_id} in {region}: {describe_primary(ctx, pair)}."))
        for rid in pair.secondary_report_ids:
            refs.append(EvidenceRef(source_id=rid, detail=f"{pair.ad_id} in {region}: {_secondary(ctx, pair)}."))
    funded = {(a.ad_id, a.scope_id) for a in allocation.allocations}
    for pair in case_pairs(ctx):
        if (pair.ad_id, pair.scope_id) not in funded:
            continue
        for delivery_id in pair.delivery_ids:
            d = ctx.dataset.deliveries[delivery_id]
            region = ctx.dataset.scopes[d.scope_id].region
            refs.append(EvidenceRef(source_id=delivery_id, detail=(
                f"{d.ad_id} ran in {region} on {d.delivery_date:%b %d}: ${d.spend_usd:g} spent, "
                f"{d.impressions:,} impressions, {d.clicks:,} clicks.")))
    for cand in allocation.candidates:
        if cand.ad_limit_id:
            detail = f"{cand.ad_id} in {cand.scope_id} limited to ${cand.ad_limit_usd:g} at cutoff."
            refs.append(EvidenceRef(source_id=cand.ad_limit_id, detail=detail))
    for ref in refs:
        ctx.ledger.add(ref.source_id, "citations")
    return refs


def merge_refs(model_refs: list[EvidenceRef], computed: list[EvidenceRef]) -> list[EvidenceRef]:
    """Model citations first (they carry the reasoning), then any computed record not already cited."""
    seen = {r.source_id for r in model_refs}
    return [*model_refs, *[r for r in computed if r.source_id not in seen]]
