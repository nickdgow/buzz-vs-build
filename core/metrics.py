"""Pure month-by-month math for search results.

Spec: docs/specs/2026-10-07-search-design.md, section 2 ("Monthly rows",
"Headline tiles"). No database access, so every rule is easy to test by hand.
"""

from __future__ import annotations

from datetime import date


def add_months(month: date, n: int) -> date:
    """The first of the month n months after `month` (n may be negative)."""
    index = month.year * 12 + month.month - 1 + n
    return date(index // 12, index % 12 + 1, 1)


def month_range(first: date, last: date) -> list[date]:
    """Every first-of-month from first to last, inclusive; empty if first > last."""
    months = []
    month = first
    while month <= last:
        months.append(month)
        month = add_months(month, 1)
    return months


def shares(matches: dict[date, int], totals: dict[date, int], months: list[date]) -> list[float]:
    """Matches ÷ that month's total, per month; 0 when the total is 0 or missing."""
    return [matches.get(m, 0) / totals[m] if totals.get(m) else 0.0 for m in months]


def trailing_average(values: list[float], window: int = 3) -> list[float]:
    """Average of each value and up to window − 1 values before it."""
    averages = []
    for i in range(len(values)):
        recent = values[max(0, i - window + 1): i + 1]
        averages.append(sum(recent) / len(recent))
    return averages


def indexed(values: list[float]) -> list[float] | None:
    """Each value ÷ the first × 100, so the series starts at 100; None if the first is 0."""
    if not values or values[0] == 0:
        return None
    return [v / values[0] * 100 for v in values]


def first_sustained(monthly: dict[date, int], need: int) -> date | None:
    """The first month whose 12 months (it and the 11 after) hold at least `need` matches.

    Skips stray early matches (one 2008 title for a 2019 term); None if never reached.
    """
    months = sorted(m for m, n in monthly.items() if n > 0)
    for i, start in enumerate(months):
        horizon = add_months(start, 11)
        if sum(monthly[m] for m in months[i:] if m <= horizon) >= need:
            return start
    return None

