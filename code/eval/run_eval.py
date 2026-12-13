"""Evaluate a full agent run: evidence coverage, claim support, constraint compliance, accuracy on labelled cases,
cross-model agreement, robustness, judge verdicts on a sampled subset, and stability.

  python -m eval.run_eval --run-id final --sample-run dev-final --agree-run agree-3.1 [--judge] [--robustness]
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
from pathlib import Path
from typing import Any

from agent.runner import Checkpoint, Inputs
from config import CODE_DIR, load_settings
from data_access.loader import load_dataset
from eval.agreement import agreement
from eval.checks import compare_rows, summarize
from eval.dev_check import load_gold
from eval.judge import JudgeVerdict, judge_case
from eval.report import write_report
from eval.robustness import agent_injection_scenarios, ctr_leader_check, deterministic_scenarios
from eval.trace_checks import CaseCheck, check_case
from llm.client import build_client
from llm.usage import UsageLedger
from main import _inputs

JUDGE_RANDOM = 40
SEED = 13


def _traces(run_dir: Path) -> dict[str, dict[str, Any]]:
    traces: dict[str, dict[str, Any]] = {}
    path = run_dir / "traces.jsonl"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            trace = json.loads(line)
            traces[trace["case_id"]] = trace  # last trace per case wins (resumed runs)
    return traces


def _check(inputs: Inputs, case_id: str, row: dict[str, Any], trace: dict[str, Any]) -> CaseCheck:
    ctx = inputs.context(case_id)
    ctx.price_tests = trace.get("price_tests", {}) or {}
    return check_case(ctx, row, trace)


def verdict(record: dict[str, Any] | None, check: CaseCheck | None, judged: JudgeVerdict | None,
            label_ok: bool | None) -> tuple[str, list[str]]:
    if record is None or check is None:
        return "FAIL", ["no output row"]
    flags = record["flags"]
    reasons = []
    if check.compliance_violations or not flags.get("gate_passed", True):
        return "FAIL", check.compliance_violations + flags.get("hard_violations", [])
    if flags.get("llm_fallback"):
        reasons.append("deterministic fallback (no model plan)")
    if check.coverage < 1:
        reasons.append(f"missing evidence tools: {sorted(set(check.required_tools) - set(check.called_tools))}")
    if check.claim_support < 0.75:
        reasons.append(f"unmatched numbers in text: {check.unsupported_numbers[:4]}")
    if judged is not None and judged.verdict == "fail":
        reasons.append(f"judge: {'; '.join(judged.issues) or 'fail'}")
    if label_ok is False:
        reasons.append("allocation differs from the dev label")
    return ("REVIEW" if reasons else "PASS"), reasons


def _dev_labels(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    return {c["case_id"]: c for c in json.loads(path.read_text(encoding="utf-8"))["cases"]}


def _label_match(row: dict[str, Any], label: dict[str, Any]) -> bool:
    mine = sorted((a["ad_variant_id"], a["scope"]["scope_id"], float(a["allocation_usd"]))
                  for a in row["allocations_json"])
    expected = sorted((a["ad_variant_id"], a["scope_id"], float(a["allocation_usd"]))
                      for a in label["expected_allocations"])
    return mine == expected and abs(float(row["unallocated_budget_usd"]) - label["expected_unallocated_usd"]) < 0.01


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", default="final")
    parser.add_argument("--sample-run", default="dev-final")
    parser.add_argument("--agree-run", default="agree-3.1")
    parser.add_argument("--judge", action="store_true")
    parser.add_argument("--robustness", action="store_true")
    args = parser.parse_args()
    settings = load_settings()
    dataset = load_dataset(settings.dataset_dir)
    inputs = _inputs(settings, dataset)
    run_dir = settings.runs_dir / args.run_id
    results = Checkpoint(run_dir).done()
    traces = _traces(run_dir)
    labels = _dev_labels(CODE_DIR / "evaluation" / "dev_labels" / "dev_labels.json")
    checks = {c: _check(inputs, c, results[c]["row"], traces.get(c, {})) for c in dataset.scored_case_ids
              if c in results}

    client = build_client(settings, UsageLedger(settings.runs_dir / f"eval-{args.run_id}" / "usage.jsonl"))
    judged: dict[str, JudgeVerdict] = {}
    sample_rows = {c: r["row"] for c, r in Checkpoint(settings.runs_dir / args.sample_run).done().items()}
    if args.judge:
        rng = random.Random(SEED)
        pool = [c for c in dataset.scored_case_ids if c not in labels]  # fixed subset, independent of run progress
        subset = [c for c in sorted(labels) + rng.sample(pool, JUDGE_RANDOM) if c in results]
        for case_id in subset:
            ctx = inputs.context(case_id)
            got = judge_case(client, ctx, results[case_id]["row"], checks[case_id], traces.get(case_id, {}))
            if got:
                judged[case_id] = got
        sample_traces = _traces(settings.runs_dir / args.sample_run)
        for case_id, row in sample_rows.items():  # calibration set: samples have worked plans
            ctx = inputs.context(case_id)
            got = judge_case(client, ctx, row, check_case(ctx, row, {}), sample_traces.get(case_id, {}))
            if got:
                judged[case_id] = got

    gold = load_gold(settings.dataset_dir)
    sample_scores = {c: compare_rows(row, gold[c], dataset.requests[c].budget_usd) for c, row in sample_rows.items()
                     if c in gold}
    label_results = {c: _label_match(results[c]["row"], lab) for c, lab in labels.items() if c in results}
    verdicts = {c: verdict(results.get(c), checks.get(c), judged.get(c), label_results.get(c))
                for c in dataset.scored_case_ids}

    robustness: list[Any] = []
    if args.robustness:
        targets = [c for c in labels if c in results][:3]
        robustness = deterministic_scenarios(inputs, targets)
        robustness.append(ctr_leader_check(inputs, {c: r["row"] for c, r in results.items()}))
        robustness += agent_injection_scenarios(inputs, client, {c: results[c]["row"] for c in targets}, targets[:2])

    data = {
        "run_id": args.run_id,
        "cases": len(dataset.scored_case_ids),
        "rows_present": len(results),
        "verdict_counts": {v: sum(1 for x, _ in verdicts.values() if x == v) for v in ("PASS", "REVIEW", "FAIL")},
        "evidence_coverage_mean": round(sum(c.coverage for c in checks.values()) / max(1, len(checks)), 3),
        "claim_support_mean": round(sum(c.claim_support for c in checks.values()) / max(1, len(checks)), 3),
        "compliance_rate": round(sum(not c.compliance_violations for c in checks.values()) / max(1, len(checks)), 3),
        "llm_fallback_cases": sum(1 for r in results.values() if r["flags"].get("llm_fallback")),
        "turns_mean": round(sum(r["flags"].get("turns", 0) for r in results.values()) / max(1, len(results)), 2),
        "models": sorted({m for r in results.values() for m in r["flags"].get("models", [])}),
        "sample_accuracy": summarize(list(sample_scores.values())),
        "dev_label_matches": label_results,
        "agreement": agreement(args.sample_run, args.agree_run) if (settings.runs_dir / args.agree_run).exists()
        else None,
        "judge": {c: dataclasses.asdict(v) for c, v in judged.items()},
        "robustness": [dataclasses.asdict(r) for r in robustness],
        "per_case": {c: {"verdict": v, "reasons": r, "check": dataclasses.asdict(checks[c]) if c in checks else None,
                         "flags": results.get(c, {}).get("flags")} for c, (v, r) in verdicts.items()},
    }
    out_dir = CODE_DIR / "evaluation"
    (out_dir / "eval_results.json").write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str))
    write_report(data, sample_scores, out_dir / "evaluation.md")
    print(json.dumps({k: data[k] for k in ("verdict_counts", "evidence_coverage_mean", "claim_support_mean",
                                           "compliance_rate", "llm_fallback_cases", "turns_mean")}, indent=1))


if __name__ == "__main__":
    main()
