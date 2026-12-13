# DATA_MAP — HackerRank Orchestrate, December 2026 ("Are the Campaigns Working?")

Phase 0 analysis. All counts come from queries run against `dataset/` on 2026-12-12.
The hypothesised labeler policy in §8 was checked with a scratch solver that is not part of the submission.
That solver reproduces **37/37 sample allocations and unallocated amounts exactly**.

---

## 0. Corrections to the working brief

| Brief said | Repo says |
| --- | --- |
| "Profile all 30 requests" | **500 scored requests** (`marketing_requests.csv`) across **30 campaigns**, plus **37 sample requests** with worked plans (`sample_output.csv`). Sample and scored `case_id`s do not overlap. |
| Log at `$HOME/hackerrank_orchestrate/log.txt` | `AGENTS.md`: `log.txt` **beside the top-level `AGENTS.md`** (repo root). Created there, and kept out of git. |
| "raw traces zip as README asks" | Two different trace artifacts: (a) **scored agent traces** go inside `code.zip`; (b) **coding-agent session traces** go in `agent-trace.zip` → `chat_transcript.zip` = {`log.txt`, `agent-trace.zip`}. See §6.4. |
| Past rubric weights (30/30/30/10) | The repo has no evaluation-criteria file, so the brief's weights stand as a prior. The README scores eligibility, budget reconciliation, objective/secondary support, and whether metrics, creative recs, comparisons, citations and rationale "follow from the evidence available by `as_of`". |

---

## 1. Files

### 1.1 CSVs (UTF-8, LF, RFC-4180 quoting; JSON cells are double-quote-escaped)

| File | Rows | Columns (type) |
| --- | --- | --- |
| `marketing_requests.csv` | 500 | `case_id` str · `campaign_id` str · `question` str (free text, 1–6 sentences) · `as_of` date · `decision_deadline` date · `budget_usd` int-like (120–215) · `objective` enum{`cost_per_outcome` 418, `net_value` 52, `max_confirmed_outcomes` 30} · `success_event` str (30 distinct) · `outcome_value_usd` float\|empty (36 filled: 26.0 or 42.0) · `incentive_cost_usd` float\|empty (10 filled, 0.55–3.00) · `secondary_metric` str (33 distinct) · `secondary_operator` enum{`<=` 490, `>=` 10} · `secondary_limit_pct` number (2–82) |
| `sample_marketing_requests.csv` | 37 | Same schema. `budget_usd` is written as `180.0` in some rows and `40` in others, so parse it as float. One sample has budget **0** (case_34). |
| `sample_output.csv` | 37 | The output schema (§6). This is the only labeled data. |
| `output.csv` | 0 | Header only (ASCII). |

### 1.2 SQLite (one table per file)

