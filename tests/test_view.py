"""Tests for the app's display helpers (no Streamlit needed)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pytest

from app.view import (DASH, GH, HN, NO_MATCHES, automated_note, chart_data, escape_markdown,
                      format_growth, format_ratio, month_label, repo_list, story_list, tiles)
from core.query import parse_query
from core.search import MonthRow, RepoMatch, SearchResult, StoryMatch

JAN, FEB, JUN = date(2020, 1, 1), date(2020, 2, 1), date(2020, 6, 1)


def row(month: date, hn_index: float | None = 100.0, gh_index: float | None = 100.0) -> MonthRow:
    """A month row; only the index columns matter to these tests."""
    return MonthRow(month=month, hn_stories=1, gh_pushes=1, hn_share=0.1, gh_share=0.1,
                    hn_avg=0.1, gh_avg=0.1, hn_index=hn_index, gh_index=gh_index,
                    signal_to_code=None)


BASE = SearchResult(
    query=parse_query("ros"), start=JAN, end=JUN,
    months=(row(JAN), row(FEB, 150.0, 120.0)),
    hn_growth=0.5, gh_growth=0.2, signal_to_code_now=1.25, notes=(),
    hn_start_stories=40, hn_end_stories=60, gh_start_pushes=100, gh_end_pushes=120,
    gh_start_repos=40, gh_end_repos=50, top_stories=(), top_repos=(), top_repo_share=None,
    include_automated=False, automated_repos=0, automated_share=None, automated_names=())


@pytest.mark.parametrize("growth, shown", [
    (0.42, "+42%"), (-0.14, "−14%"), (0.0, "0%"), (-0.004, "0%"), (12.5, "+1,250%"), (None, DASH)])
def test_format_growth(growth, shown):
    assert format_growth(growth) == shown


def test_format_ratio():
    assert format_ratio(1.149) == "1.15×"
    assert format_ratio(None) == DASH


def test_month_label():
    assert month_label(JAN) == "Jan 2020"


def test_escape_markdown():
    assert escape_markdown("Show HN: $5 *fast* [beta]") == r"Show HN: \$5 \*fast\* \[beta\]"
    assert escape_markdown("acme/ros_tools") == r"acme/ros\_tools"
    assert escape_markdown("ros 2 released") == "ros 2 released"


def test_tiles():
    hn, gh, signal = tiles(BASE)
    assert (hn.label, hn.value) == ("Hacker News growth", "+50%")
    assert (gh.label, gh.value) == ("GitHub growth", "+20%")
    assert (signal.label, signal.value) == ("Signal-to-code", "1.25×")
    assert "Jan 2020 to Jun 2020" in hn.caption
    assert signal.caption == "Above 1 = talk outpacing code"


def test_tiles_show_dash_when_missing():
    result = replace(BASE, hn_growth=None, signal_to_code_now=None)
    assert [tile.value for tile in tiles(result)] == [DASH, "+20%", DASH]


def test_chart_data():
    data = chart_data(BASE)
    assert list(data.columns) == ["month", "series", "index"]
    assert data.values.tolist() == [[JAN, HN, 100.0], [FEB, HN, 150.0],
                                    [JAN, GH, 100.0], [FEB, GH, 120.0]]


@pytest.mark.parametrize("hn_index, gh_index", [(None, 100.0), (100.0, None)])
def test_chart_data_none_when_an_index_is_missing(hn_index, gh_index):
    result = replace(BASE, months=(row(JAN, hn_index, gh_index), row(FEB, hn_index, gh_index)))
    assert chart_data(result) is None


def test_story_list():
    stories = (
        StoryMatch(id=1, title="Show HN: $5 robots", created_at=datetime(2024, 3, 4),
                   points=1234, num_comments=5, url="",
                   hn_url="https://news.ycombinator.com/item?id=1"),
        StoryMatch(id=2, title="ROS 2 released", created_at=datetime(2020, 1, 9),
                   points=7, num_comments=0, url="",
                   hn_url="https://news.ycombinator.com/item?id=2"))
    assert story_list(stories) == (
        r"1. [Show HN: \$5 robots](https://news.ycombinator.com/item?id=1) · 1,234 points · Mar 2024"
        "\n"
        "2. [ROS 2 released](https://news.ycombinator.com/item?id=2) · 7 points · Jan 2020")


def test_repo_list():
    repos = (RepoMatch(name="acme/ros_tools", pushes=12345, url="https://github.com/acme/ros_tools"),)
    assert repo_list(repos) == (
        r"1. [acme/ros\_tools](https://github.com/acme/ros_tools) · 12,345 pushes")


def test_empty_lists_say_no_matches():
    assert story_list(()) == NO_MATCHES
    assert repo_list(()) == NO_MATCHES


def test_automated_note_left_out():
    result = replace(BASE, automated_repos=5, automated_share=0.54,
                     automated_names=("rust-lang/crates.io-index", "acme/a_b", "x/y"))
    assert automated_note(result) == (
        r"Left out 5 automated repos (54% of matched pushes), such as "
        r"rust\-lang/crates\.io\-index, acme/a\_b, x/y. These are pushed by scripts, not people.")


def test_automated_note_included_and_singular():
    result = replace(BASE, include_automated=True, automated_repos=1, automated_share=0.54,
                     automated_names=("acme/bot",))
    assert automated_note(result) == (
        "Including 1 automated repo (54% of matched pushes): acme/bot. "
        "These are pushed by scripts, not people.")


def test_automated_note_says_under_one_percent():
    result = replace(BASE, automated_repos=2, automated_share=0.004, automated_names=("a/b", "c/d"))
    assert "(under 1% of matched pushes): a/b, c/d." in automated_note(result)


def test_no_automated_note_when_none_matched():
    assert automated_note(BASE) is None
