"""Markdown report for evaluation/evaluation.md (one verdict per scored case, plus the run-level evidence)."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.1f}%"


def _judge_section(data: dict[str, Any], sample_scores: dict[str, dict[str, Any]]) -> list[str]:
    judged = data["judge"]
    if not judged:
        return ["Judge not run for this report.", ""]
    models = sorted({v["model"] for v in judged.values()})
    counts = {k: sum(1 for v in judged.values() if v["verdict"] == k) for k in ("pass", "partial", "fail")}
    calib = [(c, judged[c]["verdict"], s["allocation_exact"]) for c, s in sample_scores.items() if c in judged]
    agree = sum(1 for _, v, ok in calib if (v != "fail") == ok)
    lines = [f"Judge models: {', '.join(models)} (a different vendor/model family from the agent where available).",
             f"Verdicts over {len(judged)} judged plans: pass {counts['pass']}, partial {counts['partial']}, "
             f"fail {counts['fail']}.", ""]
    if calib:
        lines += [f"**Calibration on the {len(calib)} worked samples** (judge non-fail vs. allocation exactly matching "
                  f"the worked plan): agreement {agree}/{len(calib)} = {_pct(agree / len(calib))}. Hand labels for "
                  "a second calibration set are pending the user's review of the dev labels.", ""]
    return lines


def write_report(data: dict[str, Any], sample_scores: dict[str, dict[str, Any]], path: Path) -> None:
    acc = data["sample_accuracy"] or {}
    lines = [
        f"# Evaluation of run `{data['run_id']}`",
        "",
        "Each scored case is reviewed from evidence retrieval to the final decision. Checks are deterministic "
        "(recomputed from the supplied records, not from the agent's outputs) unless marked as judge results.",
        "",
        "- **Evidence**: did the agent call the tools the case requires (performance, limits, comparisons, creative, "
        "references, test pricing) and stay inside the cutoff and eligible scopes?",
        "- **Reasoning**: is every number in the rationale and comparison findings traceable to a record or a "
        "derived figure (tolerance 1%)? Are comparisons and tests consistent (judge on a sampled subset)?",
        "- **Decision**: does the row reconcile to the budget and respect eligibility, scope caps, ad limits and the "
        "secondary limit (independent re-check)?",
        "",
        "## Run summary",
        "",
        f"| Metric | Value |\n| --- | --- |\n"
        f"| Scored cases / rows present | {data['cases']} / {data['rows_present']} |\n"
        f"| Verdicts PASS / REVIEW / FAIL | {data['verdict_counts']['PASS']} / {data['verdict_counts']['REVIEW']} / "
        f"{data['verdict_counts']['FAIL']} |\n"
        f"| Constraint compliance (budget, eligibility, caps, secondary limit) | {_pct(data['compliance_rate'])} |\n"
        f"| Evidence-tool coverage (mean) | {_pct(data['evidence_coverage_mean'])} |\n"
        f"| Numeric claim support (mean) | {_pct(data['claim_support_mean'])} |\n"
        f"| Deterministic fallback rows (llm_fallback) | {data['llm_fallback_cases']} |\n"
        f"| Mean model turns per case | {data['turns_mean']} |\n"
        f"| Agent models | {', '.join(data['models']) or 'none'} |",
        "",
        "## Accuracy on labelled cases",
        "",
        "Worked samples (tuning set, run separately on the same frozen agent):",
        "",
        "| Field | Score |\n| --- | --- |",
        *[f"| {k} | {v} |" for k, v in acc.items()],
        "",
        "Dev labels (held out; drafted from raw records, pending user verification):",
        "",
        "| Case | Allocation matches label |\n| --- | --- |",
        *[f"| {c} | {'yes' if ok else 'no'} |" for c, ok in sorted(data["dev_label_matches"].items())],
        "",
    ]
    if data.get("agreement"):
        ag = data["agreement"]
        lines += ["## Spillover-model agreement (37 samples, primary vs. spillover model)", "",
                  "| Field | Agreement |\n| --- | --- |",
                  *[f"| {k} | {v} |" for k, v in ag["mean_scores"].items()],
                  f"\nAllocation disagreements: {ag['allocation_disagreements'] or 'none'}", ""]
    lines += ["## Judge", "", *_judge_section(data, sample_scores)]
    if data["robustness"]:
        lines += ["## Robustness suite", "", "| Scenario | Case | Passed | Detail |\n| --- | --- | --- | --- |",
                  *[f"| {r['name']} | {r['case_id']} | {'yes' if r['passed'] else 'NO'} | {r['detail']} |"
                    for r in data["robustness"]],
                  "", "Mixed currencies: not applicable; every amount in the supplied data is USD.", ""]
    lines += ["## Verdict per scored case", "",
              "| Case | Verdict | Turns | Model | Tools called | Coverage | Numbers supported | Reasons |",
              "| --- | --- | ---: | --- | --- | ---: | --- | --- |"]
    for case_id, entry in data["per_case"].items():
        check, flags = entry["check"] or {}, entry["flags"] or {}
        tools = ", ".join(check.get("called_tools", [])) or "-"
        numbers = f"{check.get('numbers_supported', 0)}/{check.get('numbers_checked', 0)}"
        lines.append(f"| {case_id} | {entry['verdict']} | {flags.get('turns', 0)} | "
                     f"{', '.join(m.split(':')[-1] for m in flags.get('models', [])) or 'deterministic'} | {tools} | "
                     f"{_pct(check.get('coverage'))} | {numbers} | {'; '.join(entry['reasons']) or 'ok'} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
