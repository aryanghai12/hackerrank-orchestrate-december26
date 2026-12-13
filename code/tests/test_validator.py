from datetime import date

import pytest

from agent.schemas import (
    ComparisonEntry,
    CreativeRecommendation,
    EvidenceRef,
    Exclusion,
    PlanSubmission,
)
from agent.schemas import TestPricing as Pricing
from guardrails.validator import check_allocation, repair_plan, validate_plan
from tests.factories import Builder
from tools.allocation import AllocationLine, AllocationResult, plan_allocation


@pytest.fixture
def world():
    b = Builder(budget=100.0)
    good_scope = b.scope(cap=60.0)
    closed_scope = b.scope(cap=None, eligible=False)
    ad_good, ad_bad, peer = b.ad(), b.ad(), b.ad(source="peer")
    b.delivery(good_scope, ad_good, spend=50.0, outcomes=10, sec=(1, 20))
    b.delivery(good_scope, ad_bad, spend=50.0, outcomes=20, sec=(5, 20))  # fails the 10% limit
    b.delivery(closed_scope, ad_good, spend=50.0, outcomes=30, sec=(1, 30))
    limit_id = b.limit(good_scope, ad_good, 40.0, date(2026, 5, 1), reason="Signed clearance.")
    test_scope = b.scope(cap=0.0)
    first, second = b.delivery(test_scope, ad_good, 1.0), b.delivery(test_scope, ad_bad, 1.0)
    b.arm("ab-test_t", "arm_01", first, changed="Changed the flavor and the cup count.")
    b.arm("ab-test_t", "arm_02", second, changed="Changed the flavor and the cup count.")
    b.label("Changed the flavor and the cup count.", text_type="ab_change", kind="multiple_elements",
            varied_elements=["flavor", "cup count"], single_element=False)
    ctx = b.build()
    return ctx, {"good": good_scope, "closed": closed_scope, "ad_good": ad_good, "ad_bad": ad_bad, "peer": peer,
                 "limit": limit_id}


def _plan(ctx, **kwargs):
    ctx.ledger.add(ctx.case_id, "test")
    base = {"allocation_id": "alloc-1", "rationale": "Fund the passing ad within its cap and hold the rest.",
            "evidence_refs": [EvidenceRef(source_id=ctx.case_id, detail="budget")]}
    return PlanSubmission(**{**base, **kwargs})


def _alloc(ctx, lines, unallocated=None):
    total = sum(line.amount_usd for line in lines)
    return AllocationResult("alloc-x", "greedy", lines, unallocated if unallocated is not None else 100.0 - total,
                            [], {})


def codes(gate):
    return {v.code for v in gate.violations}


def test_clean_plan_passes(world):
    ctx, ids = world
    allocation = plan_allocation(ctx)
    gate = validate_plan(ctx, _plan(ctx, allocation_id=allocation.allocation_id), allocation)
    assert gate.passed, gate.violations
    assert [(a.ad_id, a.amount_usd) for a in allocation.allocations] == [(ids["ad_good"], 40.0)]


@pytest.mark.parametrize(
    ("lines", "unallocated", "expected"),
    [
        ([("ad_good", "good", 120.0)], None, "budget_exceeded"),
        ([("ad_good", "good", 10.0)], 0.0, "unallocated_mismatch"),
        ([("ad_good", "good", -5.0)], None, "negative_allocation"),
        ([("ad_good", "closed", 10.0)], None, "ineligible_scope"),
        ([("peer", "good", 10.0)], None, "not_campaign_ad"),
        ([("ad_good", "good", 45.0)], None, "ad_limit_exceeded"),
        ([("ad_bad", "good", 10.0)], None, "unsupported_funding"),
        ([("ad_good", "good", 40.0), ("ad_bad", "good", 30.0)], None, "scope_cap_exceeded"),
    ],
)
def test_allocation_checks(world, lines, unallocated, expected):
    ctx, ids = world
    alloc = _alloc(ctx, [AllocationLine(ids[a], ids[s], amt, "test") for a, s, amt in lines], unallocated)
    assert expected in {v.code for v in check_allocation(ctx, alloc)}


def test_projected_lines_skip_settled_result_check(world):
    ctx, ids = world
    alloc = _alloc(ctx, [AllocationLine(ids["ad_bad"], ids["good"], 10.0, "fixed quote", "projected")])
    assert "unsupported_funding" not in {v.code for v in check_allocation(ctx, alloc)}