| DB.table | Rows | PK / key columns | Other columns | Notes |
| --- | --- | --- | --- | --- |
| `ads.ads` | 221 | `ad_id` | `campaign_id`, `ad_copy` (3 NULL), `cta` (may be `''`), `media_path` (newline-separated list; 8 `''`), `ad_source` ∈ {campaign 207, peer 14}, `brand` | 30 campaigns. Peer ads belong to 10 campaigns as benchmarks: New Balance, Meesho×2, Dunkin', Gong cha, Ford Pro UK×2, Anker×2, Google Pixel, Lindt, Square×2, Best Buy. |
| `case_scopes.case_scopes` | 1,239 | `scope_id` | `case_id` (NULL ⇒ peer scope, 45 rows), `country`, `region`, `audience`, `platform`, `channel`, `device`, `os`, `language`, `age_band`, `eligible` ∈{0,1}, `max_spend_usd` | Scopes are **per case**: every case has 1–4 scopes, 537 cases in total. Client scopes: 726 eligible (80 with NULL cap) and 468 ineligible. |
| `delivery_report.delivery_report` | 2,155 | `delivery_id` | `scope_id`, `ad_id`, `delivery_date`, `impressions`, `clicks`, `interactions`, `video_starts` (1,252 NULL = not a video), `spend_usd` | 2025-02-18 → 2026-12-09. Each scope has 1–5 deliveries and usually 1 per (scope, ad); 10 pairs have 2. |
| `outcome_reports.outcome_reports` | 4,571 | `report_id`; UNIQUE(`delivery_id`,`event`,`reported_on`) | `event`, `stage` ∈{funnel 2,289, outcome 2,282}, `count` (NULL ⇔ pending), `reported_on`, `settles_on`, `measurement_definition` (522 non-NULL) | Multiple snapshots per (delivery, event): 165 have 2, 2 have 3. **The `measurement_definition` text decides validity** (§4). |
| `secondary_reports.secondary_reports` | 2,193 | `report_id`; UNIQUE(`delivery_id`,`metric`,`reported_on`) | `metric` (61 distinct), `numerator` (77 NULL = pending), `denominator`, `window_days` (2–8; mostly 3 or 7), `reported_on`, `settles_on` | 75 (delivery, metric) pairs have pending→settled snapshots. Some deliveries carry **two different secondary metrics** (§4). |
| `ad_limits.ad_limits` | 792 | `limit_id` | `scope_id`, `ad_id`, `max_spend_usd` (21 are 0), `remaining_capacity` (774 NULL), `effective_on`, `reported_on`, `reason` (free text) | 424 (scope, ad) pairs: 230 have 1 limit, 20 have 2, 174 have 3 (provisional → signed → future revision). `reason` can hold **prices, dates, and creative requirements**. |
| `ab_tests.ab_tests` | 210 | (`comparison_id`,`arm_id`,`delivery_id`) | `assignment_method`, `changed_element`, `held_fixed` (prose), `reported_on` | 98 comparisons, each with 2 arms; 14 arms pool 2 deliveries. |
| `video_segment_metrics.video_segment_metrics` | 594 | `segment_report_id` | `delivery_id`, `segment_start_ms`, `segment_end_ms`, `playbacks_at_start`, `playbacks_at_end`, `cta_clicks`, `reported_on` | Covers 270 deliveries. Timestamps are measured from the start of the **original** video, so a served window can start at 31.7 s. |

### 1.3 Campaign briefs (`campaign_briefs/*.md`, 30 files, about 3.5k words in total)

Each brief has a title, a campaign ID, "What the campaign is about", success criteria (primary metric plus qualifying outcome definition), and budget (total, testing allowance, decision-deadline rule). They are short and clean, and no injection text was found. Briefs are keyed by `campaign_id`, and the file names are brand slugs.

---

## 2. Keys and joins

```
marketing_requests.case_id ─┬─> case_scopes.case_id            (1:1–4 scopes; eligible + max_spend_usd)
                            └─ campaign_id ─> campaign_briefs/<brand>.md  (match on the "Campaign ID" line)
case_scopes.scope_id ─> delivery_report.scope_id                (1:1–5 deliveries)
                        ad_limits.scope_id (+ ad_id)            (per (scope, ad) caps, time-versioned)
delivery_report.ad_id ─> ads.ad_id ─> media_path (0..n files)
delivery_report.delivery_id ─┬─> outcome_reports.delivery_id     (funnel + outcome, snapshots)
                             ├─> secondary_reports.delivery_id   (numerator/denominator, snapshots)
                             ├─> ab_tests.delivery_id            (comparison_id, arm_id)
                             └─> video_segment_metrics.delivery_id
```

- There is no `client_id` or `version_id`. The hierarchy is campaign → ad (= "ad_variant_id" in the output) → delivery in a scope (market × audience × placement × OS).
- Peer evidence: peer scopes have `case_id IS NULL`, and peer ads have `ad_source='peer'`. Questions sometimes name a specific reference delivery (`Use delivery_1963 as the reference extract`, 57 cases). These often sit in ineligible scopes or carry only outbound-click rows.
- Output IDs reuse the DB IDs verbatim: `ad_12`, `scope_110`, `outcome-report_02`, `secondary-report_01`, `ad-limit_01`, `ab-test_01`, `arm_01`, `video-segment_02`, `delivery_04`, plus `case_XX` for the request itself.

---

## 3. Units, currencies, dates, nulls, duplicates

