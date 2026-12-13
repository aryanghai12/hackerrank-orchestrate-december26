"""Constraint gate: deterministic checks on every plan before it can become an output row.

Hard violations block the plan (retry if a turn is left, otherwise deterministic repair). Soft violations are
recorded in the trace and counted by the evaluator.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from agent.schemas import PlanSubmission
from tools.allocation import AllocationResult
from tools.context import CaseContext
from tools.limits import limit_view
from tools.performance import pair_metrics
from tools.requirements import requirement_items

_EPS = 0.005


@dataclass
class Violation:
    code: str
    message: str
    hard: bool = True
    target: str | None = None


@dataclass
class GateResult:
    violations: list[Violation] = field(default_factory=list)

    @property
    def hard(self) -> list[Violation]:
        return [v for v in self.violations if v.hard]

    @property
    def passed(self) -> bool:
        return not self.hard


def check_allocation(ctx: CaseContext, allocation: AllocationResult) -> list[Violation]:
    """Independent re-check of the allocation (defence in depth; the tool should never fail it)."""
    out: list[Violation] = []
    req = ctx.request
    total = sum(a.amount_usd for a in allocation.allocations)
    if total > req.budget_usd + _EPS:
        out.append(Violation("budget_exceeded", f"allocations ${total:g} exceed budget ${req.budget_usd:g}"))
    if abs(allocation.unallocated_usd - (req.budget_usd - total)) > _EPS:
        out.append(Violation("unallocated_mismatch", "unallocated does not equal budget minus allocations"))
    per_scope: dict[str, float] = {}
    for line in allocation.allocations:
        scope = ctx.scope(line.scope_id)
        ad = ctx.dataset.ads.get(line.ad_id)
        if line.amount_usd < 0:
            out.append(Violation("negative_allocation", f"{line.ad_id}/{line.scope_id} is negative"))
        if scope is None or not scope.eligible:
            out.append(Violation("ineligible_scope", f"{line.scope_id} is not an eligible scope of this case"))
            continue
        if ad is None or ad.ad_source != "campaign":
            out.append(Violation("not_campaign_ad", f"{line.ad_id} is not a campaign ad"))
        per_scope[line.scope_id] = per_scope.get(line.scope_id, 0.0) + line.amount_usd
        view = limit_view(ctx, line.scope_id, line.ad_id)
        if view.cap_usd is not None and line.amount_usd > view.cap_usd + _EPS:
            out.append(Violation("ad_limit_exceeded", f"{line.ad_id}/{line.scope_id} above its ad limit"))
        if line.status != "projected":
            pair = pair_metrics(ctx, line.scope_id, line.ad_id)
            if pair.primary_status != "confirmed" or pair.meets_limit is not True:
                out.append(Violation("unsupported_funding",
                                     f"{line.ad_id}/{line.scope_id} lacks a confirmed result meeting the limit"))
    for scope_id, spent in per_scope.items():
        scope = ctx.scope(scope_id)
        if scope is not None and spent > scope.room_usd + _EPS:
            out.append(Violation("scope_cap_exceeded", f"{scope_id} allocations exceed its cap"))
    return out


def _check_exclusions(ctx: CaseContext, plan: PlanSubmission) -> list[Violation]:
    out = []
    for exc in plan.exclusions:
        missing = [e for e in exc.evidence_ids if e not in ctx.ledger]
        if not exc.evidence_ids or missing:
            out.append(Violation("exclusion_unsupported",
                                 f"exclusion {exc.ad_id}/{exc.scope_id} cites unretrieved evidence {missing}",
                                 target=f"{exc.ad_id}/{exc.scope_id}"))
        if exc.reason_code == "creative_requirement_unmet":
            # The requirement comes from a limit note or from the request itself (cite the case_id).
            has_limit = any(e in ctx.dataset.limits or e == ctx.case_id for e in exc.evidence_ids)
            has_creative = any(e in ctx.ledger and ctx.ledger.entries[e].tool == "inspect_creative"
                               for e in exc.evidence_ids)
            if not (has_limit and has_creative):
                out.append(Violation("exclusion_unsupported",
                                     f"creative exclusion {exc.ad_id}/{exc.scope_id} must cite the requirement's "
                                     "source (limit ID or case_id) and inspected creative evidence",
                                     target=f"{exc.ad_id}/{exc.scope_id}"))
    return out


def _check_requirements(ctx: CaseContext, plan: PlanSubmission) -> list[Violation]:
    decided = {(d.requirement_id, d.ad_id, d.scope_id) for d in plan.requirement_decisions}
    missing = [i for i in requirement_items(ctx) if (i.requirement_id, i.ad_id, i.scope_id) not in decided]
    return [Violation("requirement_undecided", f"no requirement_decisions entry for {i.requirement_id} / {i.ad_id} / "
                      f"{i.scope_id}", target=f"{i.ad_id}/{i.scope_id}") for i in missing]


def _check_citations(ctx: CaseContext, plan: PlanSubmission) -> list[Violation]:
    known = ctx.dataset.known_source_ids()
    out = []
    for ref in plan.evidence_refs:
        if ref.source_id not in known:
            out.append(Violation("unknown_citation", f"{ref.source_id} does not exist"))
        elif ref.source_id not in ctx.ledger:
            out.append(Violation("unretrieved_citation", f"{ref.source_id} was not returned by any tool"))
    if not plan.evidence_refs:
        out.append(Violation("no_citations", "the plan cites no evidence"))
    return out


def _check_comparisons(ctx: CaseContext, plan: PlanSubmission) -> list[Violation]:
    out = []
    for index, entry in enumerate(plan.comparisons):
        target = f"comparison:{index}"
        if entry.status == "analyzed":
            arms = ctx.dataset.arms_by_comparison.get(entry.comparison_id or "")
            if not arms or entry.comparison_id not in ctx.ledger:
                out.append(Violation("bad_comparison", f"analyzed comparison {entry.comparison_id} not retrieved",
                                     target=target))
                continue
            if set(entry.arms) - {a.arm_id for a in arms}:
                out.append(Violation("bad_comparison", f"{entry.comparison_id} arms must be its recorded arm IDs",
                                     target=target))
            label = ctx.labels.get(arms[0].changed_element, "ab_change")
            if label.single_element is False and len(entry.varied) == 1:
                out.append(Violation("element_overclaim",
                                     f"{entry.comparison_id} changed several elements; list them all in `varied` "
                                     "and do not credit one element", target=target))
        else:
            if entry.price_test_id and entry.price_test_id not in ctx.price_tests:
                out.append(Violation("bad_price_test", f"unknown price_test_id {entry.price_test_id}", target=target))
            if ctx.rules.test_pricing and ctx.rules.test_pricing.per_arm_media_usd and not entry.price_test_id:
                out.append(Violation("missing_price_test", "the request prices the test; call price_test and cite it",
                                     hard=False))
            if not entry.decision_rule:
                out.append(Violation("missing_decision_rule", "a proposed test needs a decision_rule", hard=False))
    return out


def _check_creative(ctx: CaseContext, plan: PlanSubmission) -> list[Violation]:
    case_ads = {d.ad_id for d in ctx.dataset.case_deliveries(ctx.case_id)}
    out = []
    for rec in plan.creative_recommendations:
        if rec.ad_variant_id and rec.ad_variant_id not in case_ads:
            out.append(Violation("bad_creative_ad", f"{rec.ad_variant_id} did not run in this case"))
        if rec.source_id and rec.source_id not in ctx.dataset.known_source_ids():
            out.append(Violation("unknown_citation", f"creative source {rec.source_id} does not exist"))
    return out


def _check_text(plan: PlanSubmission) -> list[Violation]:
    words = len(plan.rationale.split())
    if words < 8:
        return [Violation("rationale_too_short", "rationale must explain the decision")]
    if words > 90:
        return [Violation("rationale_too_long", f"rationale has {words} words (max 90)", hard=False)]
    return []


def validate_plan(ctx: CaseContext, plan: PlanSubmission, allocation: AllocationResult) -> GateResult:
    return GateResult(
        check_allocation(ctx, allocation)
        + _check_exclusions(ctx, plan)
        + _check_requirements(ctx, plan)
        + _check_citations(ctx, plan)
        + _check_comparisons(ctx, plan)
        + _check_creative(ctx, plan)
        + _check_text(plan)
    )


def repair_plan(ctx: CaseContext, plan: PlanSubmission) -> PlanSubmission:
    """Remove what cannot be supported; keep the rest of the model's narrative."""
    known = ctx.dataset.known_source_ids()
    bad_exclusions = {v.target for v in _check_exclusions(ctx, plan)}
    bad_comparisons = {v.target for v in _check_comparisons(ctx, plan) if v.hard}
    comparisons = [c for i, c in enumerate(plan.comparisons) if f"comparison:{i}" not in bad_comparisons]
    return plan.model_copy(update={
        "exclusions": [e for e in plan.exclusions if f"{e.ad_id}/{e.scope_id}" not in bad_exclusions],
        "evidence_refs": [r for r in plan.evidence_refs if r.source_id in known and r.source_id in ctx.ledger],
        "comparisons": comparisons,
        "creative_recommendations": [r for r in plan.creative_recommendations
                                     if not r.source_id or r.source_id in known],
    })
