"""Tests for the takeaways written from the numbers (report structure, Dec 17).

Spec: docs/specs/2026-12-17-report-structure-design.md ("Takeaway 01/02/03").
Every result and reference here is hand-built, so no data files are needed.
"""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

from core.metrics import add_months
from core.query import parse_query
from core.search import Cohort, MonthRow, RepoMatch, SearchResult
from core.takeaways import (SidePattern, pattern_phrase, side_patterns, stick_takeaway,
                            trend_takeaway, who_takeaway)
from core.verdict import Reference, RefMonth

START = date(2021, 5, 1)
N_MONTHS = 13                    # May 2021 – May 2022
N_TERMS = 25
# Each typical term's share at every month after the start, relative to the start:
# talk ×0.81–0.99 (changes −19% to −1%), building ×0.549–0.671 (−45% to −33%),
# so the typical topic's building change is −39% and talk did 1.5× better.
SPREAD = [0.9 + 0.2 * i / (N_TERMS - 1) for i in range(N_TERMS)]
TALK_LEVELS = [0.9 * s for s in SPREAD]
BUILD_LEVELS = [0.61 * s for s in SPREAD]


def plain(takeaway) -> str:
    """A takeaway's text with its pieces joined."""
    return "".join(text for text, _ in takeaway)


def months(n: int = N_MONTHS, start: date = START) -> list[date]:
    """n consecutive months from start."""
    return [add_months(start, i) for i in range(n)]


def make_result(talk: list[float], build: list[float], *, stories: int = 100,
                repos: int = 100, start: date = START, **changes) -> SearchResult:
    """A result whose talk and building indexes are given month by month (100 first).

    Every month has `stories` matched stories and `repos` repos in its 3-month window,
    so the start and end windows hold 3 × stories stories and `repos` repos.
    """
    rows = tuple(
        MonthRow(month=m, hn_stories=stories, gh_pushes=1000, hn_share=0.01, gh_share=0.01,
                 hn_avg=0.01 * t / 100, gh_avg=0.01 * b / 100, hn_index=t, gh_index=b,
                 signal_to_code=t / b if b else None, gh_repos=repos)
        for m, t, b in zip(months(len(talk), start), talk, build))
    result = SearchResult(
        query=parse_query("kubernetes"), start=start, end=rows[-1].month, months=rows,
        hn_growth=talk[-1] / 100 - 1, gh_growth=build[-1] / 100 - 1,
        signal_to_code_now=talk[-1] / build[-1] if build[-1] else None, notes=(),
        hn_start_stories=3 * stories, hn_end_stories=3 * stories,
        gh_start_pushes=3000, gh_end_pushes=3000, gh_start_repos=repos, gh_end_repos=repos,
        top_stories=(), top_repos=(), top_repo_share=None, include_automated=False,
        automated_repos=0, automated_share=None, automated_names=(), gh_range_repos=repos)
    return replace(result, **changes)


def flat_then(end: float, n: int = N_MONTHS) -> list[float]:
    """An index at 100 that moves straight to `end` from the second month on."""
    return [100.0] + [end] * (n - 1)


def make_reference(cohort_shares: list[float] | None = None, cohort_new: int = 200,
                   year: int = 2023) -> Reference:
    """25 typical terms over the test months, plus each term's cohort for `year`."""
    terms = {}
    for i in range(N_TERMS):
        series = {}
        for j, m in enumerate(months()):
            talk = 1.0 if j == 0 else TALK_LEVELS[i]
            build = 1.0 if j == 0 else BUILD_LEVELS[i]
            series[m] = RefMonth(hn_stories=100, hn_avg=0.01 * talk, gh_avg=0.01 * build,
                                 gh_avg_all=0.01 * build)
        terms[f"term{i:02d}"] = series
    shares = cohort_shares or [0.20 + 0.08 * i / (N_TERMS - 1) for i in range(N_TERMS)]
    cohorts = {f"term{i:02d}": {year: (cohort_new, round(share * cohort_new))}
               for i, share in enumerate(shares)}
    return Reference(terms, cohorts)


REF = make_reference()
K8S_LIKE = make_result(flat_then(61.0), flat_then(78.0))


# Takeaway 01: the trend --------------------------------------------------------------

def test_trend_describes_both_sides_and_the_typical_ratio():
    text = plain(trend_takeaway(K8S_LIKE, REF, building=False))
    assert text.startswith("Since May 2021, talk's share of Hacker News fell 39% "
                           "and building's share of GitHub fell 22%")
    assert "so building did 1.3× better than talk (typical topic: talk did 1.5× better)." in text


def test_moved_together_within_ten_percent():
    text = plain(trend_takeaway(make_result(flat_then(105.0), flat_then(100.0)), REF, False))
    assert text.startswith("Since May 2021, talk's share of Hacker News rose 5% and building's "
                           "share of GitHub held about steady (0%), so the two moved about "
                           "together.")


