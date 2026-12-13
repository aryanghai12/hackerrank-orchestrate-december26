"""Agent loop, router and fallback behaviour with scripted fake backends (no network)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from agent.loop import run_agent_case
from config import ModelLimits, ModelRoute, Settings
from llm.client import LLMClient
from llm.types import LLMRequest, LLMResult, Message, RateLimited, ToolCall
from llm.usage import UsageLedger
from tests.factories import Builder

Script = Callable[[LLMRequest, int], LLMResult]


class FakeBackend:
    provider = "gemini"

    def __init__(self, script: Script, fail_models: dict[str, RateLimited] | None = None):
        self.script = script
        self.calls: list[tuple[str, LLMRequest]] = []
        self.fail_models = fail_models or {}

    def generate(self, model: str, request: LLMRequest, temperature: float, seed: int) -> LLMResult:
        self.calls.append((model, request))
        if model in self.fail_models:
            raise self.fail_models[model]
        return self.script(request, len(self.calls))


def _result(calls: list[ToolCall], model: str = "m1") -> LLMResult:
    return LLMResult(text="", tool_calls=calls, provider="gemini", model=model, input_tokens=100, output_tokens=20,
                     thinking_tokens=0, assistant_message=Message(role="assistant", tool_calls=calls))


def _settings(tmp_path: Path) -> Settings:
    routes = [ModelRoute("gemini", "m1"), ModelRoute("gemini", "m2")]
    return Settings(dataset_dir=tmp_path, cache_dir=tmp_path / "cache", artifacts_dir=tmp_path, runs_dir=tmp_path,
                    routes={"agent": routes, "prepass": routes, "vlm": routes, "judge": routes},
                    limits={"m1": ModelLimits(100, 1_000_000, 5), "m2": ModelLimits(100, 1_000_000, 5)},
                    temperature=0.0, seed=7, has_key={"gemini": True, "groq": False})


def _client(tmp_path: Path, backend: FakeBackend) -> LLMClient:
    return LLMClient(_settings(tmp_path), {"gemini": backend}, UsageLedger(tmp_path / "usage.jsonl"))


def _world():
    b = Builder(budget=100.0)
    scope = b.scope(cap=60.0)
    ad = b.ad()
    b.delivery(scope, ad, spend=50.0, outcomes=10, sec=(1, 20))
    return b.build(), scope, ad


def _submit(case_id: str, cite: str) -> ToolCall:
    return ToolCall("s1", "submit_plan", {
        "allocation_id": "alloc-1",
        "evidence_refs": [{"source_id": case_id, "detail": "budget"}, {"source_id": cite, "detail": "fact"}],
        "rationale": "Fund the only ad that passes the return limit up to its scope cap and hold the rest."})


def test_two_turn_run_produces_validated_row(tmp_path: Path):
    ctx, scope, ad = _world()

    def script(request: LLMRequest, n: int) -> LLMResult:
        if n == 1:
            assert request.allowed_tools and "submit_plan" not in request.allowed_tools
            return _result([ToolCall("t1", "get_performance", {}), ToolCall("t2", "plan_allocation", {})])
        assert request.allowed_tools == ["submit_plan"]
        return _result([_submit(ctx.case_id, scope)])

    backend = FakeBackend(script)
    run = run_agent_case(ctx, _client(tmp_path, backend))
    assert run.flags["turns"] == 2 and not run.flags["llm_fallback"] and run.flags["gate_passed"]
    assert run.row["allocations_json"] == [{"ad_variant_id": ad, "scope": {"scope_id": scope},
                                            "allocation_usd": 60}]
    assert run.row["unallocated_budget_usd"] == 40
    assert [t["name"] for t in run.trace["turns"][0]["tool_calls"]] == ["get_performance", "plan_allocation"]


def test_gate_failure_gets_one_retry_turn(tmp_path: Path):
    ctx, scope, _ = _world()

    def script(request: LLMRequest, n: int) -> LLMResult:
        if n == 1:
            return _result([ToolCall("t1", "get_performance", {}), ToolCall("t2", "plan_allocation", {})])
        if n == 2:
            return _result([_submit(ctx.case_id, "outcome-report_404")])  # invented citation
        assert "unknown_citation" in (request.messages[-1].tool_results[0].content)
        return _result([_submit(ctx.case_id, scope)])

    run = run_agent_case(ctx, _client(tmp_path, FakeBackend(script)))
    assert run.flags["turns"] == 3 and run.flags["retried"] and run.flags["gate_passed"]
    assert not run.flags["validator_repaired"]


def test_harness_allocates_when_model_skips_plan_allocation(tmp_path: Path):
    ctx, scope, _ = _world()

    def script(request: LLMRequest, n: int) -> LLMResult:
        if n == 1:
            return _result([ToolCall("t1", "get_performance", {})])
        assert "Harness note" in (request.messages[-1].text or "")
        return _result([_submit(ctx.case_id, scope)])

    run = run_agent_case(ctx, _client(tmp_path, FakeBackend(script)))
    assert run.trace["turns"][0]["harness_allocation"] and run.flags["gate_passed"]


def test_daily_429_spills_to_next_model_and_is_logged(tmp_path: Path):
    ctx, scope, _ = _world()

    def script(request: LLMRequest, n: int) -> LLMResult:
        if request.allowed_tools == ["submit_plan"]:
            return _result([_submit(ctx.case_id, scope)], model="m2")
        return _result([ToolCall("t1", "get_performance", {}), ToolCall("t2", "plan_allocation", {})], model="m2")

    backend = FakeBackend(script, fail_models={"m1": RateLimited(10, True, "PerDay quota")})
    client = _client(tmp_path, backend)
    run = run_agent_case(ctx, client)
    assert run.flags["models"] == ["gemini:m2"] and run.flags["gate_passed"]
    assert client.limiter.snapshot()["m1"]["first_429"]["daily"] is True
    assert client.limiter.is_exhausted("m1")


def test_all_models_unavailable_falls_back_deterministically(tmp_path: Path):
    ctx, scope, ad = _world()
    exhausted = RateLimited(10, True, "PerDay")
    backend = FakeBackend(lambda r, n: _result([]), fail_models={"m1": exhausted, "m2": exhausted})
    run = run_agent_case(ctx, _client(tmp_path, backend))
    assert run.flags["llm_fallback"] and run.flags["gate_passed"]
    assert run.row["allocations_json"][0]["ad_variant_id"] == ad


def test_cache_serves_repeat_requests_without_calls(tmp_path: Path):
    backend = FakeBackend(lambda r, n: LLMResult("{}", [], "gemini", "m1", 5, 5, 0, Message(role="assistant")))
    client = _client(tmp_path, backend)
    request = LLMRequest(purpose="prepass", system="s", messages=[Message(role="user", text="x")], prompt_version="v")
    first, second = client.generate(request), client.generate(request)
    assert len(backend.calls) == 1 and not first.cached and second.cached


def test_request_over_quota_is_never_sent(tmp_path: Path):
    backend = FakeBackend(lambda r, n: _result([]))
    client = _client(tmp_path, backend)
    for model in ("m1", "m2"):
        client.limiter.mark_rate_limited(model, True, "daily")
    request = LLMRequest(purpose="agent", system="s", messages=[Message(role="user", text="y")], prompt_version="v")
    with pytest.raises(Exception, match="daily quota used"):
        client.generate(request)
    assert backend.calls == []
