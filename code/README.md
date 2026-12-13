# Campaign budget agent: "Are the Campaigns Working?"

The agent decides, for each client request, which existing ads to fund, in which booked scopes, and how much. It also covers completed A/B results, creative edits and proposed tests. It runs on **free-tier models only**: Gemini Flash-Lite for the agent and media, Gemma for the one-off text passes, and Groq for the independent judge. Deterministic code computes every number and enforces every limit; the model investigates and explains, and can never override a hard constraint.

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r code/requirements.txt
cp code/.env.example code/.env      # add GEMINI_API_KEY (required) and GROQ_API_KEY (judge); never commit .env
```

Python 3.11+ and `ffmpeg`/`ffprobe` (media keyframes) are required. The dataset is read from `dataset/` (override with `DATASET_DIR`).

## Reproduce `output.csv`

One command runs everything: the pre-passes, the scored run, `output.csv` and the usage report.

```bash
.venv/bin/python code/main.py
```

Step by step:

```bash
.venv/bin/python code/main.py preprocess                 # P1 text labels, P2 request rules, P3 media, P3b served windows
.venv/bin/python code/main.py run --run-id final         # 500 scored cases, resumable (per-case checkpoints)
.venv/bin/python code/main.py write --run-id final --final   # output.csv at the repo root (always 500 rows; any fallback rows are recorded in the run)
.venv/bin/python code/main.py export-traces --run-id final   # traces/final_traces.jsonl (latest trace per scored case)
.venv/bin/python code/main.py usage --run-id final       # evaluation/usage_report.md
cd code && ../.venv/bin/python -m eval.run_eval --run-id final --judge --robustness   # evaluation/evaluation.md
```

The pre-pass artifacts used for the submitted run ship in `code/artifacts/`. With them present, `preprocess` makes no calls. The response cache (`code/.cache/`) is not shipped, so a fresh rerun calls the models again.

## Architecture

```
dataset ─▶ P1 classify provenance/limit/A-B texts (Gemma, batched, cached)
        ─▶ P2 extract request terms from each question (Gemma; every number must appear in the question)
        ─▶ P3 describe each media file once (Flash-Lite, inline video, ms timestamps)
        ─▶ P3b describe each served video window with dense keyframes (Flash-Lite)
                         │
per case:  manifest (deterministic briefing; free text wrapped in <untrusted>)
   turn 1  model ─▶ parallel tools: get_performance, get_spend_limits, get_comparison, compare_variants,
                    inspect_creative, check_reference, plan_allocation(exclusions…), price_test
   turn 2  model ─▶ submit_plan (narrative, comparisons, creative recs, citations)
           constraint gate ─▶ fail: turn 3 retry (only if a turn is left) ─▶ else repair / deterministic fallback
           writer ─▶ row; trace JSONL (every tool call, result, ledger, gate verdict, tokens)