def test_held_about_steady_under_five_percent():
    text = plain(trend_takeaway(make_result(flat_then(90.0), flat_then(103.0)), REF, False))
    assert "building's share of GitHub held about steady (+3%)" in text
    assert "talk's share of Hacker News fell 10%" in text


def test_thin_talk_reports_counts_not_percent():
    result = make_result(flat_then(61.0), flat_then(78.0), hn_start_stories=10,
                         hn_end_stories=122)
    text = plain(trend_takeaway(result, REF, False))
    assert text.startswith("Since May 2021, talk went from 10 to 122 stories a quarter, too few "
                           "to measure its change and building's share of GitHub fell 22%.")
    assert "×" not in text
    assert "talk's share" not in text


def test_thin_building_reports_repos():
    result = make_result(flat_then(61.0), flat_then(78.0), gh_start_repos=12, gh_end_repos=1500)
    text = plain(trend_takeaway(result, REF, False))
    assert ("building went from 12 to 1,500 repos a quarter, too few to measure its change"
            in text)
    assert "×" not in text


def test_missing_index_says_cannot_compare():
    result = make_result(flat_then(61.0), flat_then(78.0))
    result = replace(result, months=(replace(result.months[0], hn_index=None),)
                     + result.months[1:])
    assert plain(trend_takeaway(result, REF, False)) == (
        "No talk or no building at the start of this range, so the two can't be compared. "
        "Try a later start.")


def test_no_pattern_when_thin():
    # Both sides far beyond every typical term, but talk rests on too few stories.
    result = make_result(flat_then(300.0), flat_then(200.0), hn_start_stories=10)
    assert "9 in 10" not in plain(trend_takeaway(result, REF, False))


def test_no_pattern_when_concentrated():
    result = make_result(flat_then(300.0), flat_then(200.0), top_repo_share=0.6)
    assert "9 in 10" not in plain(trend_takeaway(result, REF, False))


def test_pattern_needs_three_end_months():
    # Extreme only at the last month; ordinary at the two ends before it.
    talk = [100.0] + [90.0] * (N_MONTHS - 2) + [300.0]
    build = [100.0] + [61.0] * (N_MONTHS - 2) + [200.0]
    result = make_result(talk, build)
    assert "9 in 10" not in plain(trend_takeaway(result, REF, False))
    assert side_patterns(result, REF) == ()


def test_pattern_needs_enough_matches_at_the_earlier_ends():
    # Repos fall under MIN_REPOS in the window ending 2 months before the end.
    result = make_result(flat_then(90.0), flat_then(95.0))
    rows = list(result.months)
    rows[-3] = replace(rows[-3], gh_repos=10)
    assert side_patterns(replace(result, months=tuple(rows)), REF) == ()
    assert side_patterns(result, REF) == (SidePattern("build", "high", result.gh_growth),)


def test_verb_follows_the_sign():
    # Building fell 5%, but every typical term fell further: "held up better".
    text = plain(trend_takeaway(make_result(flat_then(90.0), flat_then(95.0)), REF, False))
    assert text.endswith(" Building held up better than for 9 in 10 everyday tech topics.")
    assert "Talk" not in text.split(". ", 1)[1]


def test_verb_low_and_fell():
    text = plain(trend_takeaway(make_result(flat_then(50.0), flat_then(61.0)), REF, False))
    assert "Talk fell further than for 9 in 10 everyday tech topics." in text


def test_both_sides_same_direction_one_sentence():
    text = plain(trend_takeaway(make_result(flat_then(150.0), flat_then(130.0)), REF, False))
    assert text.endswith(" Talk and building both grew faster than for 9 in 10 everyday "
                         "tech topics.")


def test_opposite_directions_two_sentences_building_first():
    text = plain(trend_takeaway(make_result(flat_then(50.0), flat_then(130.0)), REF, False))
    assert text.endswith(" Building grew faster than for 9 in 10 everyday tech topics. "
                         "Talk fell further than for 9 in 10 everyday tech topics.")


def test_never_more_than_nine_in_ten():
    # Far above every typical term (the 100th percentile) still reads "9 in 10".
    text = plain(trend_takeaway(make_result(flat_then(1000.0), flat_then(900.0)), REF, False))
    assert re.findall(r"(\d+) in 10\b", text) == ["9"]
    assert "every" not in text.replace("everyday", "")


def test_no_pattern_without_reference():
    text = plain(trend_takeaway(make_result(flat_then(150.0), flat_then(130.0)), None, False))
    assert "9 in 10" not in text
    assert "typical" not in text