- **Currency**: everything is USD (`spend_usd`, `max_spend_usd`, `budget_usd`), including IN, KR, GB, SG and MX scopes. No question text uses another currency symbol, so mixed-currency handling is not needed and should not be built.
- **Rates**: secondary = `numerator / denominator × 100` in percent. The limit is in percent. Gold rounds to 2 dp.
- **Primary metrics** (gold conventions):
  - `cost_per_outcome` = spend / outcomes, in USD, 2 dp.
  - `max_confirmed_outcomes` = outcome count, unit `count`.
  - `net_value` = outcomes × unit value − spend, in USD (case_12: 19 × 26 − 58 = 436).
- **Dates**: `as_of` runs from 2026-01-13 to 2026-12-20. Every request has `decision_deadline > as_of`, by 1–4 days. Report dates can fall **after** `as_of`: 53 cases have a post-cutoff outcome row and 11 a post-cutoff secondary row. Those rows are future leakage and must be filtered with `reported_on <= as_of`.
- **NULL semantics** (matches `dataset/output_json.md`):
  - `count IS NULL` with `settles_on` set means pending.
  - `numerator IS NULL` means pending, and if no settled snapshot exists by `as_of` the value is "blank" (case_24 "shows a blank").
  - A numeric `0` is a measured zero and **passes** a `<=` limit (case_24: 0/30 misroutes).
  - A NULL cap on an **eligible** scope means *no scope-level cap*: ad-specific limits and the budget still bind (corrected in Phase 2; no sample covers it; it affects 73 scored cases). Ineligible scopes always have NULL caps.
- **Duplicates**: there are no duplicate PKs. "Duplicates" are versioned snapshots of the same (delivery, event/metric) or (scope, ad) limit, and the rules in §4 decide which one wins.
- **Arithmetic anomalies**: none. 0 rows have outcomes > clicks, outcomes > funnel count, or negative spend; the CHECK constraints guarantee `numerator ≤ denominator`. This dataset's traps are **temporal, provenance and eligibility traps**, not bad arithmetic.

---

## 4. Traps and anomalies (scored set, 500 cases)

| Count | Trap | Rule the gold follows |
| ---: | --- | --- |
| 332 | Case has ≥1 **ineligible scope**, often with the best-looking numbers (e.g. web or Android split, other city, archive audience) | Never fund. Exclude it from decision_metrics. It may be cited to explain why it is excluded. |
| 152 | **Superseded ad limits** (provisional → signed → revised) | Use the latest limit with `effective_on ≤ as_of` (and `reported_on ≤ as_of`). |
| 142 | **Future-effective limits** ("Next allocation window…", "Revised … after the next inventory check") | Ignore them for today's booking. They can be cited in "what would change the plan". |
| 96 | A/B test present | `comparisons_json` status `analyzed` with real `comparison_id` and `arm_id`s. Credit a single element only if it is the only thing varied. |
| 93 | Eligible scope with **cap 0 or NULL** | Cap 0: not fundable, so state it ("Twin Cities buy has ended"). NULL: no scope-level cap, limited by ad limits and budget (see §3). |
| 60 | Outcome row "Qualification review still open" (pending) | Pending, not confirmed. A later "Final … after reconciliation" row that is ≤ `as_of` replaces it. |
| 58 | Rows that are **only paid outbound clicks** (reference or peer extracts) | Not a qualifying outcome, so not a benchmark. |
| 57 | Question names a **reference delivery** | Check its scope eligibility and whether it measures the client's outcome. |
| 53 | Outcome snapshot **after `as_of`** (e.g. signed review dated as_of+1) | Ignore it. |
| 47 | **No fundable scope at all** | Allocate $0, leave the full budget unallocated, and say what unlocks it. |
| 42 | Delivery has no row for the request's `success_event` | Primary `unavailable` or not comparable. Do not substitute a funnel event. |
| 42 | "Dashboard placeholder" / "Operational dashboard export" | Not qualifying. "The signed qualifying outcome report controls the decision." |
| 40 | Question sets a **minimum confirmed outcomes** rule | Applies to "unproven" options. Extract it from the text. |
| 34 | **Planning deck** row (`planning_deck_credited_outcomes`) that **misattributes** another ad's count | Ignore it. Use delivery-level outcome rows (case_37: the deck credits ad_98's 154 orders to ad_97). |
| 33 | Ad-limit `reason` carries a **creative requirement** ("requires side-on view…", "names the other market's parlour", "only cleared render is top 76%…") | Requires inspecting the creative or copy. This can zero out an ad. |
| 31 | Outcome pending at `as_of` | Primary `pending`. If `settles_on > decision_deadline`, it cannot change today's booking. |
| 30 | "Final attributed outcome for the randomized placement pilot" | A valid qualifying count for A/B arms. |
| 26 | Question has **$ terms** (signed per-ad contribution, fixed booking quotes, shared caps, per-arm test floors) | Must be parsed from free text. This is where the LLM is genuinely needed. |
| 26 | Ad-limit `reason` carries **test prices or dates** ("$22 each arm, setup $6 once, slot Jan 28") | Same. Feeds `estimated_cost_usd`, `fits_budget`, `fits_deadline`. |
| 26 | Video segments present | Timestamped CTA clicks per 100 playbacks and retention. Use them to choose **what to test**, not what to fund. |
| 22 | "Signed review replacing the cumulative snapshot" | Supersedes earlier cumulative counts **if ≤ as_of**. |
| 11 / 11 | Secondary pending at cutoff / secondary snapshot after cutoff | `meets_limit: null` makes the ad not fundable today. |
| 10 | **Two secondary metrics** on the same delivery (e.g. `rejected_eligible_area_claim_rate` and the audited `approved_poster_share_of_qr_entries ≥ 88`) | Filter on the request's `secondary_metric` name. These are the 10 `>=` audit-floor cases. |
| — | CTR, install or volume leader ≠ objective leader (case_14, 22, 23, 11) | Rank only on the client's objective, after the guardrail. |
| — | Simpson-style breakdowns: same ad, different OS/device scope, one ineligible (case_49 "Explain which breakdown matters") | Compare within the eligible scope, not pooled. |
| — | Language versus market: `ad_188` is Marathi copy (Nashik), `ad_71` names a specific parlour | The language/locale check is real for Amul. |

