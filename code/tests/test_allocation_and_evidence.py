from datetime import date

from agent.schemas import Exclusion, FixedLine, FixedOption, RequestRules, SharedCap, UnitValue
from tests.factories import AS_OF, Builder
from tools.allocation import plan_allocation
from tools.limits import limit_view
from tools.performance import meets_limit, pair_metrics


def _amounts(result):
    return sorted((a.ad_id, a.scope_id, a.amount_usd) for a in result.allocations)


def test_guardrail_breaker_is_not_funded_even_if_cheapest():
    b = Builder(budget=100.0)
    s = b.scope(cap=80.0)
    cheap, safe = b.ad(), b.ad()
    b.delivery(s, cheap, spend=40.0, outcomes=20, sec=(3, 20))  # 15% > 10%
    b.delivery(s, safe, spend=40.0, outcomes=10, sec=(1, 20))
    result = plan_allocation(b.build())
    assert _amounts(result) == [(safe, s, 80.0)] and result.unallocated_usd == 20.0


def test_ranking_uses_objective_not_clicks_and_fills_shared_scope_cap():
    b = Builder(budget=200.0)
    s = b.scope(cap=70.0)
    best, second = b.ad(), b.ad()
    b.delivery(s, best, spend=30.0, outcomes=10, sec=(0, 10))  # $3.00
    b.delivery(s, second, spend=40.0, outcomes=10, sec=(0, 10))  # $4.00
    limit_id = b.limit(s, best, 30.0, date(2026, 5, 1))
    result = plan_allocation(b.build())
    assert _amounts(result) == [(best, s, 30.0), (second, s, 40.0)]
    assert [a.binding for a in result.allocations] == [f"ad limit {limit_id}", "scope cap"]


def test_eligible_scope_without_cap_is_limited_by_ad_limit_and_budget():
    b = Builder(budget=90.0)
    uncapped = b.scope(cap=None)
    ad, other = b.ad(), b.ad()
    b.delivery(uncapped, ad, spend=20.0, outcomes=10, sec=(1, 10))  # exactly at the 10% limit: passes
    b.delivery(uncapped, other, spend=30.0, outcomes=10, sec=(0, 10))
    limit_id = b.limit(uncapped, ad, 50.0, date(2026, 5, 1))
    result = plan_allocation(b.build())
    assert [(a.ad_id, a.amount_usd, a.binding) for a in result.allocations] == [
        (ad, 50.0, f"ad limit {limit_id}"), (other, 40.0, "budget")]


def test_budget_binds_after_best_placement():
    b = Builder(budget=50.0)
    s1, s2 = b.scope(cap=40.0), b.scope(cap=40.0)
    ad = b.ad()
    b.delivery(s1, ad, spend=20.0, outcomes=10, sec=(0, 10))
    b.delivery(s2, ad, spend=30.0, outcomes=10, sec=(0, 10))
    assert _amounts(plan_allocation(b.build())) == sorted([(ad, s1, 40.0), (ad, s2, 10.0)])


def test_unfundable_reasons():
    b = Builder(budget=100.0)
    open_scope, closed, no_room = b.scope(), b.scope(eligible=False, cap=None), b.scope(cap=0.0)
    pending, peer, zero = b.ad(), b.ad(source="peer"), b.ad()
    b.delivery(open_scope, pending, spend=10.0, outcomes=5, sec=(None, 10), settles=date(2026, 5, 20))
    b.delivery(open_scope, peer, spend=10.0, outcomes=5, sec=(0, 10))
    b.delivery(open_scope, zero, spend=10.0, outcomes=0, sec=(0, 10))
    b.delivery(closed, zero, spend=10.0, outcomes=9, sec=(0, 10))
    b.delivery(no_room, zero, spend=10.0, outcomes=9, sec=(0, 10))
    result = plan_allocation(b.build())
    reasons = {(c.ad_id, c.scope_id): c.reason for c in result.candidates}
    assert result.allocations == []
    assert reasons[(pending, open_scope)] == "secondary metric pending at cutoff"
    assert reasons[(peer, open_scope)] == "peer ad, benchmark only"
    assert reasons[(zero, open_scope)] == "zero confirmed outcomes"
    assert reasons[(zero, no_room)] == "scope has no spend room"
    assert (zero, closed) not in reasons  # ineligible scopes are not candidates


def test_min_outcomes_rule_and_exclusions():
    b = Builder(budget=100.0)
    s = b.scope(cap=100.0)
    small, big = b.ad(), b.ad()
    b.delivery(s, small, spend=10.0, outcomes=5, sec=(0, 10))
    b.delivery(s, big, spend=40.0, outcomes=10, sec=(0, 10))
    ctx = b.build(RequestRules(min_confirmed_outcomes=9))
    assert _amounts(plan_allocation(ctx)) == [(big, s, 100.0)]
    excluded = plan_allocation(ctx, exclusions=[Exclusion(ad_id=big, scope_id=s, reason_code="request_rule",
                                                          evidence_ids=["x"], note="n")])
    assert excluded.allocations == [] and excluded.unallocated_usd == 100.0