def test_building_only_trend_names_typical_growth():
    stories = [9] * 12 + [0]                                   # 108 stories in the range
    result = make_result(flat_then(100.0), flat_then(115.0), hn_start_stories=27,
                         hn_end_stories=18)
    result = replace(result, months=tuple(replace(r, hn_stories=n)
                                          for r, n in zip(result.months, stories)))
    text = plain(trend_takeaway(result, REF, building=True))
    assert text.startswith("Building's share of GitHub pushes grew 15% since May 2021 "
                           "(typical topic: −39%). Hacker News talk is too thin to compare "
                           "(108 stories in this range).")
    assert text.endswith(" Building grew faster than for 9 in 10 everyday tech topics.")


def test_building_only_pattern_without_hn_index():
    result = make_result(flat_then(100.0), flat_then(115.0), hn_start_stories=0)
    result = replace(result, months=tuple(replace(r, hn_index=None) for r in result.months))
    text = plain(trend_takeaway(result, REF, building=True))
    assert "Building grew faster than for 9 in 10 everyday tech topics." in text


def test_building_only_no_pattern_when_thin_repos():
    result = make_result(flat_then(100.0), flat_then(115.0), gh_start_repos=10)
    assert "9 in 10" not in plain(trend_takeaway(result, REF, building=True))


def test_pieces_mark_the_sides():
    pieces = trend_takeaway(K8S_LIKE, REF, building=False)
    assert ("39%", "talk") in pieces
    assert ("22%", "build") in pieces
    assert {side for _, side in pieces} <= {None, "talk", "build"}


# side_patterns and pattern_phrase (shared with Home) ---------------------------------

def test_thin_talk_blocks_the_building_pattern_on_a_two_line_page():
    # One gate everywhere: any thin flag on a two-line page blocks both sides.
    result = make_result(flat_then(150.0), flat_then(130.0), hn_start_stories=10)
    assert side_patterns(result, REF) == ()
    assert "9 in 10" not in plain(trend_takeaway(result, REF, False))


def test_thin_repos_blocks_the_talk_pattern():
    result = make_result(flat_then(150.0), flat_then(130.0), gh_start_repos=10)
    assert side_patterns(result, REF) == ()
    assert "9 in 10" not in plain(trend_takeaway(result, REF, False))


def test_building_only_side_patterns_rate_building_alone():
    # Talk is thin and extreme, building extreme: only building's pattern counts.
    result = make_result(flat_then(300.0), flat_then(115.0), hn_start_stories=10)
    assert side_patterns(result, REF, building=True) == (
        SidePattern("build", "high", result.gh_growth),)
    assert side_patterns(replace(result, gh_start_repos=10), REF, building=True) == ()
    assert side_patterns(replace(result, top_repo_share=0.6), REF, building=True) == ()


def test_side_patterns_blocked_by_missing_index_or_concentration():
    result = make_result(flat_then(150.0), flat_then(130.0), top_repo_share=0.6)
    assert side_patterns(result, REF) == ()
    rows = result.months
    missing = replace(result, top_repo_share=None,
                      months=(replace(rows[0], gh_index=None),) + rows[1:])
    assert side_patterns(missing, REF) == ()


def test_side_patterns_need_three_months():
    result = make_result([100.0, 150.0], [100.0, 130.0])
    assert side_patterns(result, REF) == ()


def test_pattern_phrase_wording():
    up = SidePattern("talk", "high", 0.5)
    build_up = SidePattern("build", "high", 0.3)
    talk_down = SidePattern("talk", "low", -0.5)
    assert pattern_phrase((build_up,)) == ("building grew faster than for 9 in 10 everyday "
                                           "tech topics")
    assert pattern_phrase((up, build_up)) == ("talk and building both grew faster than for "
                                              "9 in 10 everyday tech topics")
    assert pattern_phrase((talk_down, build_up)) == (
        "building grew faster than for 9 in 10 everyday tech topics; "
        "talk fell further than for 9 in 10 everyday tech topics")
    assert pattern_phrase((SidePattern("build", "high", -0.05),)) == (
        "building held up better than for 9 in 10 everyday tech topics")
    assert pattern_phrase((SidePattern("talk", "low", 0.02),)) == (
        "talk grew less than for 9 in 10 everyday tech topics")
    assert pattern_phrase(()) == ""


def test_verb_never_contradicts_a_zero_percent():
    # +0.3% and −0.3% both read "0%": no "grew" or "fell".
    assert pattern_phrase((SidePattern("build", "high", 0.003),)).startswith(
        "building held up better than")
    assert pattern_phrase((SidePattern("talk", "low", -0.003),)).startswith(
        "talk grew less than")


def test_pattern_phrase_splits_when_verbs_differ():
    # Both high, but talk rose while building fell: one shared verb would overstate.
    phrase = pattern_phrase((SidePattern("talk", "high", 0.2), SidePattern("build", "high", -0.1)))
    assert phrase == ("building held up better than for 9 in 10 everyday tech topics; "
                      "talk grew faster than for 9 in 10 everyday tech topics")


