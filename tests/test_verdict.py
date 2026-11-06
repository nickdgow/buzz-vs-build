"""Tests for the verdict rule, on hand-built results and references (no files)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from core.metrics import month_range
from core.query import parse_query
from core.search import MonthRow, RepoMatch, SearchResult
from core.verdict import (RefMonth, Reference, evidence_reasons, typical_building_growth,
                          typical_ratio, typical_series,
                          verdict)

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


def test_talk_ahead_at_exactly_nine_in_ten():
    v = verdict(topic(19), reference())          # 18 of 20 effects are lower
    assert v.kind == "talk_ahead"
    assert v.talk_rank == pytest.approx(0.9)
    assert v.effect == pytest.approx(19 / 10.5)
    assert (v.ahead, v.usable, v.first_start, v.last_start) == (13, 13, START, date(2021, 1, 1))
    assert v.compared == 20


def test_building_ahead_at_exactly_nine_in_ten():
    v = verdict(topic(2), reference())           # 18 of 20 effects are higher
    assert v.kind == "building_ahead"
    assert v.building_rank == pytest.approx(0.9)
    assert v.ahead == 0


@pytest.mark.parametrize("k", [10, 18, 3.5])
def test_typical_in_between(k):
    assert verdict(topic(k), reference()).kind == "typical"


def test_ties_count_in_neither_rank_and_are_not_ahead():
    v = verdict(topic(19), reference())          # term19 has the same effect
    assert v.talk_rank + v.building_rank == pytest.approx(0.95)
    assert verdict(topic(10.5), reference()).ahead == 0   # equal to the market: not ahead


def test_short_range_under_twelve_starts():
    end = date(2022, 11, 1)                      # 11 starts with 24 months to go
    assert verdict(topic(19, end), reference(end=end)).kind == "short_range"


def test_twelve_starts_is_enough():
    end = date(2022, 12, 1)
    v = verdict(topic(19, end), reference(end=end))
    assert (v.kind, v.usable) == ("talk_ahead", 12)


def test_short_range_comes_before_missing_reference():
    assert verdict(topic(19, date(2022, 11, 1)), None).kind == "short_range"


def test_no_market_when_reference_missing():
    assert verdict(topic(19), None).kind == "no_market"


def test_not_enough_evidence_lists_every_reason():
    result = topic(19, hn_start_stories=5, gh_end_repos=5, top_repo_share=0.6)
    v = verdict(result, reference())
    assert v.kind == "not_enough_evidence"
    assert v.reasons == ("thin_hn", "thin_repos", "concentrated")
    assert v.gh_growth == pytest.approx(0.34)


def test_missing_index_is_a_reason():
    result = topic(19)
    result = replace(result, months=tuple(replace(r, hn_index=None) for r in result.months))
    assert evidence_reasons(result) == ("missing_index",)


def test_not_enough_history_when_talk_starts_late():
    v = verdict(topic(19, zero_until=date(2020, 2, 1)), reference())   # 11 usable starts
    assert v.kind == "not_enough_history"


def test_reference_term_with_thin_talk_is_dropped():
    ref = reference()
    thin = {m: replace(r, hn_stories=9, hn_avg=1000.0 if m == END else 1.0)
            for m, r in ref_term(1).items()}                 # 27 stories per window
    v = verdict(topic(19), Reference({**ref.terms, "thin": thin}))
    assert (v.kind, v.talk_rank) == ("talk_ahead", pytest.approx(0.9))   # 18/20, not 18/21


def test_start_with_fewer_than_20_market_terms_is_dropped():
    terms = reference().terms
    terms["term1"] = ref_term(1, silent={START})    # window ending Jan 2020 is empty
    v = verdict(topic(19), Reference(terms))
    assert (v.usable, v.first_start) == (12, date(2020, 2, 1))


def test_no_market_when_fewer_than_20_reference_effects():
    # 10 terms usable at every start, 10 only at the first 7 starts, 10 only at the
    # last 7: every start has 20 usable terms, but only 10 terms reach 12 starts.
    late = {date(2020, m, 1) for m in range(6, 13)} | {date(2021, 1, 1)}
    early = {date(2020, m, 1) for m in range(1, 7)}
    terms = {f"all{k}": ref_term(k) for k in range(1, 11)}
    terms |= {f"early{k}": ref_term(k, silent=late) for k in range(1, 11)}
    terms |= {f"late{k}": ref_term(k, silent=early) for k in range(1, 11)}
    assert verdict(topic(19), Reference(terms)).kind == "no_market"


def test_toggle_switches_the_market_to_all_pushes():
    ref = reference(gh_all_end=2.0)                   # included-mode market median 5.25
    left_out = verdict(topic(19), ref)
    included = verdict(topic(19, include_automated=True), ref)
    assert left_out.effect == pytest.approx(19 / 10.5)
    assert included.effect == pytest.approx(19 / 5.25)
    assert included.talk_rank == pytest.approx(1.0)


def test_own_term_is_left_out_of_market_and_ranks():
    # topic() searches "topic"; a market term with that exact query must not count.
    terms = {**reference().terms, "topic": ref_term(1000)}
    v = verdict(topic(19), Reference(terms))
    assert v.compared == 20
    assert v.effect == pytest.approx(19 / 10.5)           # market median without "topic"
    assert (v.kind, v.talk_rank) == ("talk_ahead", pytest.approx(0.9))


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
