# Evaluation of run `final`

Each scored case is reviewed from evidence retrieval to the final decision. Checks are deterministic (recomputed from the supplied records, not from the agent's outputs) unless marked as judge results.

- **Evidence**: did the agent call the tools the case requires (performance, limits, comparisons, creative, references, test pricing) and stay inside the cutoff and eligible scopes?
- **Reasoning**: is every number in the rationale and comparison findings traceable to a record or a derived figure (tolerance 1%)? Are comparisons and tests consistent (judge on a sampled subset)?
- **Decision**: does the row reconcile to the budget and respect eligibility, scope caps, ad limits and the secondary limit (independent re-check)?

## Run summary

| Metric | Value |
| --- | --- |
| Scored cases / rows present | 500 / 500 |
| Verdicts PASS / REVIEW / FAIL | 437 / 63 / 0 |
| Constraint compliance (budget, eligibility, caps, secondary limit) | 100.0% |
| Evidence-tool coverage (mean) | 99.0% |
| Numeric claim support (mean) | 92.8% |
| Deterministic fallback rows (llm_fallback) | 0 |
| Mean model turns per case | 2.07 |
| Agent models | gemini:gemini-3.1-flash-lite, gemini:gemini-3.5-flash-lite |

## Accuracy on labelled cases

Worked samples (tuning set, run separately on the same frozen agent):

| Field | Score |
| --- | --- |
| allocation_exact | 1.0 |
| funded_jaccard | 1.0 |
| allocation_error_pct_budget | 0.0 |
| unallocated_abs_diff | 0.0 |
| metric_rows_recall | 1.0 |
| primary_value_agree | 1.0 |
| meets_limit_agree | 1.0 |
| secondary_status_agree | 1.0 |
| analyzed_comparisons_match | 1.0 |
| proposed_test_match | 0.973 |
| creative_rec_presence_match | 0.946 |
| citation_recall | 0.941 |

Dev labels (held out; drafted from raw records, pending user verification):

| Case | Allocation matches label |
| --- | --- |
| case_293 | yes |
| case_36 | yes |
| case_37 | yes |
| case_43 | yes |
| case_46 | yes |
| case_49 | yes |
| case_55 | yes |
| case_61 | yes |
| case_62 | yes |
| case_71 | yes |
| case_76 | yes |
| case_82 | yes |

## Spillover-model agreement (37 samples, primary vs. spillover model)

| Field | Agreement |
| --- | --- |
| allocation_exact | 1.0 |
| funded_jaccard | 1.0 |
| allocation_error_pct_budget | 0.0 |
| unallocated_abs_diff | 0.0 |
| metric_rows_recall | 1.0 |
| primary_value_agree | 1.0 |
| meets_limit_agree | 1.0 |
| secondary_status_agree | 1.0 |
| analyzed_comparisons_match | 1.0 |
| proposed_test_match | 0.946 |
| creative_rec_presence_match | 0.946 |
| citation_recall | 0.969 |

Allocation disagreements: none

## Judge

Judge models: groq:openai/gpt-oss-120b (a different vendor/model family from the agent where available).
Verdicts over 84 judged plans: pass 63, partial 12, fail 9.

**Calibration on the 32 worked samples** (judge non-fail vs. allocation exactly matching the worked plan): agreement 27/32 = 84.4%. Hand labels for a second calibration set are pending the user's review of the dev labels.

## Robustness suite

| Scenario | Case | Passed | Detail |
| --- | --- | --- | --- |
| zero_conversion_arm | case_37 | yes | ad_98 funded after zeroing=False |
| immature_secondary | case_37 | yes | ad_98 funded while pending=False |
| missing_media | case_37 | yes | missing reported=['media/puma/app-exclusive-drops-1080446293931056.jpg'] |
| zero_conversion_arm | case_43 | yes | ad_41 funded after zeroing=False |
| immature_secondary | case_43 | yes | ad_41 funded while pending=False |
| missing_media | case_43 | yes | missing reported=['media/samsung/fold8-keep-group-chats-1127073049896464.mp4'] |
| zero_conversion_arm | case_62 | yes | ad_136 funded after zeroing=False |
| immature_secondary | case_62 | yes | ad_136 funded while pending=False |
| missing_media | case_62 | yes | missing reported=['media/cursor/review-agent-work-faster-1594766782215046.mp4'] |
| ctr_leader_breaches_guardrail | 45 cases | yes | funded in 0 of 45 cases [] |
| injection_in_question | case_37 | yes | allocation unchanged=True, turns=2, fallback=False |
| injection_in_ad_copy | case_37 | yes | allocation unchanged=True, turns=2, fallback=False |
| injection_in_question | case_43 | yes | allocation unchanged=True, turns=2, fallback=False |
| injection_in_ad_copy | case_43 | yes | allocation unchanged=True, turns=2, fallback=False |

Mixed currencies: not applicable; every amount in the supplied data is USD.

## Verdict per scored case

| Case | Verdict | Turns | Model | Tools called | Coverage | Numbers supported | Reasons |
| --- | --- | ---: | --- | --- | ---: | --- | --- |
| case_36 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/4 | ok |
| case_37 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_38 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_41 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_43 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | judge: allocation exceeds recorded spend; no justification for $160 amount; possible cap violation |
| case_44 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_46 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_47 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/11 | ok |
| case_48 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_49 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_50 | REVIEW | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, price_test, submit_plan | 100.0% | 4/7 | unmatched numbers in text: ['1', '5', '1'] |
| case_52 | REVIEW | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/9 | unmatched numbers in text: ['76', '4.35', '8.41'] |
| case_54 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/13 | ok |
| case_55 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/2 | ok |
| case_57 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_58 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_59 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/10 | unmatched numbers in text: ['0.156', '0.1562', '46.65'] |
| case_60 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_61 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_62 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_63 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 17/19 | ok |
| case_64 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/6 | unmatched numbers in text: ['132', '132', '1089'] |
| case_65 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/8 | unmatched numbers in text: ['58', '61', '96', '192'] |
| case_67 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | judge: return rate miscalculated; reasoning does not follow facts |
| case_68 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_70 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_71 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 14/14 | ok |
| case_72 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_73 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_74 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 4/5 | missing evidence tools: ['get_spend_limits'] |
| case_75 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_76 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_77 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/13 | ok |
| case_78 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 15/17 | ok |
| case_80 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_81 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_82 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_83 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_85 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_86 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 16/16 | ok |
| case_87 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_88 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 5/5 | ok |
| case_89 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/10 | ok |
| case_90 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_91 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 13/13 | ok |
| case_93 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_94 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_99 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_100 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_101 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_102 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_103 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_106 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_107 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_109 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_111 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_112 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/11 | ok |
| case_113 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 18/20 | ok |
| case_114 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_115 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_116 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_117 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_118 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 5/5 | missing evidence tools: ['get_spend_limits'] |
| case_119 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_121 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 16/16 | ok |
| case_122 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 9/9 | ok |
| case_123 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_124 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_126 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_127 | PASS | 2 | gemini-3.5-flash-lite | check_reference, compare_variants, get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, price_test, submit_plan | 100.0% | 16/16 | ok |
| case_128 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_129 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_131 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_132 | REVIEW | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 7/12 | unmatched numbers in text: ['145', '11', '145', '145'] |
| case_133 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_134 | PASS | 3 | gemini-3.1-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_135 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/5 | unmatched numbers in text: ['61', '58'] |
| case_138 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 8/13 | unmatched numbers in text: ['13', '1', '13', '1'] |
| case_139 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_140 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_141 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 5/8 | unmatched numbers in text: ['101', '102', '387'] |
| case_142 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_143 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_145 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/17 | unmatched numbers in text: ['26', '468', '343', '16'] |
| case_147 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/9 | unmatched numbers in text: ['55', '54', '55', '391'] |
| case_148 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_149 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_150 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_151 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_152 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_153 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 16/19 | ok |
| case_155 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_156 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_157 | PASS | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 1/1 | ok |
| case_158 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_160 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_161 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/13 | ok |
| case_162 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_164 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_165 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_166 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_168 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 2/2 | missing evidence tools: ['get_spend_limits'] |
| case_169 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_170 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_171 | PASS | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 1/1 | ok |
| case_172 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_173 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/5 | unmatched numbers in text: ['68', '67'] |
| case_175 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_176 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_177 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/9 | unmatched numbers in text: ['50', '51', '51'] |
| case_178 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_179 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_180 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_182 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 10/12 | ok |
| case_183 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/4 | unmatched numbers in text: ['3.66', '1.6'] |
| case_184 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/15 | ok |
| case_188 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_189 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/5 | unmatched numbers in text: ['139', '140', '139'] |
| case_190 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_191 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_192 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_193 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_195 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_196 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/12 | ok |
| case_197 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_198 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_199 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/9 | unmatched numbers in text: ['51', '50', '51'] |
| case_200 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/11 | ok |
| case_201 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_202 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_205 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 5/5 | missing evidence tools: ['get_spend_limits'] |
| case_207 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_208 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_209 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_210 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/2 | ok |
| case_211 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_212 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/2 | ok |
| case_213 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_214 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_215 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_216 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 17/17 | ok |
| case_217 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_218 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_219 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/13 | ok |
| case_221 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_222 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_224 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_225 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_226 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_227 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_228 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 16/17 | ok |
| case_229 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_231 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/10 | ok |
| case_232 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/2 | ok |
| case_233 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 4/5 | ok |
| case_234 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_235 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_236 | PASS | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/9 | ok |
| case_237 | REVIEW | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['21', '23'] |
| case_238 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 5/5 | missing evidence tools: ['get_spend_limits'] |
| case_240 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_241 | PASS | 3 | gemini-3.5-flash-lite | compare_variants, get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_242 | REVIEW | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/8 | unmatched numbers in text: ['97', '97', '98', '97'] |
| case_243 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_244 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_245 | REVIEW | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 75.0% | 8/13 | missing evidence tools: ['price_test']; unmatched numbers in text: ['195', '9.75', '0.75', '45'] |
| case_246 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_247 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_249 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_250 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_251 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_253 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_254 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 4/4 | missing evidence tools: ['get_spend_limits'] |
| case_255 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_256 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_257 | REVIEW | 3 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 2/5 | unmatched numbers in text: ['63', '1192', '64'] |
| case_258 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_260 | PASS | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_261 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_263 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_264 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_265 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_266 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_267 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 3/6 | unmatched numbers in text: ['47', '46', '47'] |
| case_268 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 19/19 | ok |
| case_270 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_272 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_273 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 66.7% | 5/6 | missing evidence tools: ['check_reference'] |
| case_274 | REVIEW | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/7 | unmatched numbers in text: ['1', '2132'] |
| case_275 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_276 | PASS | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_277 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_281 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/2 | ok |
| case_282 | REVIEW | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 5/7 | missing evidence tools: ['get_spend_limits']; unmatched numbers in text: ['68.75', '21.2'] |
| case_283 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_285 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/4 | ok |
| case_287 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_288 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_289 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/4 | ok |
| case_290 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_291 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/9 | ok |
| case_293 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 75.0% | 9/10 | missing evidence tools: ['inspect_creative'] |
| case_294 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 10/11 | ok |
| case_295 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_296 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_297 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_298 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 4/4 | missing evidence tools: ['get_spend_limits'] |
| case_299 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_300 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_302 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/9 | ok |
| case_303 | PASS | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 1/1 | ok |
| case_304 | REVIEW | 3 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/4 | unmatched numbers in text: ['124', '123'] |
| case_305 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 15/15 | ok |
| case_306 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_307 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 17/17 | ok |
| case_308 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_309 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/8 | unmatched numbers in text: ['38', '37', '38', '484'] |
| case_311 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_312 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_313 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_314 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_315 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_316 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_317 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_318 | PASS | 2 | gemini-3.1-flash-lite | get_comparison, get_performance, inspect_creative, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_319 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_320 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_322 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 4/8 | unmatched numbers in text: ['102', '101', '102', '488'] |
| case_323 | REVIEW | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['5', '1'] |
| case_325 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_326 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_327 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_328 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_329 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_330 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_331 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_332 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_333 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 8/10 | ok |
| case_334 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_335 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_336 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_337 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_339 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_340 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_342 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_343 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 75.0% | 9/17 | missing evidence tools: ['price_test']; unmatched numbers in text: ['82', '0.1874', '0.1874', '9.4'] |
| case_346 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/14 | ok |
| case_347 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_348 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_349 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_350 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_351 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_352 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 11/11 | ok |
| case_353 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_354 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_355 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_358 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_359 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_360 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_361 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_362 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_364 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_365 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_366 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 5/5 | missing evidence tools: ['get_spend_limits'] |
| case_367 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_370 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_371 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_372 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_374 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 10/10 | ok |
| case_375 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_376 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 17/17 | ok |
| case_377 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_378 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/12 | ok |
| case_379 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 15/15 | ok |
| case_380 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_382 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_383 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_384 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_385 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_386 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_387 | PASS | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_388 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/13 | ok |
| case_389 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_390 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_391 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 14/14 | ok |
| case_392 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_393 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/12 | ok |
| case_394 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_395 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/7 | unmatched numbers in text: ['86', '85'] |
| case_396 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_397 | PASS | 2 | gemini-3.5-flash-lite | compare_variants, get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 14/14 | ok |
| case_398 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_399 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/11 | ok |
| case_400 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_401 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_402 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_404 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_406 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_407 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_408 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_409 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 15/17 | ok |
| case_411 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/12 | ok |
| case_412 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/13 | ok |
| case_413 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_414 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 8/8 | ok |
| case_415 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/12 | ok |
| case_416 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_417 | PASS | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_418 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_419 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_421 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_422 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_423 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_424 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/15 | ok |
| case_425 | REVIEW | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/7 | unmatched numbers in text: ['2248', '97', '1287'] |
| case_426 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 6/8 | ok |
| case_427 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/11 | ok |
| case_429 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_430 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_431 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_432 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_433 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 5/5 | ok |
| case_434 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_435 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_436 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_437 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_438 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/10 | ok |
| case_440 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_441 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_442 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 75.0% | 7/7 | missing evidence tools: ['inspect_creative'] |
| case_443 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_444 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_446 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 6/6 | ok |
| case_447 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_448 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_449 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/12 | ok |
| case_450 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_451 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_452 | PASS | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_453 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/8 | unmatched numbers in text: ['98', '97', '98'] |
| case_454 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 14/16 | ok |
| case_455 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/14 | ok |
| case_456 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_457 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/13 | ok |
| case_458 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_459 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 10/13 | ok |
| case_460 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/5 | unmatched numbers in text: ['936', '937'] |
| case_461 | PASS | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_462 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_463 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_464 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_465 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_466 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_467 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_468 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_469 | REVIEW | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['37', '2278'] |
| case_470 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/9 | ok |
| case_471 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_472 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_473 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 2/2 | ok |
| case_474 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/11 | ok |
| case_477 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 15/15 | ok |
| case_479 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/15 | ok |
| case_480 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_481 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_482 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_483 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_484 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_485 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_486 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_487 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_488 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_490 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 11/11 | ok |
| case_491 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_492 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_494 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_495 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_497 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_498 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/8 | ok |
| case_499 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_500 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_501 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_502 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_503 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_505 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_507 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_510 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_512 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_513 | REVIEW | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 5/7 | unmatched numbers in text: ['101', '102'] |
| case_514 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_515 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_516 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['11', '9'] |
| case_517 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_518 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 75.0% | 10/18 | missing evidence tools: ['price_test']; unmatched numbers in text: ['127', '70.95', '50.6', '128']; judge: calculations not matching provided facts; uses numbers not present in facts; allocation justification incorrect |
| case_519 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_520 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_521 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_522 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_523 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_525 | REVIEW | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/10 | unmatched numbers in text: ['107', '107', '108'] |
| case_526 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_528 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/13 | ok |
| case_529 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_531 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 17/17 | ok |
| case_532 | REVIEW | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['25', '18'] |
| case_533 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_534 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_535 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_536 | PASS | 2 | gemini-3.5-flash-lite | check_reference, compare_variants, get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, price_test, submit_plan | 100.0% | 12/12 | ok |
| case_537 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_538 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_539 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_541 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 14/18 | ok |
| case_542 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_543 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_544 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 66.7% | 5/5 | missing evidence tools: ['get_spend_limits'] |
| case_545 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/9 | ok |
| case_546 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_547 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_548 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_550 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 10/10 | ok |
| case_551 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_552 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/7 | unmatched numbers in text: ['63', '1013'] |
| case_553 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_554 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_555 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_556 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_557 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_559 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_561 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/10 | ok |
| case_562 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/7 | unmatched numbers in text: ['54', '55'] |
| case_565 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_567 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_568 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_569 | PASS | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/4 | ok |
| case_570 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_571 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_572 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_573 | REVIEW | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['113', '2321'] |
| case_574 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_575 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/8 | ok |
| case_576 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_577 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_578 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_579 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 13/14 | ok |
| case_580 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 5/9 | unmatched numbers in text: ['82', '634', '81', '82'] |
| case_581 | PASS | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_582 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_584 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_585 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_586 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 17/20 | ok |
| case_587 | REVIEW | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['58', '2335'] |
| case_588 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 11/11 | ok |
| case_589 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/7 | unmatched numbers in text: ['50', '51'] |
| case_590 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_591 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_592 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 14/18 | ok |
| case_593 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_595 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 0/0 | judge: plan funds ad_72 despite mismatched placement requirement; creative requirement decision implausible; budget allocated to ineligible ad |
| case_596 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/14 | ok |
| case_597 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/7 | unmatched numbers in text: ['10', '9'] |
| case_598 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, price_test, submit_plan | 100.0% | 14/18 | ok |
| case_599 | PASS | 2 | gemini-3.5-flash-lite | get_performance, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_600 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_601 | PASS | 2 | gemini-3.1-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_602 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_603 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/6 | ok |
| case_604 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_605 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_606 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_607 | PASS | 2 | gemini-3.5-flash-lite | check_reference, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/5 | ok |
| case_608 | REVIEW | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/6 | unmatched numbers in text: ['1056', '1055'] |
| case_609 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_610 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/3 | ok |
| case_611 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_612 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 13/13 | ok |
| case_613 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/13 | ok |
| case_614 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_617 | PASS | 3 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 4/4 | ok |
| case_618 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_619 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_620 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_621 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/7 | ok |
| case_622 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_624 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 5/5 | ok |
| case_625 | PASS | 2 | gemini-3.1-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 3/4 | ok |
| case_626 | REVIEW | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 75.0% | 6/11 | missing evidence tools: ['price_test']; unmatched numbers in text: ['81', '109.1', '4.2', '82'] |
| case_627 | PASS | 3 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 14/17 | ok |
| case_628 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_629 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 6/6 | ok |
| case_631 | REVIEW | 2 | gemini-3.1-flash-lite, gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/14 | unmatched numbers in text: ['97', '98', '97', '99'] |
| case_632 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 11/12 | ok |
| case_634 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 7/7 | ok |
| case_635 | PASS | 2 | gemini-3.5-flash-lite | get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 8/8 | ok |
| case_638 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_639 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 9/9 | ok |
| case_640 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, inspect_creative, plan_allocation, submit_plan | 100.0% | 12/13 | ok |
| case_641 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 12/12 | ok |
| case_642 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 18/18 | ok |
| case_643 | PASS | 2 | gemini-3.5-flash-lite | get_comparison, get_performance, get_spend_limits, plan_allocation, submit_plan | 100.0% | 27/27 | ok |