# Takeaway 02: did it stick -----------------------------------------------------------

STICK_BASE = replace(K8S_LIKE, start=date(2021, 6, 1), end=date(2026, 5, 1))


def test_stick_describes_the_newest_judged_year_with_a_pattern():
    result = replace(STICK_BASE, cohorts=(Cohort(2021, 300, 90), Cohort(2023, 200, 78),
                                          Cohort(2024, 40, 30)))
    assert plain(stick_takeaway(result, REF, 2023)) == (
        "39% of the repos started in 2023 were still active a year later (typical topic: "
        "24%). A bigger share stuck than for 9 in 10 everyday tech topics.")


def test_stick_smaller_share():
    result = replace(STICK_BASE, cohorts=(Cohort(2023, 200, 20),))
    assert plain(stick_takeaway(result, REF, 2023)).endswith(
        " A smaller share stuck than for 9 in 10 everyday tech topics.")


def test_stick_pattern_needs_two_standard_errors():
    # 30% is above every typical term (20–28%), but on 60 repos the standard error is
    # 5.9 points: 6 points from the median is about 1 standard error, not 2.
    result = replace(STICK_BASE, cohorts=(Cohort(2023, 60, 18),))
    assert plain(stick_takeaway(result, REF, 2023)) == (
        "30% of the repos started in 2023 were still active a year later (typical topic: 24%).")


def test_stick_no_pattern_on_thin_data():
    # A qualifying cohort, but building rests on too few repos at the start.
    result = replace(STICK_BASE, cohorts=(Cohort(2023, 200, 78),), gh_start_repos=10)
    assert plain(stick_takeaway(result, REF, 2023)) == (
        "39% of the repos started in 2023 were still active a year later (typical topic: 24%).")
    thin_talk = replace(STICK_BASE, cohorts=(Cohort(2023, 200, 78),), hn_start_stories=10)
    assert "9 in 10" not in plain(stick_takeaway(thin_talk, REF, 2023))


def test_stick_building_only_ignores_thin_talk():
    result = replace(STICK_BASE, cohorts=(Cohort(2023, 200, 78),), hn_start_stories=10)
    assert plain(stick_takeaway(result, REF, 2023, building=True)).endswith(
        " A bigger share stuck than for 9 in 10 everyday tech topics.")
    thin = replace(result, gh_start_repos=10)
    assert "9 in 10" not in plain(stick_takeaway(thin, REF, 2023, building=True))


def test_stick_skips_years_with_too_few_new_repos():
    result = replace(STICK_BASE, cohorts=(Cohort(2022, 100, 30), Cohort(2023, 40, 30)))
    assert plain(stick_takeaway(result, REF, 2023)).startswith(
        "30% of the repos started in 2022 were still active a year later.")


def test_stick_none_without_a_judged_year():
    result = replace(STICK_BASE, cohorts=(Cohort(2024, 300, 90), Cohort(2025, 300, 90)))
    assert stick_takeaway(result, REF, 2023) is None
    assert stick_takeaway(replace(STICK_BASE, cohorts=(Cohort(2023, 30, 10),)), REF, 2023) is None
    assert stick_takeaway(replace(STICK_BASE, cohorts=()), REF, 2023) is None


def test_stick_without_reference_describes_only():
    result = replace(STICK_BASE, cohorts=(Cohort(2023, 200, 78),))
    assert plain(stick_takeaway(result, None, 2023)) == (
        "39% of the repos started in 2023 were still active a year later.")


# Takeaway 03: who builds it ----------------------------------------------------------

def repo(name: str, pushes: int) -> RepoMatch:
    """A matched repo."""
    return RepoMatch(name, pushes, f"https://github.com/{name}")


def test_who_one_repo_over_half():
    result = replace(K8S_LIKE, top_repos=(repo("acme/x", 6630), repo("acme/y", 100)),
                     top_repo_share=0.51)
    assert plain(who_takeaway(result)) == ("One repo, acme/x, holds 51% of matched pushes, "
                                           "so this trend may reflect one project.")


def test_who_describes_without_ranking():
    total = sum(r.gh_pushes for r in K8S_LIKE.months)                 # 13,000
    pushes = [208, 156, 156, 143, 130, 117, 50]                        # 1.6% … top six 7%
    result = replace(K8S_LIKE, top_repos=tuple(repo(f"acme/r{i}", p) for i, p in enumerate(pushes)),
                     top_repo_share=208 / total, gh_range_repos=10636)
    text = plain(who_takeaway(result))
    assert text == ("The biggest repo holds 1.6% of matched pushes and the top six 7%, "
                    "across 10,636 repos.")
    assert "9 in 10" not in text


def test_who_none_without_repos():
    assert who_takeaway(K8S_LIKE) is None
