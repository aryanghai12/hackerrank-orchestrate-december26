"""The per-case agent loop: turn 1 parallel tool calls, turn 2 submit_plan, turn 3 only after a gate failure."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from agent.output_row import build_row
from agent.prompt_loader import load_prompt
from agent.schemas import Exclusion, FixedOption, PlanSubmission, SharedCap
from agent.tool_registry import SUBMIT_PLAN, SUBMIT_PLAN_SPEC, TOOL_SPECS, dumps, execution_order, run_tool
from guardrails.fallback import fallback_plan
from guardrails.validator import GateResult, Violation, repair_plan, validate_plan
from llm.client import LLMClient
from llm.types import AllModelsUnavailable, LLMRequest, LLMResult, Message, ProviderError, ToolResult
from tools.allocation import AllocationResult, plan_allocation
from tools.case_overview import build_manifest
from tools.context import CaseContext

log = logging.getLogger(__name__)
MAX_TURNS = 3
_EVIDENCE_TOOLS = [t["name"] for t in TOOL_SPECS]


@dataclass
class CaseRun:
    case_id: str
    row: dict[str, Any]
    flags: dict[str, Any]
    trace: dict[str, Any]


@dataclass
class _State:
    ctx: CaseContext
    messages: list[Message] = field(default_factory=list)
    turns: list[dict[str, Any]] = field(default_factory=list)
    models: list[str] = field(default_factory=list)


def _request(state: _State, allowed: list[str], tools: list[dict[str, Any]]) -> LLMRequest:
    prompt = load_prompt("agent_system")
    return LLMRequest(purpose="agent", system=prompt.text, prompt_version=prompt.version,
                      messages=list(state.messages), tools=tools, allowed_tools=allowed,
                      max_output_tokens=12000, thinking_level="LOW", case_id=state.ctx.case_id)


def _record_turn(state: _State, result: LLMResult, tool_log: list[dict[str, Any]]) -> None:
    state.models.append(f"{result.provider}:{result.model}")
    state.turns.append({
        "turn": len(state.turns) + 1, "model": f"{result.provider}:{result.model}", "cached": result.cached,
        "input_tokens": result.input_tokens, "output_tokens": result.output_tokens,
        "thinking_tokens": result.thinking_tokens, "text": result.text,
        "tool_calls": tool_log,
    })


def _turn_one(state: _State, client: LLMClient) -> None:
    manifest = build_manifest(state.ctx)
    state.messages.append(Message(role="user", text="Case manifest (JSON):\n" + dumps(manifest)))
    result = client.generate(_request(state, _EVIDENCE_TOOLS, TOOL_SPECS))
    state.messages.append(result.assistant_message)
    calls: list[dict[str, Any]] = [{"id": c.id, "name": c.name, "args": c.args} for c in result.tool_calls]
    outputs: dict[int, dict[str, Any]] = {}
    for index in execution_order(calls):
        outputs[index] = run_tool(state.ctx, calls[index]["name"], calls[index]["args"])
    note = None
    if not state.ctx.allocations:
        harness = plan_allocation(state.ctx)
        note = (f"Harness note: plan_allocation was not called, so it was run with the extracted request rules "
                f"and no exclusions: {dumps(harness)}")
    state.messages.append(Message(role="tool", text=note, tool_results=[
        ToolResult(call_id=c["id"], name=c["name"], content=dumps(outputs[i])) for i, c in enumerate(calls)]))
    _record_turn(state, result, [{**c, "result": outputs[i]} for i, c in enumerate(calls)])
    state.turns[-1]["harness_allocation"] = note is not None


def _submit(state: _State, client: LLMClient, feedback: str | None) -> PlanSubmission | list[Violation]:
    if feedback is not None:
        previous = state.turns[-1]["tool_calls"]
        if previous:
            state.messages.append(Message(role="tool", tool_results=[
                ToolResult(call_id=previous[-1]["id"], name=SUBMIT_PLAN, content=feedback)]))
        else:
            state.messages.append(Message(role="user", text=feedback))
    result = client.generate(_request(state, [SUBMIT_PLAN], [*TOOL_SPECS, SUBMIT_PLAN_SPEC]))
    state.messages.append(result.assistant_message)
    call = next((c for c in result.tool_calls if c.name == SUBMIT_PLAN), None)
    _record_turn(state, result, [{"id": call.id, "name": call.name, "args": call.args}] if call else [])
    if call is None:
        return [Violation("no_submission", "the model did not call submit_plan")]
    try:
        return PlanSubmission.model_validate(call.args).with_requirement_exclusions()
    except ValidationError as exc:
        return [Violation("invalid_submission", str(exc)[:600])]


def _allocation_for(ctx: CaseContext, plan: PlanSubmission) -> AllocationResult:
    """Use the referenced allocation unless the submitted exclusions differ; then recompute deterministically."""
    current = ctx.allocations.get(plan.allocation_id) or list(ctx.allocations.values())[-1]
    used = [Exclusion(**e) for e in current.params.get("exclusions", [])]
    if {(e.ad_id, e.scope_id, e.reason_code) for e in used} == {
            (e.ad_id, e.scope_id, e.reason_code) for e in plan.exclusions}:
        return current
    previous = current.params
    return plan_allocation(ctx, exclusions=plan.exclusions, min_outcomes=previous.get("min_outcomes"),
                           fixed_options=[FixedOption(**o) for o in previous.get("fixed_options", [])] or None,
                           shared_caps=[SharedCap(**c) for c in previous.get("shared_caps", [])] or None)


def _gate_feedback(gate: GateResult | list[Violation]) -> str:
    violations = gate.violations if isinstance(gate, GateResult) else gate
    return json.dumps({"accepted": False, "violations": [{"code": v.code, "message": v.message}
                                                         for v in violations if v.hard],
                       "instruction": "Fix these issues and call submit_plan again."})


def run_agent_case(ctx: CaseContext, client: LLMClient) -> CaseRun:
    started = time.monotonic()
    state = _State(ctx=ctx)
    flags: dict[str, Any] = {"llm_fallback": False, "validator_repaired": False, "retried": False}
    plan: PlanSubmission | None = None
    allocation: AllocationResult | None = None
    gate: GateResult | None = None
    try:
        _turn_one(state, client)
        outcome = _submit(state, client, None)
        while True:
            if isinstance(outcome, PlanSubmission):
                plan, allocation = outcome, _allocation_for(ctx, outcome)
                gate = validate_plan(ctx, plan, allocation)
                if gate.passed:
                    break
                problems: GateResult | list[Violation] = gate
            else:
                problems = outcome
            if len(state.turns) >= MAX_TURNS:
                break
            flags["retried"] = True
            feedback = _gate_feedback(problems)
            state.turns[-1]["gate_feedback"] = json.loads(feedback)
            outcome = _submit(state, client, feedback)
    except (AllModelsUnavailable, ProviderError) as exc:
        flags["llm_error"] = str(exc)[:300]
        log.warning("%s: model unavailable (%s)", ctx.case_id, exc)
    if plan is not None and allocation is not None and gate is not None and not gate.passed:
        plan = repair_plan(ctx, plan)
        allocation = _allocation_for(ctx, plan)
        gate = validate_plan(ctx, plan, allocation)
        flags["validator_repaired"] = True
    if plan is None or allocation is None or gate is None or not gate.passed:
        plan, allocation = fallback_plan(ctx)
        gate = validate_plan(ctx, plan, allocation)
        flags["llm_fallback"] = True
    row = build_row(ctx, plan, allocation)
    flags.update({"turns": len(state.turns), "models": sorted(set(state.models)),
                  "gate_passed": gate.passed, "hard_violations": [v.code for v in gate.hard],
                  "soft_violations": [v.code for v in gate.violations if not v.hard]})
    trace = {
        "case_id": ctx.case_id, "flags": flags, "turns": state.turns,
        "request_rules": ctx.rules.model_dump(mode="json"),
        "allocations_computed": {k: v.as_dict() for k, v in ctx.allocations.items()},
        "final_allocation_id": allocation.allocation_id,
        "price_tests": ctx.price_tests,
        "evidence_ledger": ctx.ledger.as_list(),
        "gate": [vars(v) for v in gate.violations],
        "plan": plan.model_dump(mode="json"),
        "elapsed_s": round(time.monotonic() - started, 2),
    }
    return CaseRun(ctx.case_id, row, flags, trace)


def run_fallback_case(ctx: CaseContext, reason: str) -> CaseRun:
    plan, allocation = fallback_plan(ctx)
    gate = validate_plan(ctx, plan, allocation)
    flags = {"llm_fallback": True, "fallback_reason": reason, "turns": 0, "models": [],
             "gate_passed": gate.passed, "hard_violations": [v.code for v in gate.hard],
             "soft_violations": [v.code for v in gate.violations if not v.hard]}
    trace = {"case_id": ctx.case_id, "flags": flags, "turns": [],
             "allocations_computed": {k: v.as_dict() for k, v in ctx.allocations.items()},
             "evidence_ledger": ctx.ledger.as_list(), "gate": [vars(v) for v in gate.violations],
             "plan": plan.model_dump(mode="json")}
    return CaseRun(ctx.case_id, build_row(ctx, plan, allocation), flags, trace)
