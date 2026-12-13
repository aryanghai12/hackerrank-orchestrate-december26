"""Small, dependency-free statistics for comparison claims and test sizing.

These numbers back *claims* (which arm won, whether a lift is credible). Per the project decision they never
gate allocations: the secondary limit is judged on the point estimate, as the client contract states it.
"""

from __future__ import annotations

import math
import random
from dataclasses import asdict, dataclass
from statistics import NormalDist

Z95 = 1.959963984540054
MIN_OUTCOMES_PER_ARM = 10


def wilson_interval(successes: int, trials: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for a proportion, as fractions in [0, 1]."""
    if trials <= 0:
        return 0.0, 1.0
    p = successes / trials
    denom = 1 + z * z / trials
    centre = p + z * z / (2 * trials)
    half = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials))
    return max(0.0, (centre - half) / denom), min(1.0, (centre + half) / denom)


def newcombe_difference(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float, float]:
    """Difference p1 - p2 with Newcombe's hybrid score interval (method 10)."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson_interval(k1, n1)
    l2, u2 = wilson_interval(k2, n2)
    diff = p1 - p2
    lower = diff - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    upper = diff + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return diff, lower, upper


def rate_ratio_interval(c1: int, e1: float, c2: int, e2: float, z: float = Z95) -> tuple[float, float, float]:
    """Ratio of outcome rates per dollar (arm 1 / arm 2) with a log-normal interval. Needs c1, c2 > 0."""
    ratio = (c1 / e1) / (c2 / e2)
    se = math.sqrt(1 / c1 + 1 / c2)
    return ratio, ratio * math.exp(-z * se), ratio * math.exp(z * se)


def prob_best_rate(arms: list[tuple[int, float]], draws: int = 4000, seed: int = 7) -> list[float]:
    """P(each arm has the highest outcomes-per-dollar), Gamma(count + 0.5) posterior per arm (Jeffreys)."""
    rng = random.Random(seed)
    wins = [0] * len(arms)
    for _ in range(draws):
        samples = [rng.gammavariate(count + 0.5, 1.0) / exposure for count, exposure in arms]
        wins[samples.index(max(samples))] += 1
    return [w / draws for w in wins]


def prob_lowest_proportion(arms: list[tuple[int, int]], draws: int = 4000, seed: int = 7) -> list[float]:
    """P(each arm has the lowest underlying rate), Beta(k + 0.5, n - k + 0.5) posterior per arm."""
    rng = random.Random(seed)
    wins = [0] * len(arms)
    for _ in range(draws):
        samples = [rng.betavariate(k + 0.5, n - k + 0.5) for k, n in arms]
        wins[samples.index(min(samples))] += 1
    return [w / draws for w in wins]


@dataclass
class RateComparison:
    ratio_arm1_vs_arm2: float | None
    ci_low: float | None
    ci_high: float | None
    prob_best: list[float]
    verdict: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def compare_outcome_rates(arm1: tuple[int, float], arm2: tuple[int, float], seed: int = 7) -> RateComparison:
    """Compare outcomes per dollar (the inverse of cost per outcome) between two arms."""
    (c1, e1), (c2, e2) = arm1, arm2
    if min(c1, c2) < MIN_OUTCOMES_PER_ARM or e1 <= 0 or e2 <= 0:
        return RateComparison(None, None, None, [], "insufficient_data")
    ratio, low, high = rate_ratio_interval(c1, e1, c2, e2)
    best = prob_best_rate([arm1, arm2], seed=seed)
    return RateComparison(round(ratio, 4), round(low, 4), round(high, 4), best, _verdict(low, high, max(best)))


def _verdict(low: float, high: float, top_prob: float) -> str:
    if (low > 1 or high < 1) and top_prob >= 0.95:
        return "clear_winner"
    if top_prob >= 0.8:
        return "likely_winner"
    return "inconclusive"


def outcomes_needed_per_arm(relative_lift: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Expected qualifying outcomes per arm to detect a rate ratio of (1 + lift) with a two-sided test."""
    if relative_lift <= 0:
        raise ValueError("relative_lift must be positive")
    z_total = NormalDist().inv_cdf(1 - alpha / 2) + NormalDist().inv_cdf(power)
    ratio = 1 + relative_lift
    return math.ceil(z_total**2 * (1 + 1 / ratio) / math.log(ratio) ** 2)


def trials_needed_two_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Per-arm sample size for a two-sided two-proportion z-test."""
    if p1 == p2:
        raise ValueError("p1 and p2 must differ")
    z_a, z_b = NormalDist().inv_cdf(1 - alpha / 2), NormalDist().inv_cdf(power)
    p_bar = (p1 + p2) / 2
    num = z_a * math.sqrt(2 * p_bar * (1 - p_bar)) + z_b * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil(num**2 / (p1 - p2) ** 2)
