"""Tests for the pure month-by-month math behind search results."""

from __future__ import annotations

from datetime import date

import pytest

from core.metrics import add_months, first_sustained, indexed, month_range, shares, trailing_average

NOV, DEC = date(2019, 11, 1), date(2019, 12, 1)
JAN, FEB, MAR = date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)


def test_add_months_crosses_year_boundaries():
    assert add_months(JAN, -2) == NOV
    assert add_months(DEC, 1) == JAN
    assert add_months(JAN, 0) == JAN


def test_month_range_is_inclusive_and_crosses_years():
    assert month_range(NOV, FEB) == [NOV, DEC, JAN, FEB]
    assert month_range(FEB, JAN) == []


def test_share_divides_by_that_months_total_and_is_zero_without_one():
    matches = {JAN: 4, FEB: 1}
    totals = {JAN: 200, MAR: 50}   # FEB has no total; MAR has a total but no matches
    assert shares(matches, totals, [JAN, FEB, MAR]) == [0.02, 0.0, 0.0]


def test_trailing_average_uses_up_to_three_months():
    assert trailing_average([3.0, 6.0, 9.0, 12.0]) == [3.0, 4.5, 6.0, 9.0]


def test_indexed_starts_at_100_and_is_none_from_a_zero_start():
    assert indexed([0.02, 0.04, 0.01]) == pytest.approx([100.0, 200.0, 50.0])
    assert indexed([0.0, 0.5]) is None



def test_first_sustained_skips_a_stray_early_match():
    # tinyml: one 2008 title, then steady use from Jul 2019 (Oct 15 history check).
    monthly = {date(2008, 2, 1): 1, **{date(2019, m, 1): 1 for m in range(7, 13)}}
    assert first_sustained(monthly, 6) == date(2019, 7, 1)


def test_first_sustained_counts_twelve_months_from_the_start():
    assert first_sustained({date(2020, 1, 1): 3, date(2020, 12, 1): 3}, 6) == date(2020, 1, 1)
    assert first_sustained({date(2020, 1, 1): 3, date(2021, 1, 1): 3}, 6) is None   # 13 months


def test_first_sustained_is_none_without_enough_matches():
    assert first_sustained({}, 6) is None
