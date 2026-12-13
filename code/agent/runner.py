"""Resumable batch runner: per-case JSONL checkpoints, LLM-dependent cases first, quota dashboard every 50 cases."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent.loop import CaseRun, run_agent_case, run_fallback_case
from agent.schemas import ContributionTerm, CreativeDescription, RequestRules, WindowDescription
from config import Settings
from data_access.loader import Dataset
from llm.client import LLMClient
from tools.comparisons import case_comparison_ids
from tools.context import CaseContext
from tools.limits import scope_limit_views
from tools.text_labels import TextLabelStore, text_key

log = logging.getLogger(__name__)
DASHBOARD_EVERY = 50


@dataclass
class Inputs:
    dataset: Dataset
    labels: TextLabelStore
    rules: dict[str, RequestRules]
    media: dict[str, CreativeDescription]
    windows: dict[str, WindowDescription]
    contribution_terms: dict[str, ContributionTerm]

    def context(self, case_id: str) -> CaseContext:
        request = self.dataset.requests[case_id]
        rules = self.rules.get(text_key(request.question), RequestRules())
        return CaseContext(self.dataset, request, self.labels, rules.model_copy(deep=True), self.media, self.windows,
                           self.contribution_terms)


def llm_dependence(inputs: Inputs, case_id: str) -> int:
    """How much the case relies on model judgement (text terms, creative checks, tests, references)."""
    ctx = inputs.context(case_id)
    rules = ctx.rules
    score = 3 * bool(rules.unit_values or rules.fixed_booking_options or rules.shared_caps)
    score += 2 * bool(rules.test_pricing) + 2 * (rules.min_confirmed_outcomes is not None)
    score += 2 * bool(rules.required_creative_elements or rules.conditional_notes)
    score += bool(rules.reference_delivery_ids)
    score += 2 * bool(case_comparison_ids(ctx))
    score += 2 * any(inputs.dataset.segments_by_delivery.get(d.delivery_id)
                     for d in inputs.dataset.case_deliveries(case_id))
    for scope in ctx.scopes:
        for view in scope_limit_views(ctx, scope.scope_id):
            if view.effective and ctx.labels.get(view.effective.reason, "limit_reason").kind in {
                    "creative_requirement", "pricing_note"}:
                score += 3
                break
    return score


def ordered_cases(inputs: Inputs, case_ids: list[str]) -> list[str]:
    return sorted(case_ids, key=lambda c: (-llm_dependence(inputs, c), int(c.split("_")[1])))


class Checkpoint:
    def __init__(self, run_dir: Path):
        self.run_dir = run_dir
        self.results_path = run_dir / "results.jsonl"
        self.traces_path = run_dir / "traces.jsonl"
        run_dir.mkdir(parents=True, exist_ok=True)

    def done(self) -> dict[str, dict[str, Any]]:
        if not self.results_path.exists():
            return {}
        rows = [json.loads(line) for line in self.results_path.read_text(encoding="utf-8").splitlines() if line]
        return {r["case_id"]: r for r in rows}

    def save(self, run: CaseRun) -> None:
        with self.results_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"case_id": run.case_id, "row": run.row, "flags": run.flags}, ensure_ascii=False)
                     + "\n")
        with self.traces_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(run.trace, ensure_ascii=False, default=str) + "\n")


def _dashboard(client: LLMClient, settings: Settings, finished: int, remaining: int, calls: int,
               started: float) -> str:
    per_case = calls / finished if finished else 0.0
    elapsed = time.monotonic() - started
    eta_min = (elapsed / finished * remaining / 60) if finished else 0.0
    parts = []
    for route in settings.routes["agent"]:
        limiter = client.limiter
        parts.append(f"{route.model}: used {limiter.requests_today(route.model)}/{limiter.limits(route.model).rpd}, "
                      f"left {limiter.remaining_today(route.model)}")
    return (f"[quota] {finished} done, {remaining} left | {per_case:.2f} calls/case | need ~{per_case * remaining:.0f} "
            f"calls | ETA ~{eta_min:.0f} min | " + " | ".join(parts))


def run_cases(inputs: Inputs, client: LLMClient | None, settings: Settings, case_ids: list[str], run_dir: Path,
              on_exhausted: str = "wait", redo: frozenset[str] = frozenset()) -> dict[str, dict[str, Any]]:
    """Run cases in priority order, skipping finished ones unless listed in `redo` (the newest record wins).
    Returns all checkpointed results."""
    checkpoint = Checkpoint(run_dir)
    finished = checkpoint.done()
    todo = [c for c in ordered_cases(inputs, case_ids) if c not in finished or c in redo]
    started, calls = time.monotonic(), 0
    log.info("run %s: %d done, %d to run", run_dir.name, len(finished), len(todo))
    for index, case_id in enumerate(todo):
        ctx = inputs.context(case_id)
        if client is None:
            run = run_fallback_case(ctx, "no model client")
        else:
            run = run_agent_case(ctx, client)
            if "llm_error" in run.flags and on_exhausted == "wait" and _all_exhausted(client, settings):
                log.warning("all agent models exhausted; stopping. Resume later with the same run id.")
                break
        checkpoint.save(run)
        calls += run.flags.get("turns", 0)
        if (index + 1) % DASHBOARD_EVERY == 0 and client is not None:
            print(_dashboard(client, settings, index + 1, len(todo) - index - 1, calls, started), flush=True)
    return checkpoint.done()


def _all_exhausted(client: LLMClient, settings: Settings) -> bool:
    return all(client.limiter.is_exhausted(r.model) for r in settings.routes["agent"])


def complete_with_fallback(inputs: Inputs, results: dict[str, dict[str, Any]], case_ids: list[str],
                           run_dir: Path, persist: bool) -> dict[str, dict[str, Any]]:
    """Fill any case without a result using the deterministic plan, so output.csv always has every row.

    With persist=False (provisional output) the fallback rows stay in memory, so a resumed run still runs those
    cases with the agent; persist=True records them in the run checkpoint and traces (final submission)."""
    checkpoint = Checkpoint(run_dir)
    completed = dict(results)
    for case_id in case_ids:
        if case_id not in completed:
            run = run_fallback_case(inputs.context(case_id), "not reached before quota or deadline")
            completed[case_id] = {"case_id": case_id, "row": run.row, "flags": run.flags}
            if persist:
                checkpoint.save(run)
    return completed

