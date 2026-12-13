# NEXT STEPS: handoff for the 13:30 IST resume (written 2026-12-13 ~03:45 IST)

Read this first after restarting. Everything below is ordered. Commands run from the repository root unless noted.
The armed background resume job was stopped deliberately (it had a stale 7-case redo list) and the PC was shut down, so **nothing ran while it was off**. Run section 3 manually.

## 0. State at handoff

- Scored run `final` (prompt `agent-2026-12-13.5`, frozen by the user): **266 of 500 cases done**. Results are in `code/runs/final/results.jsonl` and traces in `code/runs/final/traces.jsonl`. Both are append-only; the newest record per case wins.
- Pre-pass artifacts are complete in `code/artifacts/`: text_labels (555), contribution_terms (32), request_rules (366), media_descriptions (88), window_descriptions (51).
- Gemini quota resets at **00:00 Pacific = 13:30 IST**. After the reset, both `gemini-3.5-flash-lite` and `gemini-3.1-flash-lite` have 500 requests/day. Remaining work is ~234 new cases plus about 17 redo cases at ~2.1 calls each, about 530 calls, so it fits.
- User decisions (approved): prompt/schema stay frozen at `.5`; code-level fixes are allowed with honest logging in `docs/ITERATION_LOG.md`; case_71 and case_61 are disclosed as no longer held out; the dev labels are signed off by the user after the D2 table.
- Tests: 69+ pass (`cd code && ../.venv/bin/python -m pytest -q`); ruff and mypy are clean (`../.venv/bin/ruff check . && ../.venv/bin/mypy . --exclude evaluation/`).

## 1. Bugs found in the offline audit (fixed in code; finished rows must be redone)

| Bug | Fix (code) | Finished cases to redo |
| --- | --- | --- |
| Net-value contribution only in signed limit notes (model used the booking price) | P1c `contribution_terms.json`; precedence signed note > request > model > column | case_245, case_282, case_343, case_518, case_626 |
| P2 hallucinated a "fixed booking option" with no lines, so fixed-quote mode funded nothing | `plan_allocation` ignores options without lines; extraction drops them | case_145, case_158, case_291, case_296, case_532, case_569 |
| "Book at most one complete block / full-budget alternatives / can book just one": greedy funded two blocks or the wrong single block | Single-booking mode (see section 2 for status) | case_54, case_63, case_197, case_247, case_307, case_308 (plus any other finished single-booking case whose choice changes; see the audit command in section 3) |

## 2. Single-booking fix: status

**DONE** (2026-12-13 ~04:00 IST): `tools/booking_constraints.py` plus the `single_booking` mode in `tools/allocation.py`, with tests. The offline audit gives the final 17-case redo list used in section 3. Design (for reference):
- Detect requests limiting the plan to one complete booking (phrases: "Book at most one complete block", "full-budget alternatives … use at most one", "can book/buy/reserve just/only one … block/booking", "choose one of the … bookings"; NOT "at most one misroute").
- Choose the single (ad, scope) maximising the objective for one whole booking at its signed amount (effective ad limit, capped by the budget and scope room). max_confirmed_outcomes: floor(amount × outcomes/spend). net_value: floor(amount × o/s) × (contribution − credit) − amount, only if > 0. cost_per_outcome: the cheapest.
- Unit test, then rerun the section 3 audit to finalise the redo list.

## 3. Commands (in order)

