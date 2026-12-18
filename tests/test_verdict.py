"""Tests for the verdict rule, on hand-built results and references (no files)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from core.metrics import month_range
from core.query import parse_query
from core.search import MonthRow, RepoMatch, SearchResult
from core.verdict import (RefMonth, Reference, evidence_reasons, typical_building_growth,
                          typical_changes, typical_keep_shares, typical_ratio,
                          typical_series)

START, END = date(2020, 1, 1), date(2023, 1, 1)   # 37 months: 13 starts with 24 months to END
KS = range(1, 21)                                  # 20 reference terms; market median 10.5


def ref_term(k: float, end: date = END, months=None, silent=(), gh_all_end: float = 1.0) -> dict:
    """A term whose ratio is k at every start: HN average k at `end`, 1 elsewhere.

    `silent` months have no HN stories, so 3-month windows ending near them are
    thin. gh_all_end sets gh_avg_all at `end`, so the included-mode ratio is
    k / gh_all_end.
    """
    return {m: RefMonth(hn_stories=0 if m in silent else 100,
                        hn_avg=k if m == end else 1.0, gh_avg=1.0,
                        gh_avg_all=gh_all_end if m == end else 1.0)
            for m in (months or month_range(START, end))}


def reference(ks=KS, end: date = END, **kwargs) -> Reference:
    return Reference({f"term{k}": ref_term(k, end, **kwargs) for k in ks})


def topic(k: float, end: date = END, zero_until: date | None = None, **changes) -> SearchResult:
    """A well-evidenced result whose ratio is k at every start."""
    months = tuple(
        MonthRow(month=m, hn_stories=100, gh_pushes=100, hn_share=0.01, gh_share=0.01,
                 hn_avg=0.0 if zero_until and m <= zero_until else (k if m == end else 1.0),
                 gh_avg=1.0, hn_index=100.0, gh_index=100.0, signal_to_code=None)
        for m in month_range(START, end))
    result = SearchResult(
        query=parse_query("topic"), start=START, end=end, months=months,
        hn_growth=0.1, gh_growth=0.34, signal_to_code_now=1.0, notes=(),
        hn_start_stories=100, hn_end_stories=100, gh_start_pushes=100, gh_end_pushes=100,
        gh_start_repos=100, gh_end_repos=100, top_stories=(),
        top_repos=(RepoMatch(name="acme/top", pushes=10, url="https://github.com/acme/top"),),
        top_repo_share=0.1, include_automated=False, automated_repos=0, automated_share=None,
        automated_names=())
    return replace(result, **changes)


def test_missing_index_is_a_reason():
    result = topic(19)
    result = replace(result, months=tuple(replace(r, hn_index=None) for r in result.months))
    assert evidence_reasons(result) == ("missing_index",)


def test_typical_ratio_is_the_market_median_for_the_range():
    assert typical_ratio(topic(19), reference()) == pytest.approx(10.5)


def test_typical_ratio_leaves_out_own_term():
    terms = {**reference().terms, "topic": ref_term(1000)}
    assert typical_ratio(topic(19), Reference(terms)) == pytest.approx(10.5)


def test_typical_ratio_needs_a_reference_and_20_terms():
    assert typical_ratio(topic(19), None) is None
    assert typical_ratio(topic(19), reference(ks=range(1, 20))) is None   # 19 terms


def test_typical_ratio_follows_toggle():
    ref = reference(gh_all_end=2.0)
    assert typical_ratio(topic(19, include_automated=True), ref) == pytest.approx(5.25)
    assert typical_ratio(topic(19), ref) == pytest.approx(10.5)


MID = date(2022, 3, 1)


def test_typical_series_gives_the_market_median_at_each_month():
    # ref_term's ratio is k at END and 1 at every earlier month.
    assert typical_series(topic(19), reference(), [MID, END]) == {MID: 1.0, END: 10.5}


def test_typical_series_leaves_out_own_term_and_follows_toggle():
    terms = {**reference(gh_all_end=2.0).terms, "topic": ref_term(1000, gh_all_end=2.0)}
    assert typical_series(topic(19), Reference(terms), [END]) == {END: 10.5}
    assert typical_series(topic(19, include_automated=True), Reference(terms), [END]) == {
        END: pytest.approx(5.25)}


def test_typical_series_skips_months_without_20_terms():
    assert typical_series(topic(19), None, [END]) == {}
    assert typical_series(topic(19), reference(ks=range(1, 20)), [MID, END]) == {}


def growing_term(growth: float, start_gh: float = 1.0, all_end: float | None = None) -> dict:
    """A term whose building share grows by `growth` from START to END (gh_avg_all: all_end)."""
    end_gh = start_gh * (1 + growth)
    return {m: RefMonth(hn_stories=100, hn_avg=1.0, gh_avg=end_gh if m == END else start_gh,
                        gh_avg_all=(all_end if all_end is not None else end_gh) if m == END
                        else start_gh)
            for m in month_range(START, END)}


def test_typical_building_growth_is_the_median():
    # Taxonomy v2: the building-only card compares building growth with the typical topic's.
    terms = {f"term{k}": growing_term(k / 100) for k in range(1, 22)}   # median of 1..21% is 11%
    terms["silent"] = growing_term(5.0, start_gh=0.0)                  # zero start: skipped
    terms["topic"] = growing_term(10.0)                                # the topic's own term
    assert typical_building_growth(topic(1), Reference(terms)) == pytest.approx(0.11)


def test_typical_building_growth_follows_the_toggle():
    terms = {f"term{k}": growing_term(k / 100, all_end=3.0) for k in range(1, 22)}
    assert typical_building_growth(topic(1, include_automated=True), Reference(terms)) == \
        pytest.approx(2.0)


def test_typical_building_growth_needs_a_reference_and_20_terms():
    assert typical_building_growth(topic(1), None) is None
    terms = {f"term{k}": growing_term(k / 100) for k in range(1, 20)}   # 19 terms
    assert typical_building_growth(topic(1), Reference(terms)) is None


# Repos that stuck (docs/specs/2026-12-11-repos-that-stuck-design.md).
def cohort_reference(kept_shares, new_repos=100, extra=None) -> Reference:
    """Terms whose 2021 starts kept the given shares of 100 (or new_repos) new repos."""
    cohorts = {f"term{i}": {2021: (new_repos, round(share * new_repos))}
               for i, share in enumerate(kept_shares)}
    return Reference(terms={}, cohorts={**cohorts, **(extra or {})})


def test_typical_retention_is_the_median_share_per_start_year():
    from core.verdict import typical_retention
    shares = [i / 100 for i in range(10, 31)]                     # 21 terms, median 0.20
    assert typical_retention(topic(19), cohort_reference(shares)) == {2021: pytest.approx(0.20)}


def test_typical_retention_leaves_out_own_term_and_small_years():
    from core.verdict import typical_retention
    shares = [i / 100 for i in range(10, 30)]                     # 20 terms, median 0.195
    ref = cohort_reference(shares, extra={"topic": {2021: (100, 100)},     # its own term
                                          "small": {2021: (49, 49)}})       # under 50 new repos
    assert typical_retention(topic(19), ref) == {2021: pytest.approx(0.195)}


def test_typical_retention_needs_a_reference_and_20_terms():
    from core.verdict import typical_retention
    assert typical_retention(topic(19), None) == {}
    assert typical_retention(topic(19), cohort_reference([0.2] * 19)) == {}


def test_typical_changes_leaves_out_own_term_and_thin_talk():
    ref = Reference({"topic": ref_term(5), "a": ref_term(3), "thin": ref_term(2, silent=(START,))})
    talk, building = typical_changes(topic(19), ref, END)
    assert talk == [pytest.approx(2.0)]             # only "a": 3 / 1 - 1
    assert building == [pytest.approx(0.0), pytest.approx(0.0)]   # "a" and "thin"; own term out


def test_typical_changes_follow_the_automated_toggle():
    ref = Reference({"a": ref_term(3, gh_all_end=2.0)})
    _, building = typical_changes(topic(19, include_automated=True), ref, END)
    assert building == [pytest.approx(1.0)]         # gh_avg_all 2 / 1 - 1
    assert typical_changes(topic(19), None, END) == ([], [])


def test_typical_keep_shares_needs_min_new_repos():
    ref = Reference(terms={}, cohorts={"a": {2023: (100, 40)}, "b": {2023: (20, 10)},
                                       "topic": {2023: (100, 100)}})
    assert typical_keep_shares(topic(19), ref, 2023) == [pytest.approx(0.4)]
    assert typical_keep_shares(topic(19), None, 2023) == []