Injection scan: none of the 500 questions, the 221 ad copies or the 30 briefs contain instruction-override text. "Account note: …" (54 cases) contains **legitimate conditional client rules** (e.g. "Recommend a follow-up creative test for ad_46 only if the current cohort has a settled count of zero"). The agent must evaluate those conditions, not treat them as attacks. The safety score is therefore more likely to test **misleading evidence**: planning decks, dashboards, ineligible reference extracts, peer benchmarks, "the account team credits…" claims. The sanitizer and `<untrusted>` wrapping still apply on principle.

---

## 5. Media inventory

- 88 files, all referenced by `ads.media_path`, none missing, none unreferenced. 58 are JPG stills (338×600 to 1080×1920) and 30 are MP4s (6.0–53.9 s, 360-px wide).
- Multi-image ads: DailyObjects ad_33/36 is an 8-card carousel, and CHAGEE ad_103/104/106 is a 3-card set. 8 Fanout ads have no media (text-only prompts) and 3 ads have NULL copy (ad_115/116 Lovable videos, ad_36).
- Many ads share one master asset (Lovable 15 s ×7, AT&T still ×4, Nike still ×4). Their difference is copy or **which window played** (`video_segment_metrics` offsets, e.g. JBL training master: 0.4–4.4 s vs 31.7–35.8 s).
- Spot check: at 2 s the JBL frame is forward-facing outdoor running with the caption "Signed up for a 5K with my runner sister…". At 33 s it is a rear/side profile. Case_71's signed handoff requires "forward-facing outdoor running footage with the training caption", so **media inspection changes the allocation** there. Stills carry heavy on-image text (DraftKings legal copy, IKEA headline), so a VLM is needed and OCR alone falls short.
- Tooling present: `ffmpeg`/`ffprobe`. `tesseract` is not installed, which is fine because we use a VLM.

---

## 6. Output contract (exact)

### 6.1 `output.csv` at the repo root

```text
case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,creative_recommendations_json,comparisons_json,evidence_refs_json,rationale
```