def test_net_value_ranks_per_dollar_and_skips_negative_contribution():
    b = Builder(budget=100.0, objective="net_value", outcome_value=10.0)
    s1, s2 = b.scope(cap=50.0), b.scope(cap=50.0)
    ad, loser = b.ad(), b.ad()
    b.delivery(s1, ad, spend=20.0, outcomes=10, sec=(0, 10))  # net 80 -> 4.0 per $
    b.delivery(s2, ad, spend=50.0, outcomes=15, sec=(0, 10))  # net 100 -> 2.0 per $
    b.delivery(s1, loser, spend=50.0, outcomes=2, sec=(0, 10))  # net -30
    result = plan_allocation(b.build(RequestRules(unit_values=[UnitValue(ad_id=loser, value_usd=10.0)])))
    assert _amounts(result) == sorted([(ad, s1, 50.0), (ad, s2, 50.0)])
    assert any(c.reason == "non-positive net contribution" for c in result.candidates)


def test_shared_cap_uses_latest_effective_version():
    b = Builder(budget=200.0)
    s1, s2 = b.scope(cap=100.0), b.scope(cap=100.0)
    a1, a2 = b.ad(), b.ad()
    b.delivery(s1, a1, spend=10.0, outcomes=10, sec=(0, 10))
    b.delivery(s2, a2, spend=20.0, outcomes=10, sec=(0, 10))
    caps = [SharedCap(ad_ids=[a1, a2], cap_usd=150.0, effective_on=date(2026, 5, 1)),
            SharedCap(ad_ids=[a1, a2], cap_usd=110.0, effective_on=AS_OF),
            SharedCap(ad_ids=[a1, a2], cap_usd=50.0, effective_on=date(2026, 6, 1))]
    result = plan_allocation(b.build(RequestRules(shared_caps=caps)))
    assert sum(a.amount_usd for a in result.allocations) == 110.0


def test_fixed_quotes_choose_best_feasible_bundle():
    b = Builder(budget=120.0, objective="max_confirmed_outcomes")
    seattle, boston = b.scope(cap=80.0, region="Seattle"), b.scope(cap=64.0, region="Boston")
    video, text = b.ad(), b.ad()
    def line(ad: str, market: str, spend: float, outcomes: float, num: int, den: int) -> FixedLine:
        return FixedLine(ad_id=ad, market=market, spend_usd=spend, projected_outcomes=outcomes,
                         projected_secondary_numerator=num, projected_secondary_denominator=den)

    options = [
        FixedOption(name="video", lines=[line(video, "Seattle", 60, 12, 3, 20)]),
        FixedOption(name="text", lines=[line(text, "Boston", 60, 8, 1, 20)]),
        FixedOption(name="bundle", lines=[line(video, "Seattle", 42, 10, 1, 12), line(text, "Boston", 58, 7, 1, 18)]),
    ]
    result = plan_allocation(b.build(RequestRules(fixed_booking_options=options)))
    assert result.mode == "fixed_quotes"
    assert _amounts(result) == sorted([(video, seattle, 42.0), (text, boston, 58.0)])
    assert result.unallocated_usd == 20.0
    assert any("fails the limit" in note for note in result.notes)


def test_snapshot_selection_rules():
    b = Builder()
    s = b.scope()
    ad = b.ad()
    d = b.delivery(s, ad, spend=50.0, sec=(1, 20))
    b.outcome(d, 30, date(2026, 5, 3))
    dashboard = b.outcome(d, 40, date(2026, 5, 4), definition="Operational dashboard export.")
    signed = b.outcome(d, 25, date(2026, 5, 6), definition="Signed review replacing the cumulative snapshot.")
    late = b.outcome(d, 99, date(2026, 5, 11))
    b.label("Operational dashboard export.", text_type="measurement_definition", kind="operational_dashboard")
    b.label("Signed review replacing the cumulative snapshot.", text_type="measurement_definition",
            kind="signed_replacing")
    metrics = pair_metrics(b.build(), s, ad)
    assert metrics.outcomes == 25 and metrics.outcome_report_ids == [signed]
    rejected = {r["report_id"]: r["reason"] for r in metrics.rejected_snapshots}
    assert "dashboard" in rejected[dashboard] and "after cutoff" in rejected[late]


def test_pending_outcome_and_pooled_deliveries():
    b = Builder()
    s = b.scope()
    ad = b.ad()
    b.delivery(s, ad, spend=30.0, outcomes=6, sec=(1, 10))
    b.delivery(s, ad, spend=20.0, outcomes=4, sec=(0, 10))
    pooled = pair_metrics(b.build(), s, ad)
    assert (pooled.spend_usd, pooled.outcomes, pooled.secondary_numerator, pooled.secondary_denominator) == (
        50.0, 10, 1, 20)
    assert pooled.primary_value == 5.0 and pooled.meets_limit is True
    b2 = Builder()
    s2, ad2 = b2.scope(), b2.ad()
    b2.delivery(s2, ad2, spend=30.0, sec=(1, 10), settles=date(2026, 5, 15))
    pending = pair_metrics(b2.build(), s2, ad2)
    assert pending.primary_status == "pending" and pending.settles_after_deadline