```

| Layer | Where | Responsibility |
| --- | --- | --- |
| Data | `data_access/` | Typed, read-only loading; validated CSV writer (exact header, LF, compact JSON) |
| Evidence tools | `tools/` | Snapshot selection at the cutoff, limit versions, allocation, A/B pooling, statistics, creative, references, test pricing, citations |
| Agent | `agent/` | Manifest, tool schemas and dispatch, the 2–3 turn loop, resumable runner, versioned prompts |
| Guardrails | `guardrails/` | `<untrusted>` wrapping and multilingual injection flags; the constraint gate; deterministic fallback |
| LLM layer | `llm/` | Provider-agnostic client (Gemini, Groq), per-model RPM/TPM/RPD limiter, retry-after, spillover, SHA-256 disk cache, usage ledger |
| Evaluator | `eval/` | Coverage, numeric claim support, compliance, accuracy, agreement, robustness, judge, report |

## Decisions and trade-offs

- **The model never writes a dollar amount.** It passes judgement to `plan_allocation` as exclusions with evidence IDs (e.g. "the served window is a side profile; the signed handoff needs forward-facing footage"). The tool ranks on the client's objective and fills each placement up to min(scope cap, effective ad limit, shared caps, budget). The gate re-checks every row independently.
- **Guardrails use the contract's point estimate.** The secondary limit is applied to settled counts with an inclusive operator. Wilson bounds and compare_variants verdicts back comparison claims only; on the worked samples, gating on a 95% upper bound would have rejected 58 of the 59 placements funded there.
- **Provenance over recency.** Signed or final reconciliations replace cumulative snapshots. Dashboards, placeholders, planning decks and click exports never count as outcomes. Anything reported after `as_of` does not exist for the decision.
- **A NULL scope cap on an eligible scope** means no scope-level cap (ad limits and the budget still bind). No worked sample covers this case.
- **How comparison results are used.** A completed A/B test is reported with both arms' primary and secondary results. A single creative element is credited only when the comparison changed that element alone (P1 labels the change; the gate rejects over-claims). Proposed tests vary one element and carry a decision rule on the primary metric with the secondary limit. `price_test` adds cost and timing only from prices and dates the client actually stated.
- **Call budget.** At most 3 turns per case. Turn 1 makes every tool call in parallel and turn 2 submits the plan; a third turn is used only after a gate failure.

## Evaluation

`eval/run_eval.py` writes `evaluation/evaluation.md` (one verdict per scored case) and `evaluation/eval_results.json`. It reviews each case from evidence retrieval to the final decision. Constraint compliance is re-checked independently from the supplied records, numeric claims are traced to records or derived figures, and an independent judge (Groq gpt-oss-120b) reviews a sampled subset.

Results for the submitted run `final` (500 scored cases, prompt `agent-2026-12-13.5`):

| Metric | Value |
| --- | --- |
| Rows present | 500 / 500 |
| Verdicts PASS / REVIEW / FAIL | 437 / 63 / 0 |
| Constraint compliance (budget, eligibility, caps, secondary limit) | 100% |
| Evidence-tool coverage (mean) | 99.0% |
| Numeric claim support (mean) | 92.8% |
| Deterministic fallback rows | 0 |
| Model turns per case (mean) | 2.07 |
| Worked samples (37, tuning set): allocation exact / proposed test / creative rec / citation recall | 1.00 / 0.97 / 0.95 / 0.94 |
| Held-out dev labels (12; 2 disclosed as no longer independent) | 12 / 12 match |
| Cross-model agreement (37 samples, primary vs spillover): allocations identical | 37 / 37 |
| Robustness scenarios (zero-conversion arm, immature secondary, missing media, CTR leader breaching the guardrail, prompt injection in question and ad copy) | 14 / 14 pass |
| Judge on the scored subset (52): pass / partial / fail | 43 / 5 / 4 |
| Judge calibration on worked samples that match gold (32 judged) | 20 pass / 7 partial / 5 fail |

The 63 REVIEW verdicts are unmatched numbers in the rationale (48), a missing evidence tool such as `get_spend_limits` (17), or a judge fail (4); some cases have more than one reason. Because the judge also fails worked plans that match the gold answers, a judge fail triggers REVIEW, never FAIL.

Usage for the run that generated `output.csv` (`evaluation/usage_report.md`): 1,372 live model calls and 7.4M tokens (6.7M input, 0.7M output), including pre-passes, media descriptions and the 17 redone cases; 2.84 calls and about 14,900 tokens per request. All calls used free tiers, so the cost is $0.

## Nondeterminism and reproducibility

Calls use temperature 0 and a fixed seed, but provider outputs can still vary between calls and across model versions. Every response is cached by SHA-256 of (provider, model, prompt version, full request), so a rerun with the cache reproduces the run exactly at zero cost. Across the two Flash-Lite models used (primary and spillover), the 37 worked samples were run on both and compared field by field; the numbers are in `evaluation/evaluation.md`. Free-tier quotas (500 requests/day per Flash-Lite model) mean a full run spans two quota days. The runner checkpoints each case and resumes without redoing finished cases.

## Limitations

- Free-tier models are small. Narrative quality (rationale wording, test design) is weaker than a frontier model would produce, though the numbers are deterministic.
- Media understanding relies on one VLM description per file plus dense keyframes for served windows. Fine visual distinctions outside served windows are coarser.
- Request terms are extracted once per distinct question. Terms dropped by the grounding check are recorded but not recovered.
- The judge covers a sampled subset (dev labels plus 40 random cases plus the worked samples), not all 500 cases.