- Exactly **500** data rows, one per scored `case_id`. UTF-8, LF, compact single-line JSON in `_json` cells, standard CSV quoting.
- Every `_json` cell is a JSON **array of objects**, with `[]` when empty. `null` means pending or undefined, and `0` means a measured zero.
- `unallocated_budget_usd`: a number. Gold writes integers (`15`, `0`, `112`). It equals budget − Σ rollout allocations. **Test cost is excluded.**

### 6.2 JSON shapes (from `dataset/output_json.md` and the 37 gold rows)

- `allocations_json`: `{"ad_variant_id","scope":{"scope_id"},"allocation_usd"}`. Gold amounts are always integers.
- `decision_metrics_json`: one row per (ad, **eligible** scope) that has a delivery, **including failing and pending ones**. Fields:
  - `ad_variant_id`, `scope`, plus the gold extras `spend_usd` and `qualifying_outcomes`;
  - `primary{name,value,unit,status}`;
  - `secondary{name,value,unit,status,operator,limit,meets_limit}`.
  - Status ∈ {confirmed, pending, unavailable, partial_window, projected}. Gold uses only confirmed (476) and pending (64), but the scored set will need `projected` for fixed-quote options and `unavailable` for blanks.
- `creative_recommendations_json`: `{ad_variant_id|null, element, proposed_change, reference?, reason?, source_id?}`.
- `comparisons_json`:
  - Analyzed: `{status:"analyzed", comparison_id, arms:[arm ids], varied:[str], held_fixed:[str], finding}`.
  - Proposed: `{status:"proposed", comparison_id:null, arms:[short names], varied, held_fixed, decision_rule}`, plus `estimated_cost_usd`, `available_for_test_usd`, `fits_budget` when prices are given, and `fits_deadline` **only** when a result deadline is given.
- `evidence_refs_json`: `{source_id, detail}`. Gold cites `case_XX` (budget, limit, cutoff), `scope_X` (eligibility, cap), each outcome and secondary report behind a metric, `ad-limit_X` used, a few `delivery_X`, plus `ab-test_X`, `video-segment_X` and `ad_X` (copy) when used.
- `rationale`: 22–43 words in gold. It is specific: names the ad and market, gives the key numbers, the guardrail verdict and why money is held back.

### 6.3 Ambiguities (current default in brackets)

1. Amounts as int or float. [Integers whenever all caps are whole, else 2 dp. Gold is always int.]
2. Whether decision_metrics include cap-0 eligible scopes. [Yes: gold case_03 includes Twin Cities with cap $0.] Ineligible scopes are excluded.
3. Primary `status` for fixed-quote options. [`projected`.]
4. `net_value` ranking: total or per dollar. [Per dollar of observed spend; case_12 says this explicitly.]
5. `max_confirmed_outcomes` ranking. [Outcomes per dollar, which equals count when spends are equal. Fixed quotes use the knapsack over projected counts.]
6. Rounding. [2 dp for rates and cost; `meets_limit` uses unrounded values with an inclusive operator.]
7. Extra keys (forecast, uncertainty bounds) are allowed ("Add forecasts, uncertainty bounds, or test feasibility fields when the request calls for them"). [Add `uncertainty` only when asked.]
8. Whether evidence_refs should list every metric report. [Yes, like gold. Probably helps the citation score, and costs only tokens.]
9. The rationale has to answer the **specific question** (e.g. "claims per $100", "pp cushion", "max late orders tolerated"). These computed answers must be correct. Gold puts them in the rationale and finding text.

### 6.4 Other submission artifacts

- `code.zip` contains the contents of `code/` at the zip root, including:
  - the runnable agent, evaluator and tools, prompts, the dependency manifest, `.env.example` and README;
  - **scored agent traces**;
  - `evaluation/evaluation.md` (one verdict per scored case_id, with reason and steps);
  - `evaluation/usage_report.md` (providers, models, calls, input/output tokens, totals, per-request averages, estimated cost, per-model breakdown).

  Exclude the dataset, venv, caches, `.env` and generated submissions. Do not put a zip inside the zip.
- `chat_transcript.zip` holds `log.txt` and `agent-trace.zip` at its root. `agent-trace.zip` contains `agent-trace/claude-code/<session>.jsonl` (from `~/.claude/projects/-home-aryan-hackerrank-orchestrate-december26/`), copied after the session closes and reviewed for secrets.
- `output.csv` must come from the solution run itself. No hand edits or row patches.

