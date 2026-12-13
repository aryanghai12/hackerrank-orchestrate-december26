# Iteration log

Every change is general: no per-row rules. Accuracy numbers come from `eval/dev_check.py` against the worked samples, which are the tuning set. The 12 dev labels are reserved for evaluation; exceptions are disclosed below.

## Pre-pass pipeline (no accuracy metric; fixes to make the passes complete and correct)

| # | Problem observed | Change | Outcome |
| --- | --- | --- | --- |
| P-1 | Gemma 4 31B spent the whole output budget thinking (5.8K thinking tokens, empty text) | `thinking_level` per request: MINIMAL for P1/P2, LOW for media and agent. Truncated responses are no longer cached. | Kept. Gemma returns full JSON. |
| P-2 | Gemma wrote `null` for list fields, so pydantic rejected 21 of 25 labels in a batch | LLM-output base schema coerces `null` to `[]` (and to the default for defaulted scalars) | Kept. Regression test added. |
| P-3 | About 108 s per Gemma call, so P1/P2 would take ~2.5 h sequentially | Thread-safe limiter and ledger; 6 concurrent batches | Kept. Each pass took ~20 min. |
| P-4 | "Client has been closed" crashes. Root cause: a race in lazy client creation; a discarded client closed the shared HTTP pool. | One client per backend, created under a lock. Batch failures are isolated. | Kept. |
| P-5 | Malformed and trailing JSON (`MALFORMED_RESPONSE`, "Extra data") | Parse the first complete JSON object; split a failing batch in halves; cache only clean finishes | Kept. P1 555/555, P2 366/366. |
| P-6 | Gemini JSON mode with a bare `{"type":"object"}` schema produced whitespace-only objects | Removed JSON mode for P1/P2 (the prompt defines the shape). This reverts the original design. | Reverted the design; kept the fix. |
| P-7 | One invalid sub-item (an invented fixed quote with null outcomes) discarded a whole rule set | Field-by-field (lenient) validation; invalid items are recorded in `dropped_fields` | Kept. |
| P-8 | Whole-file video descriptions (~1 fps) called a rear/side window "forward-facing" (checked by eye on extracted frames) | P3b: 51 served windows described from 6 dense keyframes with exact timestamps | Kept. The JBL windows now match the frames. |
| P-9 | Phase 0 read a NULL scope cap as "no room"; case_38 then left $145 unspent | NULL cap on an eligible scope = no scope-level cap | Kept. Samples still 37/37 (none has a NULL cap). Affects 73 scored cases. |

## Agent iterations (tuning set = worked samples)

| # | Run | Change | Allocation exact | Proposed test | Creative rec | Citation recall | Turns/case | Kept? |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| 0 | `dev-1` (10 fixed samples) | Baseline (prompt `.3`) | 1.00 | 0.90 | 0.60 | 0.33 | 2.2 | — |
| 1 | `dev-2` (same 10) | Deterministic citations for the records behind each metric row; prompt pairs every proposed creative test with a creative recommendation | 1.00 | 1.00 | 1.00 | 0.87 | 2.0 | Kept |
| 2 | `dev-final` (all 37) | Cite deliveries of funded placements; prompt frozen at `.4` | 1.00 | 0.97 | 0.95 | 0.94 | 2.0 | Kept |
| 3 | `agree-3.1` (37 on spillover model) | Measurement only | 1.00 | 0.92 | 0.95 | 0.93 | 2.32, 2 fallbacks | — |
| 4 | offline replay of `agree-3.1` failures | Normalisation: one ID per citation; `comparison_id` defaults to null; internal IDs dropped | — | — | — | — | removes the 2 fallbacks' cause | Kept (no prompt or schema change) |
| 5 | `final-v1` (first 25 scored cases, superseded) | Exposed a decision defect: the agent inspected both served windows but funded the ad whose footage fails the signed handoff | — | — | — | — | 2.26 | Fixed in 6 |
| 6 | `dev-req` (6 cases) | Structural: `requirement_decisions` is required per (placement requirement, ad); "does not meet" becomes a deterministic exclusion; the gate rejects undecided requirements. Question-stated requirements count only if their sentence states a requirement. Prompt `.5`. | 6/6 | — | — | — | 2.5 live; 2.0 after normalisation (offline replay) | Kept |

| 7 | `final` (266 scored cases) evaluator finding | The independent compliance re-check flagged 2 net-value rows funded on a model-supplied "contribution" equal to the booking price. Root cause: in 12 net-value cases the per-order contribution exists only in signed limit notes. Fix: P1c extracts signed contribution terms (32 notes; next-cycle revisions marked not current). Precedence is signed note > request terms > model-supplied > request column. | Deterministic re-check: 6 of 7 finished affected cases change (e.g. case_245 ad_34 → ad_33: +$45 vs +$9.60 projected). | — | — | — | — | Kept; the 7 finished affected cases are redone after the quota reset |
| 8 | — | Normalisation found in the first 50 scored cases: campaign IDs and `media:` paths are valid citations; a proposed test's comparison_id is cleared; the unreachable gate branch was removed | — | — | — | — | 2.26 → 2.04 calls/case | Kept |