def test_exclusion_must_cite_retrieved_evidence(world):
    ctx, ids = world
    plan = _plan(ctx, exclusions=[Exclusion(ad_id=ids["ad_good"], scope_id=ids["good"], reason_code="request_rule",
                                            evidence_ids=["ad-limit_999"], note="x")])
    assert "exclusion_unsupported" in codes(validate_plan(ctx, plan, plan_allocation(ctx)))


def test_creative_exclusion_needs_limit_and_inspection(world):
    ctx, ids = world
    ctx.ledger.add(ids["limit"], "get_spend_limits")
    exclusion = Exclusion(ad_id=ids["ad_good"], scope_id=ids["good"], reason_code="creative_requirement_unmet",
                          evidence_ids=[ids["limit"]], note="front view only")
    plan = _plan(ctx, exclusions=[exclusion])
    assert "exclusion_unsupported" in codes(validate_plan(ctx, plan, plan_allocation(ctx)))
    ctx.ledger.add(ids["ad_good"], "inspect_creative")
    exclusion.evidence_ids.append(ids["ad_good"])
    assert "exclusion_unsupported" not in codes(validate_plan(ctx, _plan(ctx, exclusions=[exclusion]),
                                                              plan_allocation(ctx)))
    stated_in_question = Exclusion(ad_id=ids["ad_good"], scope_id=ids["good"], reason_code="creative_requirement_unmet",
                                   evidence_ids=[ctx.case_id, ids["ad_good"]], note="question requires a front view")
    assert "exclusion_unsupported" not in codes(validate_plan(ctx, _plan(ctx, exclusions=[stated_in_question]),
                                                              plan_allocation(ctx)))


def test_citations(world):
    ctx, ids = world
    unknown = _plan(ctx, evidence_refs=[EvidenceRef(source_id="outcome-report_404", detail="made up")])
    assert "unknown_citation" in codes(validate_plan(ctx, unknown, plan_allocation(ctx)))
    unseen = _plan(ctx, evidence_refs=[EvidenceRef(source_id=ids["good"], detail="never retrieved")])
    assert "unretrieved_citation" in codes(validate_plan(ctx, unseen, plan_allocation(ctx)))
    empty = _plan(ctx, evidence_refs=[])
    assert "no_citations" in codes(validate_plan(ctx, empty, plan_allocation(ctx)))


def _comparison(**kwargs):
    base = {"status": "analyzed", "comparison_id": "ab-test_t", "arms": ["arm_01", "arm_02"],
            "varied": ["flavor", "cup count"], "held_fixed": ["audience"], "finding": "x"}
    return ComparisonEntry(**{**base, **kwargs})


def test_analyzed_comparison_checks(world):
    ctx, _ = world
    not_retrieved = _plan(ctx, comparisons=[_comparison()])
    assert "bad_comparison" in codes(validate_plan(ctx, not_retrieved, plan_allocation(ctx)))
    ctx.ledger.add("ab-test_t", "get_comparison")
    assert validate_plan(ctx, _plan(ctx, comparisons=[_comparison()]), plan_allocation(ctx)).passed
    wrong_arms = _plan(ctx, comparisons=[_comparison(arms=["arm_01", "arm_09"])])
    assert "bad_comparison" in codes(validate_plan(ctx, wrong_arms, plan_allocation(ctx)))
    overclaim = _plan(ctx, comparisons=[_comparison(varied=["cup count"])])
    assert "element_overclaim" in codes(validate_plan(ctx, overclaim, plan_allocation(ctx)))


def test_proposed_comparison_checks(world):
    ctx, _ = world
    proposed = {"status": "proposed", "arms": ["current", "edit"], "varied": ["opening"], "held_fixed": ["audience"]}
    with_id = PlanSubmission.model_validate({**_plan(ctx).model_dump(), "comparisons": [
        {"comparison_id": "ab-test_t", "decision_rule": "r", **proposed}]})
    assert with_id.comparisons[0].comparison_id is None  # normalised: a proposed test has no recorded ID
    assert "bad_comparison" not in codes(validate_plan(ctx, with_id, plan_allocation(ctx)))
    bad_test = _plan(ctx, comparisons=[ComparisonEntry(comparison_id=None, decision_rule="r", price_test_id="test-9",
                                                       **proposed)])
    assert "bad_price_test" in codes(validate_plan(ctx, bad_test, plan_allocation(ctx)))
    no_rule = validate_plan(ctx, _plan(ctx, comparisons=[ComparisonEntry(comparison_id=None, **proposed)]),
                            plan_allocation(ctx))
    assert "missing_decision_rule" in codes(no_rule)
    assert no_rule.passed  # soft only