---

## 7. Request profile (500 scored)

- Objectives: cost_per_outcome 418, net_value 52, max_confirmed_outcomes 30. Secondary limits use `<=` in 490 cases and `>=` (audit floors) in 10. Campaigns have 16–20 cases each.
- Questions come in **pairs** (two cases per template instance with different data), giving about 274 distinct texts. Template families, by keyword:

| n | Family | What it tests |
| ---: | --- | --- |
| 44 | "most efficient qualified delivery … which breakdown matters" | Scope eligibility by OS/device; Simpson-style pooling |
| 40 | "Can we commit the last $X today?" | Minimum-confirmed-outcomes rule; pending vs final snapshots |
| 38 | "A past campaign report looks stronger … usable benchmark?" | Reference delivery is ineligible or outbound-clicks-only |
| 36 | "Which creative earns the next $X …" | Standard objective + guardrail |
| 34 | "performance deck credits one creative" | Misattributed planning-deck row |
| 34 | "additional spend … before the next operating cutoff" | Limit versioning and future windows |
| 30 | "credits a single creative edit … what can we claim / repeat?" | A/B isolation; repeat only in eligible scopes |
| 20 | "revise the next creative after a disappointing launch" | Conditional account note (settled zero ⇒ test) |
| 20 | "fund under the placement review … keep visible" | Creative requirement in the limit or question, checked against the media |
| 19 | "use <peer> to set an engagement target" | Peer benchmark comparability |
| 18 | "Review the A/B report … apply edit before next flight" | Test timing vs deadline |
| 18 | "next week's budget … test the second variant" | Shared caps in text, limit windows |
| 16 | "How should we split $X across two approved markets" | Proposed comparison must not change today |
| 12 | "X and the final result disagree" | Funnel vs qualifying outcome |
| ~85 | Bespoke (fixed booking quotes, signed contribution plus offer credit, audits, test pricing and readout deadlines, creative briefs from peers, video-window checks) | Mostly need LLM text extraction **and** media inspection |

- Requests with media dependence: at least 33 by limit reason, plus about 20 "keep visible" and about 12 "actual clip/still" cases.
- Requests needing an LLM to extract numbers from text: 26 by "$ terms" in the question, plus 26 by priced limit reasons, plus 40 by minimum-outcome rules.

---

## 8. Labeled samples: why each gold answer is right

(Gold amounts follow from caps after guardrail filtering. "cap" = remaining scope cap ∩ latest effective ad-limit.)

