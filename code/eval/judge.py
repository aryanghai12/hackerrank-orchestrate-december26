"""LLM judge (a different vendor from the agent) for qualitative claim support on a sampled subset."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from agent.prompt_loader import load_prompt
from eval.trace_checks import CaseCheck
from guardrails.sanitizer import wrap_untrusted
from llm.client import LLMClient
from llm.types import AllModelsUnavailable, LLMRequest, Message, ProviderError
from preprocess.json_output import parse_json_object
from tools.allocation import plan_allocation
from tools.context import CaseContext
from tools.performance import case_pairs
from tools.requirements import requirement_items


@dataclass
class JudgeVerdict:
    case_id: str
    evidence: int
    reasoning: int
    decision: int
    verdict: str
    issues: list[str]
    model: str


def _fact_table(ctx: CaseContext) -> list[dict[str, Any]]:
    """Per option: raw-record facts plus the deterministic funding status before any creative judgement."""
    status = {(c.ad_id, c.scope_id): c for c in plan_allocation(ctx).candidates}
    rows = []
    for pair in case_pairs(ctx, include_ineligible=True):
        scope = ctx.dataset.scopes[pair.scope_id]
        cand = status.get((pair.ad_id, pair.scope_id))
        rows.append({"ad": pair.ad_id, "scope": pair.scope_id, "region": scope.region, "eligible": bool(scope.eligible),
                     "scope_cap": scope.cap_label, "ad_limit_at_cutoff": cand.ad_limit_usd if cand else None,
                     "spend": pair.spend_usd, "outcomes": pair.outcomes,
                     "primary": pair.primary_value, "primary_status": pair.primary_status,
                     "secondary": f"{pair.secondary_numerator}/{pair.secondary_denominator}"
                     if pair.secondary_numerator is not None else pair.secondary_status,
                     "meets_limit": pair.meets_limit,
                     "funding_status": cand.reason if cand else "scope not bookable"})
    return rows


def _context(ctx: CaseContext, trace: dict[str, Any]) -> dict[str, Any]:
    plan = trace.get("plan") or {}
    return {
        "request_terms": ctx.rules.model_dump(mode="json", exclude_defaults=True,
                                              exclude={"dropped_fields", "requested_computations"}),
        "placement_requirements": [{"requirement_id": i.requirement_id, "ad": i.ad_id, "scope": i.scope_id,
                                    "text": wrap_untrusted(i.requirement, i.requirement_id)}
                                   for i in requirement_items(ctx)],
        "agent_exclusions": [{k: e.get(k) for k in ("ad_id", "scope_id", "reason_code", "note")}
                             for e in plan.get("exclusions") or []],
        "agent_requirement_decisions": [{k: d.get(k) for k in ("requirement_id", "ad_id", "meets", "note")}
                                        for d in plan.get("requirement_decisions") or []],
    }


def judge_payload(ctx: CaseContext, row: dict[str, Any], check: CaseCheck, trace: dict[str, Any]) -> str:
    req = ctx.request
    payload = {
        "request": {"question": wrap_untrusted(req.question, req.case_id), "objective": req.objective,
                    "success_event": req.success_event, "budget_usd": req.budget_usd, "as_of": str(req.as_of),
                    "decision_deadline": str(req.decision_deadline),
                    "secondary_rule": f"{req.secondary_metric} {req.secondary_operator} {req.secondary_limit_pct:g}%"},
        "facts": _fact_table(ctx),
        "context": _context(ctx, trace),
        "plan": {k: row[k] for k in ("allocations_json", "unallocated_budget_usd", "comparisons_json",
                                     "creative_recommendations_json", "rationale")},
        "deterministic_checks": {"constraint_violations": check.compliance_violations,
                                 "unmatched_numbers": check.unsupported_numbers},
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def judge_case(client: LLMClient, ctx: CaseContext, row: dict[str, Any], check: CaseCheck,
               trace: dict[str, Any]) -> JudgeVerdict | None:
    prompt = load_prompt("judge")
    request = LLMRequest(purpose="judge", system=prompt.text, prompt_version=prompt.version,
                         messages=[Message(role="user", text=judge_payload(ctx, row, check, trace))],
                         json_schema={"type": "object"}, max_output_tokens=3000, thinking_level="LOW",
                         case_id=ctx.case_id)
    try:
        result = client.generate(request)
        data = parse_json_object(result.text)
    except (AllModelsUnavailable, ProviderError, ValueError):
        return None
    scores = {k: int(data.get(k, 0)) for k in ("evidence", "reasoning", "decision")}
    verdict = str(data.get("verdict", "fail"))
    return JudgeVerdict(ctx.case_id, **scores, verdict=verdict if verdict in {"pass", "partial", "fail"} else "fail",
                        issues=[str(i) for i in data.get("issues", [])][:3], model=f"{result.provider}:{result.model}")
