"""Deterministic plan used when no model is available (or a model plan cannot be repaired).

It applies the same allocation policy as the agent, cites the records behind each figure, reports completed
comparisons with a template finding, and writes a template rationale. Rows are flagged llm_fallback=true.
"""

from __future__ import annotations

from agent.schemas import ComparisonEntry, PlanSubmission
from tools.allocation import AllocationResult, money, plan_allocation
from tools.citations import describe_primary, deterministic_refs
from tools.comparisons import case_comparison_ids, get_comparison
from tools.context import CaseContext
from tools.performance import PairMetrics, case_pairs


def _comparisons(ctx: CaseContext) -> list[ComparisonEntry]:
    entries = []
    for comparison_id in case_comparison_ids(ctx):
        data = get_comparison(ctx, comparison_id)
        if not data.get("available"):
            continue
        parts = []
        for arm in data["arms"]:
            sec = arm["secondary"]
            parts.append(f"{arm['arm_id']} ({', '.join(arm['ad_ids'])}): {arm['qualifying_outcomes']} outcomes on "
                         f"${arm['spend_usd']:g}, secondary {sec['rate_pct']}%")
        entries.append(ComparisonEntry(status="analyzed", comparison_id=comparison_id,
                                       arms=[a["arm_id"] for a in data["arms"]],
                                       varied=data["change_label"]["varied_elements"] or ["see comparison record"],
                                       held_fixed=["audience", "placement", "delivery dates", "arm spend"],
                                       finding="; ".join(parts) + "."))
    return entries


def _rationale(ctx: CaseContext, pairs: list[PairMetrics], allocation: AllocationResult) -> str:
    by_key = {(p.ad_id, p.scope_id): p for p in pairs}
    funded = [f"{a.ad_id} in {ctx.dataset.scopes[a.scope_id].region} (${money(a.amount_usd)}): "
              f"{describe_primary(ctx, by_key[(a.ad_id, a.scope_id)])}" for a in allocation.allocations
              if (a.ad_id, a.scope_id) in by_key]
    blocked = sorted({c.reason for c in allocation.candidates if not c.fundable})
    if ctx.request.budget_usd <= 0:
        return (f"The request has no budget to place, so nothing is booked today; {len(pairs)} eligible placements "
                f"were reviewed against the {ctx.request.secondary_metric} limit for future bookings.")
    text = ("Fund " + "; ".join(funded) + ". " if funded else "No placement can be funded today. ")
    text += f"All funded lines meet the {ctx.request.secondary_metric} limit. " if funded else ""
    if allocation.unallocated_usd > 0:
        text += f"${money(allocation.unallocated_usd)} stays unallocated"
        text += f" because other options are blocked ({'; '.join(blocked[:3])})." if blocked else "."
    return text.strip()


def fallback_plan(ctx: CaseContext) -> tuple[PlanSubmission, AllocationResult]:
    allocation = plan_allocation(ctx)
    pairs = case_pairs(ctx)
    plan = PlanSubmission(
        allocation_id=allocation.allocation_id,
        evidence_refs=deterministic_refs(ctx, allocation),
        comparisons=_comparisons(ctx),
        rationale=_rationale(ctx, pairs, allocation),
        what_would_change_plan="",
    )
    return plan, allocation