| Case | Why |
| --- | --- |
| 01 | Boston video is cheaper ($6) but 12% uninstalls > 10%, so Boston text ($9, 4%) gets its $55 ad-limit. Seattle video passes (1/30), so it gets the $110 scope cap. Seattle text's uninstall settles Jun 8, after the Jun 7 deadline, so it is not fundable. Unallocated $15. Opening test cites video-segment_02 (00:03–00:04). |
| 02 | Chicago's 30-request line comes from an ineligible scope. NYC: ad_05 ($2.74, 5%) gets $77. Chicago: ad_05 fails at 20%, so ad_04 ($3.95, 5%) gets $77. Unallocated $17. |
| 03 | Max outcomes. Twin Cities cap is $0. In Chicago the volume leader ad_08 has 4/23 late (17.4%), so it fails, and ad_06 (1/24) gets the $73 cap. |
| 04 | Boston is closed (cap 0). Seattle's cheapest ad_14 fails at 18.4%, so ad_16 ($3.94) gets $81. Pending ad_15 ($5.85) could not win even if it cleared. |
| 05 | Cheapest passing ad per market: W. Midlands ad_21 ($2.41) gets $87, London ad_23 ($3.50) gets $74. Claims per $100 = 22/53 = 41.51. |
| 06 | ad_27 passes in both markets, so the US gets its $74 cap and Canada the $86 budget remainder. Pooled cost: $105/37 = $2.84. |
| 07 | Cheapest passing per market, each at its cap. Combined households 26; transfer failures 2 of 28. |
| 08 | ad_36 at 1/16 = 6.25% ≤ 9% gets the $82 cap. Adding one return gives 12.5%, which fails. Delhi has no room. |
| 09 | Each market picks its own cheapest passing ad (CA ad_38 $3.28, NY ad_40 $4.29). One message is not forced on both markets. |
| 10 | ad_41 passes in both. CA reaches its $103 cap; TX takes the $74 remainder with $3 of room left. |
| 11 | Floor ≥ 92%: volume leader ad_48 is at 80% (−12 pp), so the NE goes to ad_47 (15/16). |
| 12 | Net value is ranked **per $** ($5.39 vs $4.70), so the Midwest fills first and the NE gets the remainder. |
| 13 | Nothing is fundable. The settled NE option fails; ad_56 is pending until Jan 20; the WC report arrives Jan 23, after the Jan 22 deadline. All $200 unallocated. |
| 14 | Floor ≥ 89%: the Pacific volume leader is at 80% and fails, so ad_59 (17/18) and East ad_60 (16/17) take their caps. |
| 15 | The historic area-B winner came from an ineligible audience and area A has a $0 cap, so only ad_63 can be funded. |
| 16 | London: ad_69's $30 ad-limit, then ad_70 fills the remaining $45 of the $75 scope cap, then W. Midlands $89. Greedy in CPO order. |
| 17 | ad_71's copy names one parlour (ad-limit $0 in the other city). Each city uses its own passing ad. |
| 18 | Both dealers pass the no-show limit (13/14, 12/13), so each gets its cap. |
| 19 | Chicago cap is 0. Atlanta's cheaper ad_84 has its substitution review pending, so ad_82 gets the $81 cap. |
| 20 | Same ad wins both scopes. Start→delivery rates 20/37 and 18/52 are reported, but ranking uses delivered orders. |
| 21 | Both clear the 10% ceiling. Cushions 4.12 / 4.44 pp. CA gets its cap, NY the remainder. |
| 22 | Install leader ad_98 loses on cost per first order. Colorado ad_97 is pending, so ad_100 is used. |
| 23 | LA cap 0. Orange County's volume winner has 19.35% cancellations, so ad_103 (1/22) is used. |
| 24 | A measured 0/30 passes. A blank (NULL) cannot clear the check. Both markets are filled. |
| 25 | `≥` is inclusive: 47/50 = 94% meets the floor. One fewer verified project gives 92% and fails. |
| 26 | Florida ad_120 ad-cap $25 → CA $87 → Florida ad_117 takes the $50 balance under the shared $105 state cap. |
| 27 | Net values $620 / $536 at $42 per unit. A reversal costs $42 each. Both at caps. |
| 28 | 1/21 = 4.76% passes. A second substitution gives 9.52% > 9%. |
| 29 | Mexico City is out of scope despite 27 verified publishes. NY cap is reached. Texas ad_132 (15/16) is the only fundable option. |
| 30 | Cheapest passing per market. Proposed copy test ("run the starter tests") with a primary + secondary decision rule. |
| 31 | ad_139 in both markets. NE fills its cap; WC has $7 of room left. |
| 32 | ab-test_32 changed **flavor and composition**, so the cup-count claim is not isolated. Fund the winning still; propose a matched 1-cup vs 2-cup test. |
| 33 | The Meesho peer bundles free delivery with a discount in a separate flight, so it is not a fair benchmark. Fund the client ad; test an approved delivery line. |
| 34 | Budget $0, no allocations. Video segments: the selector at 00:04–00:07.8 gets 5.28 CTA clicks per 100 playbacks vs 0.71 for the opening, so propose an opener test. |
| 35 | Cheaper ad_75 has a $0 cap, so ad_76 gets its $50 ad-limit and $20 stays unallocated. Reopening ad_75 would absorb the $20. |
| 636 | Cheaper ad_142 fails 6% (8.33%). ad_139 at its $90 cap leaves $60, and a 2×$25 test **fits**. |
| 637 | Same, but the $120 cap leaves $30 < $50, so the test **does not fit**: defer it. |

### Inferred general policy (validated 37/37 on allocations and unallocated amounts)

