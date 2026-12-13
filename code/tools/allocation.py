"""Deterministic budget allocation. The model supplies judgement as parameters (exclusions with evidence,
request rules); this module alone produces dollar amounts.

Policy (general marketing rules, validated on the worked samples):
- fund only campaign ads in this case's eligible scopes with spend room;
- the primary result must be confirmed and positive, the secondary limit met on settled counts (inclusive);
- rank on the client's objective, never on clicks: cost per outcome (lower), net contribution per dollar
  (higher), confirmed outcomes per dollar (higher);
- each pair takes min(remaining scope room, effective ad limit, shared caps, remaining budget);
- fixed booking quotes, when the request offers them, are chosen as a whole by exhaustive search.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import asdict, dataclass, field
from typing import Any

from agent.schemas import Exclusion, FixedOption, SharedCap
from tools.booking_constraints import single_complete_booking
from tools.context import CaseContext
from tools.limits import limit_view
from tools.performance import PairMetrics, case_pairs, meets_limit, offer_credit, unit_value_for

_EPS = 1e-9


@dataclass
class Candidate:
    ad_id: str
    scope_id: str
    fundable: bool
    reason: str
    rank_value: float | None
    ad_limit_usd: float | None
    ad_limit_id: str | None


@dataclass
class AllocationLine:
    ad_id: str
    scope_id: str
    amount_usd: float
    binding: str
    status: str = "confirmed"


@dataclass
class AllocationResult:
    allocation_id: str
    mode: str
    allocations: list[AllocationLine]
    unallocated_usd: float
    candidates: list[Candidate]
    params: dict[str, Any]
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def money(value: float) -> float | int:
    rounded = round(value + _EPS, 2)
    return int(rounded) if abs(rounded - round(rounded)) < _EPS else rounded


def rank_value(objective: str, pair: PairMetrics) -> float | None:
    """Higher is better for every objective."""
    if pair.primary_value is None or not pair.outcomes:
        return None
    if objective == "cost_per_outcome":
        return -pair.spend_usd / pair.outcomes
    if objective == "net_value":
        return pair.primary_value / pair.spend_usd if pair.spend_usd else None
    return pair.outcomes / pair.spend_usd if pair.spend_usd else None


def _ineligibility(ctx: CaseContext, pair: PairMetrics, excluded: dict[tuple[str, str], str],
                   min_outcomes: int | None) -> str | None:
    scope = ctx.scope(pair.scope_id)
    ad = ctx.dataset.ads.get(pair.ad_id)
    checks = [
        (scope is None or not scope.eligible, "scope not eligible for this request"),
        (scope is not None and scope.room_usd <= 0, "scope has no spend room"),
        (ad is None or ad.ad_source != "campaign", "peer ad, benchmark only"),
        ((pair.ad_id, pair.scope_id) in excluded, f"excluded: {excluded.get((pair.ad_id, pair.scope_id))}"),
        (pair.primary_status == "pending", "primary result pending at cutoff"),
        (pair.outcomes == 0, "zero confirmed outcomes"),
        (pair.primary_status != "confirmed" or not pair.outcomes, "no qualifying primary result at cutoff"),
        (pair.secondary_status == "pending", "secondary metric pending at cutoff"),
        (pair.secondary_status != "confirmed", "secondary metric unavailable at cutoff"),
        (pair.meets_limit is False, "fails the secondary limit"),
        (min_outcomes is not None and (pair.outcomes or 0) < min_outcomes,
         f"fewer than {min_outcomes} confirmed outcomes"),
        (ctx.request.objective == "net_value" and (pair.primary_value or 0) <= 0, "non-positive net contribution"),
    ]
    return next((reason for failed, reason in checks if failed), None)


def _candidates(ctx: CaseContext, exclusions: list[Exclusion], min_outcomes: int | None) -> list[Candidate]:
    excluded: dict[tuple[str, str], str] = {(e.ad_id, e.scope_id): e.reason_code for e in exclusions}
    out = []
    for pair in case_pairs(ctx):
        view = limit_view(ctx, pair.scope_id, pair.ad_id)
        reason = _ineligibility(ctx, pair, excluded, min_outcomes)
        if reason is None and view.cap_usd is not None and view.cap_usd <= 0:
            reason = f"ad limit {view.effective.limit_id if view.effective else ''} is $0"
        out.append(
            Candidate(
                ad_id=pair.ad_id,
                scope_id=pair.scope_id,
                fundable=reason is None,
                reason=reason or "fundable",
                rank_value=rank_value(ctx.request.objective, pair),
                ad_limit_usd=view.cap_usd,
                ad_limit_id=view.effective.limit_id if view.effective else None,
            )
        )
    return out


def _active_shared_caps(ctx: CaseContext, shared_caps: list[SharedCap]) -> list[SharedCap]:
    """Per ad set, the latest shared cap effective by the cutoff."""
    latest: dict[frozenset[str], SharedCap] = {}
    for cap in shared_caps:
        if cap.effective_on is not None and cap.effective_on > ctx.request.as_of:
            continue
        key = frozenset(cap.ad_ids)
        current = latest.get(key)
        if current is None or (cap.effective_on or ctx.request.as_of) >= (current.effective_on or ctx.request.as_of):
            latest[key] = cap
    return list(latest.values())


def _greedy(ctx: CaseContext, candidates: list[Candidate], shared_caps: list[SharedCap]) -> list[AllocationLine]:
    budget_left = ctx.request.budget_usd
    room = {s.scope_id: s.room_usd for s in ctx.scopes}
    shared_left = [(set(c.ad_ids), c.cap_usd) for c in shared_caps]
    lines: list[AllocationLine] = []
    ranked = sorted((c for c in candidates if c.fundable), key=lambda c: (-(c.rank_value or 0), c.ad_id, c.scope_id))
    for cand in ranked:
        limits = {"budget": budget_left, "scope cap": room[cand.scope_id]}
        if cand.ad_limit_usd is not None:
            limits[f"ad limit {cand.ad_limit_id}"] = cand.ad_limit_usd
        for i, (ads, left) in enumerate(shared_left):
            if cand.ad_id in ads:
                limits[f"shared cap #{i + 1}"] = left
        binding, amount = min(limits.items(), key=lambda kv: kv[1])
        if amount <= _EPS:
            continue
        lines.append(AllocationLine(cand.ad_id, cand.scope_id, float(money(amount)), binding))
        budget_left -= amount
        room[cand.scope_id] -= amount
        shared_left = [(ads, left - amount if cand.ad_id in ads else left) for ads, left in shared_left]
    return lines


def _resolve_market(ctx: CaseContext, market: str) -> str | None:
    wanted = market.lower().strip()
    for scope in ctx.scopes:
        region = (scope.region or scope.country or "").lower()
        if scope.eligible and region and (region in wanted or wanted in region):
            return scope.scope_id
    return None


def _fixed_option_lines(ctx: CaseContext, option: FixedOption) -> tuple[list[AllocationLine], str | None]:
    lines = []
    req = ctx.request
    for line in option.lines:
        scope_id = _resolve_market(ctx, line.market)
        if scope_id is None:
            return [], f"{option.name}: market '{line.market}' is not an eligible scope"
        scope = ctx.scope(scope_id)
        view = limit_view(ctx, scope_id, line.ad_id)
        cap = min(scope.room_usd if scope else 0.0, view.cap_usd if view.cap_usd is not None else float("inf"))
        if line.spend_usd > cap + _EPS:
            return [], f"{option.name}: ${line.spend_usd:g} exceeds the ${cap:g} cap for {line.ad_id} in {scope_id}"
        num, den = line.projected_secondary_numerator, line.projected_secondary_denominator
        if num is not None and den and not meets_limit(int(num), int(den), req.secondary_operator,
                                                       req.secondary_limit_pct):
            return [], f"{option.name}: projected secondary {num:g}/{den:g} fails the limit"
        lines.append(AllocationLine(line.ad_id, scope_id, float(money(line.spend_usd)), "fixed quote", "projected"))
    return lines, None


def _best_fixed_bundle(ctx: CaseContext, options: list[FixedOption]) -> tuple[list[AllocationLine], list[str]]:
    notes, feasible = [], []
    for option in options:
        lines, problem = _fixed_option_lines(ctx, option)
        if problem:
            notes.append(problem)
        else:
            feasible.append((option, lines))
    best: tuple[float, float, list[AllocationLine], list[str]] = (0.0, 0.0, [], [])
    for size in range(1, len(feasible) + 1):
        for combo in itertools.combinations(feasible, size):
            lines = [ln for _, opt_lines in combo for ln in opt_lines]
            keys = [(ln.ad_id, ln.scope_id) for ln in lines]
            spend = sum(ln.amount_usd for ln in lines)
            if len(keys) != len(set(keys)) or spend > ctx.request.budget_usd + _EPS:
                continue
            outcomes = sum(fl.projected_outcomes for opt, _ in combo for fl in opt.lines)
            if (outcomes, -spend) > (best[0], -best[1]):
                best = (outcomes, spend, lines, [opt.name for opt, _ in combo])
    if best[2]:
        notes.append(f"chose {', '.join(best[3])}: {best[0]:g} projected outcomes for ${best[1]:g}")
    return best[2], notes


def _single_booking(ctx: CaseContext, candidates: list[Candidate]) -> tuple[list[AllocationLine], list[str]]:
    """One whole booking: score each fundable option at its signed amount (no partial blocks) and fund the best."""
    req, notes = ctx.request, []
    scored: list[tuple[float, float, str, str]] = []
    pairs = {(p.ad_id, p.scope_id): p for p in case_pairs(ctx)}
    for cand in candidates:
        pair = pairs.get((cand.ad_id, cand.scope_id))
        scope = ctx.scope(cand.scope_id)
        if not cand.fundable or pair is None or scope is None or not pair.outcomes or not pair.spend_usd:
            continue
        amount = cand.ad_limit_usd if cand.ad_limit_usd is not None else min(req.budget_usd, scope.room_usd)
        if amount > req.budget_usd + _EPS or amount > scope.room_usd + _EPS or amount <= 0:
            notes.append(f"{cand.ad_id}/{cand.scope_id}: booking ${amount:g} does not fit the budget or scope")
            continue
        projected = math.floor(amount * pair.outcomes / pair.spend_usd + _EPS)
        if req.objective == "max_confirmed_outcomes":
            score = float(projected)
        elif req.objective == "net_value":
            value, net_of_incentive = unit_value_for(ctx, cand.ad_id, cand.scope_id)
            if value is None:
                continue
            score = projected * (value - (0.0 if net_of_incentive else offer_credit(ctx))) - amount
            if score <= 0:
                notes.append(f"{cand.ad_id}/{cand.scope_id}: projected net ${score:.2f} is not positive")
                continue
        else:
            score = -pair.spend_usd / pair.outcomes
        notes.append(f"{cand.ad_id}/{cand.scope_id}: ${amount:g} booking, {projected} projected, score {score:.2f}")
        scored.append((score, -amount, cand.ad_id, cand.scope_id))
    if not scored:
        return [], notes
    score, neg_amount, ad_id, scope_id = max(scored)
    return [AllocationLine(ad_id, scope_id, float(money(-neg_amount)), "single complete booking")], notes


def plan_allocation(
    ctx: CaseContext,
    exclusions: list[Exclusion] | None = None,
    min_outcomes: int | None = None,
    fixed_options: list[FixedOption] | None = None,
    shared_caps: list[SharedCap] | None = None,
) -> AllocationResult:
    exclusions = exclusions or []
    rules = ctx.rules
    min_outcomes = min_outcomes if min_outcomes is not None else rules.min_confirmed_outcomes
    fixed_options = fixed_options if fixed_options is not None else rules.fixed_booking_options
    fixed_options = [o for o in fixed_options if o.lines]  # an option without priced lines is not a quote
    shared = _active_shared_caps(ctx, shared_caps if shared_caps is not None else rules.shared_caps)
    candidates = _candidates(ctx, exclusions, min_outcomes)
    notes: list[str] = []
    if fixed_options:
        lines, notes = _best_fixed_bundle(ctx, fixed_options)
        mode = "fixed_quotes"
    elif single_complete_booking(ctx.request.question):
        lines, notes = _single_booking(ctx, candidates)
        mode = "single_booking"
    else:
        lines = _greedy(ctx, candidates, shared)
        mode = "greedy"
    allocation_id = f"alloc-{len(ctx.allocations) + 1}"
    result = AllocationResult(
        allocation_id=allocation_id,
        mode=mode,
        allocations=lines,
        unallocated_usd=float(money(ctx.request.budget_usd - sum(ln.amount_usd for ln in lines))),
        candidates=candidates,
        params={
            "exclusions": [e.model_dump() for e in exclusions],
            "min_outcomes": min_outcomes,
            "shared_caps": [c.model_dump(mode="json") for c in shared],
            "fixed_options": [o.model_dump() for o in fixed_options],
        },
        notes=notes,
    )
    ctx.allocations[allocation_id] = result
    return result
