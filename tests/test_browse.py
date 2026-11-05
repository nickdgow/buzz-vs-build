"""Tests for the category list, the category momentum build, and its loader."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pytest

from core.browse import Browse, TopicRow, featured, load_browse, table
from core.metrics import month_range
from core.momentum import Cuts
from core.search import open_data
from pipeline import build_categories as bc
from pipeline.build_gh_names import build_names
from pipeline.categories import CATEGORIES
from pipeline.hn_combine import CLEAN_TITLE

END = date(2020, 6, 1)
MONTHS = month_range(date(2018, 5, 1), END)        # the 24-month window plus its lookback
STORY_SCHEMA = ("id BIGINT, title VARCHAR, author VARCHAR, created_at TIMESTAMP, url VARCHAR, "
                "points INTEGER, num_comments INTEGER, month DATE")
REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
NAMES = ["Agentic AI", "AI Models", "AI infrastructure", "Cloud & DevOps", "Data & databases",
         "Cyber Security", "Crypto & fintech", "Robotics & hardware", "Languages & runtimes"]


def ros_stories(i: int) -> int:
    """ROS talk grows each month; SLAM stays flat at 40."""
    return 40 + 2 * i


def write_sample(folder, write_parquet, hn_build="hn-test") -> None:
    """Two years of ROS and SLAM stories and 35 repos each, in folder."""
    stories, n = [], 0
    for i, m in enumerate(MONTHS):
        for title, count in (("ros news", ros_stories(i)), ("slam paper", 40)):
            for _ in range(count):
                stories.append((n, title, "pg", datetime(m.year, m.month, 2), "", 10, 0, m))
                n += 1
    write_parquet(folder / "hn_stories.parquet", STORY_SCHEMA, stories,
                  select=f"*, {CLEAN_TITLE} AS title_lc", build_id=hn_build)
    write_parquet(folder / "hn_totals.parquet", "month DATE, stories BIGINT",
                  [(m, 1000) for m in MONTHS], build_id=hn_build)
    write_parquet(folder / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
        (base + k, f"acme/{word}-{k}", m, 5, 0, 2)
        for base, word in ((1, "ros"), (100, "slam")) for k in range(35) for m in MONTHS])
    write_parquet(folder / "gh_totals.parquet",
                  "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT",
                  [(m, 10000, 0, 0) for m in MONTHS])
    build_names(folder / "gh_repo_month.parquet", folder / "gh_repo_names.parquet",
                folder / "gh_name_month.parquet")


@pytest.fixture
def built(tmp_path, write_parquet):
    """The sample folder with its category file built."""
    write_sample(tmp_path, write_parquet)
    rows = bc.build_categories(open_data(tmp_path), tmp_path / "category_topics.parquet",
                               categories=(("Test", (("ROS", "ros"), ("SLAM", "slam"))),),
                               reference=("ros", "slam"), end=END)
    assert rows == 2
    return tmp_path


def test_categories_are_the_approved_nine():
    assert [name for name, _ in CATEGORIES] == NAMES
    for name, topics in CATEGORIES:
        assert 8 <= len(topics) <= 12, name
        assert all(label and terms for label, terms in topics), name


def test_build_then_load_round_trip(built):
    browse = load_browse(open_data(built), built)
    assert browse is not None
    ros = next(r for r in browse.rows if r.label == "ROS")
    assert ros.category == "Test" and ros.terms == "ros"
    assert len(ros.talk_series) == 24 and len(ros.build_series) == 24
    assert ros.stories_12m == sum(ros_stories(i) for i in range(len(MONTHS) - 12, len(MONTHS)))
    assert ros.repos_12m == 35
    assert ros.talk is not None and ros.talk > 0        # its share grew
    assert ros.best_preset == "Past 2 years (chart only)"   # data starts mid-2018
    assert isinstance(browse.talk, Cuts) and isinstance(browse.build, Cuts)


def test_stale_file_is_ignored(built, write_parquet):
    write_sample(built, write_parquet, hn_build="hn-rebuilt")
    assert load_browse(open_data(built), built) is None


def test_missing_file_is_none(tmp_path, write_parquet):
    write_sample(tmp_path, write_parquet)
    assert load_browse(open_data(tmp_path), tmp_path) is None


def row(label, category="A", talk_pct=0.5, build_pct=0.5, signal="Typical", stories=100):
    """A hand-made table row."""
    return TopicRow(category=category, label=label, terms=label.lower(), talk=0.0, build=0.0,
                    talk_pct=talk_pct, build_pct=build_pct, stories_12m=stories, repos_12m=100,
                    signal=signal, best_preset="Past 5 years", talk_series=(0.0,) * 24,
                    build_series=(0.0,) * 24)


CUTS = Cuts(-0.4, -0.2, 0.2)


def test_table_sorts_by_strength_then_new_then_thin():
    rows = (row("thin", signal="Thin data", talk_pct=1.0), row("mild", talk_pct=0.6),
            row("new", signal="New this year"), row("strong", build_pct=0.0),
            row("other", category="B", talk_pct=1.0))
    assert [r.label for r in table(Browse(rows, CUTS, CUTS), "A")] == [
        "strong", "mild", "new", "thin"]


def ranked(label, category, talk, build, stories=200, repos=200, signal="Typical"):
    """A row for the featured-card tests: momentum on both sides and its evidence."""
    return replace(row(label, category, signal=signal, stories=stories), talk=talk, build=build,
                   repos_12m=repos)


def test_featured_ranks_by_gap_size_and_prefers_different_categories():
    # Nov 5 review: the size of the split, with at least 100 stories and 100 repos.
    rows = (ranked("vibe", "A", -0.42, 2.24), ranked("cursor", "A", -0.28, 1.65),
            ranked("bun", "B", 7.44, 1.21), ranked("claude", "C", 4.91, 19.96),
            ranked("fine", "D", 0.29, -0.47), ranked("tiny", "E", -0.47, 1.41, repos=69),
            ranked("new", "F", None, 1.0, signal="New this year"),
            ranked("thin", "G", -0.9, 9.0, stories=30, signal="Thin data"))
    story, gaps = featured(Browse(rows, CUTS, CUTS))
    assert story.label == "vibe"
    assert [g.label for g in gaps] == ["bun", "claude", "fine"]


def test_featured_fills_from_any_category_when_few_are_left():
    rows = (ranked("a1", "A", -0.5, 2.0), ranked("a2", "A", -0.4, 1.5), ranked("a3", "A", 0.0, 1.0))
    story, gaps = featured(Browse(rows, CUTS, CUTS))
    assert (story.label, [g.label for g in gaps]) == ("a1", ["a2", "a3"])


def test_featured_with_no_labeled_rows_is_empty():
    assert featured(Browse((row("new", signal="New this year"),), CUTS, CUTS)) == (None, [])


def test_rows_are_frozen():
    with pytest.raises(Exception):
        replace(row("x"), label="y").label = "z"


def test_featured_survives_a_side_that_fell_to_zero():
    rows = (ranked("gone", "A", -1.0, 0.5), ranked("vibe", "B", -0.42, 2.24))
    story, _ = featured(Browse(rows, CUTS, CUTS))
    assert story.label == "gone"                         # the biggest gap, and no crash