1. **Eligibility**: only scopes with this `case_id`, `eligible=1` and cap > 0 are fundable. Ineligible scopes and peer ads are never funded, but are cited when the question raises them.
2. **Cutoff**: use only rows with `reported_on ≤ as_of`, taking the latest valid snapshot. Anything pending at `as_of` is pending, and if it settles after `decision_deadline` it "cannot change today's booking".
3. **Provenance**: signed or final reconciliations beat cumulative snapshots. Dashboard placeholders, operational exports, planning-deck rows and outbound-click rows are never qualifying outcomes.
4. **Guardrail**: point estimate `num/den×100` with an **inclusive** operator. A pending or blank rate gives `meets_limit=null` and the ad is not funded. A measured 0 passes. **No conservative-bound gating appears in the gold** (case_02 funds 1/14 against an 8% limit).
5. **Primary ranking**:
   - `cost_per_outcome` asc;
   - `net_value` = (n×value − spend)/spend desc;
   - `max_confirmed_outcomes` = n/spend desc.

   Funnel metrics (CTR, installs, starts) never rank.
6. **Caps**: per (ad, scope), the cap is min(remaining scope cap, latest ad-limit with `effective_on ≤ as_of`). The scope cap is **shared** across ads in that scope. Future limits are ignored.
7. **Allocation**: greedy over all qualifying (ad, scope) pairs in primary order. Each pair takes min(ad-limit, scope room, budget left). Integer dollars. Unallocated = budget − Σ. **No "diminishing returns" haircut**: gold allocates past historical spend (case_01: $90 spent, $110 allocated).
8. **Request text overrides defaults**: minimum outcomes, per-ad signed contributions and offer credits, fixed booking quotes (choose a feasible bundle), shared caps, test prices, setup fees and readout dates, creative or slot requirements.
9. **Comparisons**:
   - Analyzed: real IDs, per-arm primary and secondary, which arms pass. A single element gets credit only if it is the only varied element; otherwise credit the whole ad.
   - Proposed: one variable; held_fixed lists audience, placement, offer and spend; decision_rule = "switch if primary improves AND secondary stays within the limit after both arms settle".
   - Test cost = Σ arm floors + one-time fees, compared with the budget left after rollout. `fits_deadline` appears only if a result date is given.
10. **Creative recommendations** appear only when asked or when the evidence ties to a creative element. They cite a timestamp, copy line or image detail with a `source_id`.
11. **Rationale**: 20–45 words that answer the question's specific computation.

---

## 9. Implications for Phase 1 (decisions that are yours)

- **D1. Guardrail gating.** Your spec says to judge small samples against a conservative bound. The gold uses the point estimate with an inclusive operator. I checked this: a 95% Wilson bound would reject **58 of the 59 gold-funded placements**, because cohorts of 14–50 cannot put an upper bound under an 8–14% limit. **I recommend the point estimate for gating and reporting the Wilson upper bound as an informational field.**
- **D2. Diminishing-returns cap.** The gold never haircuts below the caps. **I recommend not enforcing it**, and mentioning the scale-up in the rationale or the "what would change the plan" text when allocation exceeds historical spend.
- **D3. `insufficient_data ⇒ test-sized amount`.** The gold funds n≈14 arms fully. The only sample-size gate is an explicit minimum in the request. **I recommend using `compare_variants` verdicts only for claims (crediting an element or declaring an A/B winner), not for allocation sizing.**
- **D4. Where numbers come from.** The deterministic core already scores 37/37. The LLM's real value is in:
  - extracting request-specific rules from free text;
  - judging provenance text;
  - inspecting media against slot requirements;
  - writing comparisons, creative recommendations and rationale.

  So the model chooses tools and **supplies parameters** (e.g. `min_outcomes=9`, per-ad unit values, fixed options, an exclusion with a reason), a deterministic `plan_allocation` tool computes the amounts, and the validator recomputes them. The model never types a dollar figure that the gate has not reproduced.
- **D5. Runtime.** The `anthropic` SDK is not installed and `ANTHROPIC_API_KEY` is not set in this shell. I need a key in `.env`, permission to `pip install` into a project venv, and your budget ceiling for the full 500-case run.