```bash
cd /home/aryan/hackerrank-orchestrate-december26
# (a) sanity
cd code && ../.venv/bin/python -m pytest -q && ../.venv/bin/ruff check . && cd ..
# (b) audit: which finished cases change under the current code (keeps the agent's exclusions)?
cd code && ../.venv/bin/python -m eval.audit --run-id final && cd ..   # prints REDO list; use it in (c)
# (c) after 13:30 IST: resume + redo (one command; it stops cleanly if quota runs out; just rerun it)
.venv/bin/python code/main.py run --run-id final --cases scored --on-exhausted wait \
  --redo case_54,case_63,case_145,case_158,case_197,case_245,case_247,case_282,case_291,case_296,case_307,case_308,case_343,case_518,case_532,case_569,case_626
#     The quota dashboard prints every 50 cases in code/runs/final.log; the redo list is processed in the same pass.
#     IMPORTANT: if this command is re-run after an interruption, drop --redo for cases already redone
#     (check the newest trace's prompt/code timestamps) or the redo will run again (it only costs calls).
# (d) confirm 500 unique cases
python3 -c "import json; print(len({json.loads(l)['case_id'] for l in open('code/runs/final/results.jsonl')}))"
# (e) final outputs
.venv/bin/python code/main.py write --run-id final --final        # output.csv at repo root, 500 rows
.venv/bin/python code/main.py usage --run-id final                # code/evaluation/usage_report.md
.venv/bin/python code/main.py export-traces --run-id final        # code/traces/final_traces.jsonl (500 unique)
cd code && ../.venv/bin/python -m eval.run_eval --run-id final --judge --robustness && cd ..   # evaluation.md + eval_results.json
```

## 4. Finalise the docs (numbers from real runs only)

- `code/README.md`: replace `RESULTS_PLACEHOLDER` with the run summary from `code/evaluation/eval_results.json` (compliance, coverage, claim support, verdict counts, sample accuracy, agreement, robustness, judge calibration, fallback count, calls per case) and the usage totals from `usage_report.md`.
- `docs/ITERATION_LOG.md`: add iteration 9 (empty fixed options), iteration 10 (single booking), and the final redo list with before/after allocations.
- Remove the empty starter `code/evaluation/main.py` (it collides with `code/main.py` for mypy; the evaluator lives in `code/eval/`). Then rerun ruff, mypy and pytest.

## 5. Validate output.csv (SUBMISSION.md)

```bash
.venv/bin/python - <<'EOF'
import csv, json
rows = list(csv.DictReader(open("output.csv", encoding="utf-8")))
ids = [r["case_id"] for r in csv.DictReader(open("dataset/marketing_requests.csv"))]
assert open("output.csv", "rb").read().count(b"\r\n") == 0
assert list(rows[0].keys()) == ["case_id","allocations_json","unallocated_budget_usd","decision_metrics_json","creative_recommendations_json","comparisons_json","evidence_refs_json","rationale"]
assert len(rows) == 500 and sorted(r["case_id"] for r in rows) == sorted(ids)
for r in rows:
    for k in r:
        if k.endswith("_json"): v = json.loads(r[k]); assert isinstance(v, list) and all(isinstance(x, dict) for x in v)
    assert "nan" not in r["unallocated_budget_usd"].lower()
print("output.csv OK")
EOF
```

## 6. Package (SUBMISSION.md)

- **code.zip**: stage `code/` in a clean `submission-stage/` directory and zip from inside it.
  - Include: source, prompts, `requirements.txt`, `pyproject.toml`, `.env.example`, `README.md`, `artifacts/`, `evaluation/` (evaluation.md, usage_report.md, eval_results.json, dev_labels/), `traces/final_traces.jsonl`.
  - Exclude: `code/.env` (contains keys!), `.cache/`, `runs/`, `__pycache__/`, `.venv`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`.
  - Then list the zip, extract it to a temp directory, and grep for `GEMINI_API_KEY=` and `GROQ_API_KEY=` with values (there must be none).
- **output.csv** at the repo root (from step 3e).
- **chat_transcript.zip** = `log.txt` + `agent-trace.zip`.
  - `agent-trace.zip` holds `agent-trace/claude-code/<session>.jsonl` for this session and the resumed session, from `~/.claude/projects/-home-aryan-hackerrank-orchestrate-december26/`. Copy after the session closes. Inspect for keys and personal data, and redact the email if present.
  - Build: `python3 -m zipfile -c agent-trace.zip agent-trace/`, then `python3 -m zipfile -c chat_transcript.zip log.txt agent-trace.zip`, then `-l` and `-t` checks.
- Keep `log.txt`, the zips, `agent-trace/` and `output.csv` out of git (the .gitignore already covers them).
- Upload manually on the HackerRank December challenge page, or via Orchestrate MCP if the user asks. The deadline is per the official page (verify; do not guess).