def test_meets_limit_is_inclusive_for_both_operators():
    assert meets_limit(47, 50, ">=", 94.0) and not meets_limit(46, 50, ">=", 94.0)
    assert meets_limit(1, 10, "<=", 10.0) and not meets_limit(2, 10, "<=", 10.0)
    assert meets_limit(0, 30, "<=", 4.0)


def test_limit_versions_at_cutoff():
    b = Builder()
    s, ad = b.scope(), b.ad()
    provisional = b.limit(s, ad, 90.0, date(2026, 5, 1))
    signed = b.limit(s, ad, 80.0, date(2026, 5, 8))
    future = b.limit(s, ad, 40.0, date(2026, 5, 12), reported=date(2026, 5, 9))
    b.limit(s, ad, 10.0, date(2026, 5, 9), reported=date(2026, 5, 11))  # published after the cutoff
    view = limit_view(b.build(), s, ad)
    assert view.effective is not None and view.effective.limit_id == signed and view.cap_usd == 80.0
    assert [lim.limit_id for lim in view.superseded] == [provisional]
    assert [lim.limit_id for lim in view.future] == [future]


def test_price_test_rejects_prices_the_client_did_not_state():
    from tools.test_design import price_test

    b = Builder(budget=100.0)
    s, ad = b.scope(cap=50.0), b.ad()
    b.delivery(s, ad, spend=20.0, outcomes=10, sec=(0, 10))
    b.limit(s, ad, 50.0, date(2026, 5, 1), reason="Signed slot: $22 per arm and a $6 setup fee, slot on May 14.")
    ctx = b.build()
    plan_allocation(ctx)
    assert "error" in price_test(ctx, per_arm_usd=40.0, one_time_usd=20.0)
    ok = price_test(ctx, per_arm_usd=22.0, one_time_usd=6.0, slot_date="2026-05-14")
    assert ok["estimated_cost_usd"] == 50.0 and ok["available_for_test_usd"] == 50.0 and ok["fits_budget"] is True


def test_signed_note_contribution_beats_model_supplied_value():
    from agent.schemas import ContributionTerm
    from tools.text_labels import text_key

    note = "Signed terms for this full $100 booking. Contribution is $9.00 per qualifying order before incentive."
    b = Builder(budget=100.0, objective="net_value")
    s = b.scope(cap=100.0)
    good, weak = b.ad(), b.ad()
    b.delivery(s, good, spend=100.0, outcomes=20, sec=(0, 10))
    b.delivery(s, weak, spend=100.0, outcomes=25, sec=(0, 10))
    b.limit(s, good, 100.0, date(2026, 5, 1), reason=note)
    b.limit(s, weak, 100.0, date(2026, 5, 1), reason=note.replace("$9.00", "$4.00"))
    ctx = b.build()
    weak_note = note.replace("$9.00", "$4.00")
    ctx.contribution_terms = {text_key(note): ContributionTerm(contribution_per_outcome_usd=9.0),
                              text_key(weak_note): ContributionTerm(contribution_per_outcome_usd=4.0)}
    ctx.model_unit_values = [UnitValue(ad_id=good, value_usd=100.0), UnitValue(ad_id=weak, value_usd=100.0)]
    result = plan_allocation(ctx)
    assert [(a.ad_id, a.amount_usd) for a in result.allocations] == [(good, 100.0)]  # 20*9-100=80 > 25*4-100=0


def test_option_without_priced_lines_does_not_trigger_fixed_quote_mode():
    b = Builder(budget=100.0)
    s, ad = b.scope(cap=100.0), b.ad()
    b.delivery(s, ad, spend=20.0, outcomes=10, sec=(0, 10))
    result = plan_allocation(b.build(RequestRules(fixed_booking_options=[FixedOption(name="block", lines=[])])))
    assert result.mode == "greedy" and [(a.ad_id, a.amount_usd) for a in result.allocations] == [(ad, 100.0)]


def test_single_complete_booking_picks_the_best_whole_block():
    from tools.booking_constraints import single_complete_booking

    assert single_complete_booking("Book at most one complete block at its signed amount. No partial blocks.")
    assert single_complete_booking("AT&T can book just one activation block in Dallas.")
    assert not single_complete_booking("each unresolved checkout can add at most one misroute")
    b = Builder(budget=145.0, objective="max_confirmed_outcomes")
    s = b.scope(cap=None)
    big, efficient = b.ad(), b.ad()
    b.delivery(s, big, spend=414.16, outcomes=48, sec=(1, 20))
    b.delivery(s, efficient, spend=414.16, outcomes=64, sec=(1, 20))
    b.limit(s, big, 131.0, date(2026, 5, 1))
    b.limit(s, efficient, 62.0, date(2026, 5, 1))
    ctx = b.build()
    ctx.request = ctx.request.model_copy(update={"question": "Can book just one activation block. Which is best?"})
    result = plan_allocation(ctx)
    assert result.mode == "single_booking"
    assert [(a.ad_id, a.amount_usd) for a in result.allocations] == [(big, 131.0)]  # 15 projected vs 9
    assert result.unallocated_usd == 14.0
