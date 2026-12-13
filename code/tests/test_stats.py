import math

import pytest

from tools import stats


def test_wilson_known_values():
    low, high = stats.wilson_interval(5, 10)
    assert low == pytest.approx(0.2366, abs=1e-4)
    assert high == pytest.approx(0.7634, abs=1e-4)


def test_wilson_zero_successes_has_positive_upper_bound():
    low, high = stats.wilson_interval(0, 10)
    assert low == 0.0
    assert high == pytest.approx(0.2775, abs=1e-4)


def test_wilson_empty_trials_is_uninformative():
    assert stats.wilson_interval(0, 0) == (0.0, 1.0)


def test_newcombe_difference_contains_point_estimate():
    diff, low, high = stats.newcombe_difference(12, 100, 4, 100)
    assert diff == pytest.approx(0.08)
    assert low < diff < high
    assert low > 0  # clearly different proportions


def test_rate_ratio_interval():
    ratio, low, high = stats.rate_ratio_interval(40, 100.0, 20, 100.0)
    assert ratio == pytest.approx(2.0)
    assert low < 2.0 < high
    assert low == pytest.approx(2.0 * math.exp(-stats.Z95 * math.sqrt(1 / 40 + 1 / 20)))


def test_prob_best_rate_is_seeded_and_sums_to_one():
    first = stats.prob_best_rate([(30, 100.0), (30, 100.0)], seed=1)
    second = stats.prob_best_rate([(30, 100.0), (30, 100.0)], seed=1)
    assert first == second
    assert sum(first) == pytest.approx(1.0)
    assert 0.4 < first[0] < 0.6


def test_prob_lowest_proportion_prefers_lower_rate():
    probs = stats.prob_lowest_proportion([(2, 100), (20, 100)])
    assert probs[0] > 0.99


@pytest.mark.parametrize(
    ("arm1", "arm2", "verdict"),
    [
        ((5, 100.0), (50, 100.0), "insufficient_data"),  # an arm below the minimum outcome count
        ((60, 100.0), (20, 100.0), "clear_winner"),
        ((33, 100.0), (25, 100.0), "likely_winner"),
        ((30, 100.0), (29, 100.0), "inconclusive"),
    ],
)
def test_compare_outcome_rates_verdicts(arm1, arm2, verdict):
    assert stats.compare_outcome_rates(arm1, arm2).verdict == verdict


def test_compare_outcome_rates_rejects_zero_exposure():
    assert stats.compare_outcome_rates((20, 0.0), (20, 10.0)).verdict == "insufficient_data"


def test_verdict_requires_interval_and_probability():
    assert stats._verdict(1.1, 2.0, 0.97) == "clear_winner"
    assert stats._verdict(0.5, 0.9, 0.97) == "clear_winner"
    assert stats._verdict(0.9, 1.5, 0.97) == "likely_winner"  # interval spans 1
    assert stats._verdict(0.9, 1.5, 0.5) == "inconclusive"


def test_outcomes_needed_per_arm_decreases_with_effect_size():
    small, large = stats.outcomes_needed_per_arm(0.1), stats.outcomes_needed_per_arm(0.5)
    assert small > large > 0
    with pytest.raises(ValueError):
        stats.outcomes_needed_per_arm(0.0)


def test_trials_needed_two_proportions_textbook_value():
    assert stats.trials_needed_two_proportions(0.10, 0.15) == pytest.approx(686, abs=2)
    with pytest.raises(ValueError):
        stats.trials_needed_two_proportions(0.2, 0.2)