| 9 | offline check A (no API calls) | P2 had hallucinated a "fixed booking option" with zero priced lines, so fixed-quote mode funded nothing. Options without lines are now ignored, and extraction drops them. | Affects 6 finished cases (145, 158, 291, 296, 532, 569: all had empty allocations) | — | — | — | — | Kept; redo |
| 10 | offline check B (no API calls) | 20 requests allow only one whole booking ("book at most one complete block", "full-budget alternatives", "can book just one block"); greedy funded two blocks or the wrong one. Added a deterministic constraint parser (explicit phrasings; unit-tested against the false positive "at most one misroute") and a single-booking mode that scores each option as one whole booking at its signed amount: max outcomes = floor(amount × outcomes/spend); net = projected × (contribution − credit) − amount > 0; else cheapest. | Affects 6 finished cases (54, 63, 197, 247, 307, 308); the samples stay 37/37 exact | — | — | — | — | Kept; redo |

**Final redo list from the offline audit** (`python -m eval.audit --run-id final`): 17 of 266 finished cases change under the current code, all explained by iterations 7, 9 and 10. The other 249 reproduce exactly.

**Redo results** (run `final`, 2026-12-13 after the 13:30 IST quota reset; prompt `.5` unchanged). Each redone case's new allocation matches what the offline audit predicted. `results.jsonl` is append-only and the newest record per case wins, so both records are kept.

| Case | Before (first run) | After (redo) | After status |
| --- | --- | --- | --- |
| case_54 | ad_42 / scope_336 $71, ad_41 / scope_336 $89 | ad_41 / scope_336 $150 | gate passed |
| case_63 | ad_29 / scope_345 $62, ad_28 / scope_345 $83 | ad_28 / scope_345 $131 | gate passed |
| case_145 | (none) | ad_92 / scope_389 $125 | gate passed |
| case_158 | (none) | ad_123 / scope_1387 $155 | gate passed |
| case_197 | ad_75 / scope_417 $69, ad_76 / scope_417 $86 | ad_76 / scope_417 $142 | gate passed |
| case_245 | ad_34 / scope_449 $150 | ad_33 / scope_449 $150 | gate passed |
| case_247 | ad_131 / scope_451 $53, ad_132 / scope_451 $67 | ad_132 / scope_451 $107 | gate passed |
| case_282 | (none) | ad_34 / scope_471 $150 | gate passed |
| case_291 | (none) | ad_128 / scope_475 $160 | gate passed |
| case_296 | (none) | ad_124 / scope_1402 $155 | gate passed |
| case_307 | ad_41 / scope_480 $75, ad_42 / scope_480 $85 | ad_42 / scope_480 $151 | gate passed |
| case_308 | ad_132 / scope_482 $55, ad_131 / scope_482 $65 | ad_131 / scope_482 $112 | gate passed |
| case_343 | (none) | ad_82 / scope_500 $160 | gate passed |
| case_518 | (none) | ad_127 / scope_594 $160 | gate passed |
| case_532 | (none) | ad_11 / scope_1441 $125 | gate passed |
| case_569 | (none) | ad_51 / scope_1444 $125 | gate passed |
| case_626 | ad_82 / scope_649 $160 | ad_81 / scope_649 $160 | gate passed |

**Infrastructure fix during the final run (no decision logic changed):** the resumed run crashed at 344 of 500 cases on a transient `RemoteProtocolError: Server disconnected without sending a response`. The installed google-genai SDK sends requests through the `httpx2` fork, but the backend only caught `httpx.HTTPError`, so this transient error was not mapped to a retryable `ProviderError`. `llm/gemini_backend.py` now catches both transport error families; regression test `tests/test_gemini_backend.py`. The run resumed from its checkpoint with no rows lost or duplicated.

Judge calibration changes (no effect on outputs): the first judge pass false-failed plans that match the worked samples (e.g. it "recomputed" contributions from booking prices and did not see placement requirements). The judge now receives the same context the agent had: the deterministic funding status per option, effective ad limits, request terms, requirement texts, and the agent's exclusions and decisions. Groq gpt-oss JSON failures ("max completion tokens reached") were fixed with reasoning_effort=low and 3K output tokens. Residual false fails remain (e.g. case_17 matches its worked plan but was judged fail), so judge verdicts trigger REVIEW, never FAIL.

Spillover agreement (37 samples, primary vs. spillover model): allocations 37/37 identical; decision metrics identical; proposed-test presence 0.95; creative-rec presence 0.95; citation overlap 0.97.

## Disclosures

- **Held-out leakage:** the defect fixed in iteration 6 was first seen on `case_71`, a dev-label case, and the fix was checked on `case_71` and `case_61` (also dev-label cases). The defect is visible without labels, since the plan contradicted evidence the agent had retrieved. Even so, those two labels are no longer independent evidence and are reported as such. The other 10 dev labels were not used for any change.
- **Superseded run:** `final-v1` (25 cases on prompt `.4`) was discarded. Every scored row in `output.csv` comes from the single run `final` on prompt `.5`.