def test_missing_price_test_is_soft(world):
    ctx, _ = world
    ctx.rules = ctx.rules.model_copy(update={"test_pricing": Pricing(per_arm_media_usd=20.0)})
    entry = ComparisonEntry(status="proposed", comparison_id=None, arms=["a", "b"], varied=["x"], held_fixed=["y"],
                            decision_rule="r")
    gate = validate_plan(ctx, _plan(ctx, comparisons=[entry]), plan_allocation(ctx))
    assert "missing_price_test" in codes(gate) and gate.passed


def test_creative_recommendation_checks(world):
    ctx, ids = world
    foreign = _plan(ctx, creative_recommendations=[CreativeRecommendation(ad_variant_id="ad_404", element="e",
                                                                          proposed_change="c")])
    assert "bad_creative_ad" in codes(validate_plan(ctx, foreign, plan_allocation(ctx)))
    bad_source = _plan(ctx, creative_recommendations=[CreativeRecommendation(
        ad_variant_id=ids["ad_good"], element="e", proposed_change="c", source_id="video-segment_404")])
    assert "unknown_citation" in codes(validate_plan(ctx, bad_source, plan_allocation(ctx)))


def test_rationale_length(world):
    ctx, _ = world
    assert "rationale_too_short" in codes(validate_plan(ctx, _plan(ctx, rationale="Too short."), plan_allocation(ctx)))
    long_gate = validate_plan(ctx, _plan(ctx, rationale="word " * 95), plan_allocation(ctx))
    assert "rationale_too_long" in codes(long_gate) and long_gate.passed


def test_repair_plan_removes_unsupported_parts(world):
    ctx, ids = world
    plan = _plan(ctx,
                 evidence_refs=[EvidenceRef(source_id=ctx.case_id, detail="ok"),
                                EvidenceRef(source_id="outcome-report_404", detail="bad")],
                 exclusions=[Exclusion(ad_id=ids["ad_good"], scope_id=ids["good"], reason_code="request_rule",
                                       evidence_ids=[], note="x")],
                 comparisons=[_comparison(comparison_id="ab-test_404")],
                 creative_recommendations=[CreativeRecommendation(ad_variant_id=None, element="e",
                                                                  proposed_change="c", source_id="ad_404")])
    repaired = repair_plan(ctx, plan)
    assert [r.source_id for r in repaired.evidence_refs] == [ctx.case_id]
    assert repaired.exclusions == [] and repaired.comparisons == [] and repaired.creative_recommendations == []
    assert validate_plan(ctx, repaired, plan_allocation(ctx)).passed


def test_requirement_decisions_are_mandatory_and_become_exclusions():
    from agent.schemas import RequirementDecision

    b = Builder(budget=100.0)
    scope = b.scope(cap=80.0)
    side, front = b.ad(), b.ad()
    b.delivery(scope, side, spend=20.0, outcomes=10, sec=(0, 10))   # cheaper
    b.delivery(scope, front, spend=40.0, outcomes=10, sec=(0, 10))
    req = b.limit(scope, side, 80.0, date(2026, 5, 1), reason="The slot requires forward-facing footage.")
    b.label("The slot requires forward-facing footage.", text_type="limit_reason", kind="creative_requirement",
            requirement_text="The slot requires forward-facing footage.")
    ctx = b.build()
    ctx.ledger.add(side, "inspect_creative")
    ctx.ledger.add(req, "manifest")  # the manifest lists every requirement it asks the model to decide
    undecided = _plan(ctx)
    assert "requirement_undecided" in codes(validate_plan(ctx, undecided, plan_allocation(ctx)))
    decided = _plan(ctx, requirement_decisions=[RequirementDecision(
        requirement_id=req, ad_id=side, scope_id=scope, meets=False, evidence_ids=[side], note="side profile")]
    ).with_requirement_exclusions()
    allocation = plan_allocation(ctx, exclusions=decided.exclusions)
    assert [(a.ad_id, a.amount_usd) for a in allocation.allocations] == [(front, 80.0)]
    assert validate_plan(ctx, decided, allocation).passed
