"""12-month momentum and the category table's signal labels (categories design, Nov 4).

Momentum is the change in a topic's 3-month average share between the last month
of data and the same month a year earlier. Every label compares it with how the
87 typical topics moved over the same months, never with zero.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median, quantiles

from core.verdict import MIN_MARKET_TERMS


@dataclass(frozen=True)
class Cuts:
    """The typical topics' 20th percentile, median, and 80th percentile for one side."""

    low: float
    median: float
    high: float


def momentum(then: float, now: float) -> float | None:
    """Change in share from a year earlier; None when there was no share then (a new topic)."""
    return None if not then else now / then - 1


def cuts(values: list[float]) -> Cuts:
    """The 20th percentile, median, and 80th percentile of the typical topics' momentum."""
    deciles = quantiles(values, n=10)
    return Cuts(deciles[1], median(values), deciles[7])


def side_state(value: float | None, c: Cuts) -> str:
    """'rising' above the typical 80th percentile, 'fading' below the 20th, else 'normal'."""
    if value is None:
        return "new"
    if value > c.high:
        return "rising"
    if value < c.low:
        return "fading"
    return "normal"


def percentile(value: float, typical: list[float]) -> float:
    """The share of typical topics whose momentum is below value (0 to 1)."""
    return sum(v < value for v in typical) / len(typical)


def signal(talk_state: str, build_state: str, thin: bool, quiet: bool = False) -> str:
    """The row's label from the two sides' states; New and Thin data come first.

    Relative words (outpacing, lagging): the typical topic itself moved this year.
    A quiet topic (too little HN talk to compare) is labeled on building alone,
    so its talk state, including no talk a year ago, is ignored.
    """
    if quiet:
        talk_state = "normal"
    if "new" in (talk_state, build_state):
        return "New this year"
    if thin:
        return "Thin data"
    if talk_state == build_state == "rising":
        return "Outpacing on both"
    if talk_state == build_state == "fading":
        return "Lagging on both"
    if talk_state == "rising":
        return "Talk outpacing"
    if build_state == "rising":
        return "Building outpacing"
    if talk_state == "fading":
        return "Talk lagging"
    if build_state == "fading":
        return "Building lagging"
    return "Typical"


def gap_size(talk: float, build: float) -> float:
    """How far talk and building pull apart in size: |ln(1 + talk) - ln(1 + build)|.

    Ranks the story and gap cards (Nov 5 review: percentiles hid how big a gap was).
    """
    # A share that fell to zero is momentum -1.0, where log1p is undefined: floor it just above.
    return abs(math.log1p(max(talk, -0.999)) - math.log1p(max(build, -0.999)))


def strength(talk_pct: float, build_pct: float) -> float:
    """How far the stronger side sits from typical; sorts a category's table."""
    return max(abs(talk_pct - 0.5), abs(build_pct - 0.5))


def beyond(value: float, others: list[float]) -> str | None:
    """"high" or "low" when `value` is beyond 9 in 10 of the typical topics, else None.

    High: at least 90% of `others` are strictly below it; low: at least 90% strictly
    above. Ties never count. None with fewer than MIN_MARKET_TERMS others.
    """
    if len(others) < MIN_MARKET_TERMS:
        return None
    below = sum(o < value for o in others)
    above = sum(o > value for o in others)
    if below * 10 >= 9 * len(others):
        return "high"
    if above * 10 >= 9 * len(others):
        return "low"
    return None
