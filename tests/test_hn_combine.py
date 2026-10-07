"""Tests for combining monthly HN CSVs into Parquet, and for the gap check."""

from __future__ import annotations

import csv
from datetime import date

import duckdb
import pytest

from pipeline.hn_backfill import COLUMNS
from pipeline.hn_combine import combine, display_title, flag_gaps


def write_month(dir_, name: str, rows: list[tuple]) -> None:
    """Write a CSV exactly the way hn_backfill does (csv.DictWriter, same columns)."""
    with (dir_ / name).open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(dict(zip(COLUMNS, r)) for r in rows)


def run_combine(tmp_path):
    months = tmp_path / "hn_months"
    months.mkdir()
    write_month(months, "hn_2007-01.csv", [
        (3, 'Ask HN: Is "serverless" a lie, really?', "pg", "2007-01-31 23:59:59", "", 12, 4),
        (2, "Show HN: My robot", "sama", "2007-01-15 08:00:00", "http://x.com", 3, 0),
        (1, "Hello", "pg", "2007-01-01 00:00:00", "", 1, 0),
    ])
    write_month(months, "hn_2007-02.csv", [
        (4, "Later story", "pg", "2007-02-01 00:00:00", "", 5, 1),
    ])
    stories, totals = tmp_path / "stories.parquet", tmp_path / "totals.parquet"
    combine(months, stories, totals)
    return stories, totals


def test_title_with_quotes_and_commas_survives(tmp_path):
    # Python's csv module doubles a quote inside a field, so the reader must
    # treat "" as an escaped quote. (Auto-detection got this wrong on the full
    # data set in hn_2014-09; that quirk needs real data to reproduce.)
    stories, _ = run_combine(tmp_path)
    title = duckdb.execute(
        "SELECT title FROM read_parquet(?) WHERE id = 3", [str(stories)]).fetchone()[0]
    assert title == 'Ask HN: Is "serverless" a lie, really?'


def test_story_lands_in_its_own_month_at_the_boundary(tmp_path):
    stories, _ = run_combine(tmp_path)
    rows = duckdb.execute(
        "SELECT id, month, points FROM read_parquet(?) ORDER BY id", [str(stories)]).fetchall()
    assert rows == [(1, date(2007, 1, 1), 1), (2, date(2007, 1, 1), 3),
                    (3, date(2007, 1, 1), 12), (4, date(2007, 2, 1), 5)]


def test_totals_count_stories_per_month(tmp_path):
    _, totals = run_combine(tmp_path)
    rows = duckdb.execute(
        "SELECT month, stories FROM read_parquet(?) ORDER BY month", [str(totals)]).fetchall()
    assert rows == [(date(2007, 1, 1), 3), (date(2007, 2, 1), 1)]


def test_month_down_more_than_40_percent_from_neighbors_is_flagged():
    counts = [(date(2010, 1, 1), 100), (date(2010, 2, 1), 59), (date(2010, 3, 1), 100)]
    assert flag_gaps(counts) == [date(2010, 2, 1)]


def test_month_down_exactly_40_percent_is_not_flagged():
    counts = [(date(2010, 1, 1), 100), (date(2010, 2, 1), 60), (date(2010, 3, 1), 100)]
    assert flag_gaps(counts) == []


def test_neighbors_are_averaged_not_compared_one_by_one():
    # 70 is down 46% from 130 but only 30% from the neighbors' average of 100.
    counts = [(date(2010, 1, 1), 70), (date(2010, 2, 1), 70), (date(2010, 3, 1), 130)]
    assert flag_gaps(counts) == []


def test_last_month_is_compared_with_its_one_neighbor():
    counts = [(date(2010, 1, 1), 100), (date(2010, 2, 1), 100), (date(2010, 3, 1), 50)]
    assert flag_gaps(counts) == [date(2010, 3, 1)]


def build_id_of(path) -> str:
    return duckdb.execute("SELECT decode(value) FROM parquet_kv_metadata(?) "
                          "WHERE decode(key) = 'build_id'", [str(path)]).fetchone()[0]


def test_title_lc_is_lowercased_with_whitespace_collapsed(tmp_path):
    months = tmp_path / "hn_months"
    months.mkdir()
    write_month(months, "hn_2007-01.csv", [
        (1, "Digital Twin  Rocks", "pg", "2007-01-01 00:00:00", "", 1, 0)])
    stories = tmp_path / "stories.parquet"
    combine(months, stories, tmp_path / "totals.parquet")
    assert duckdb.execute("SELECT title, title_lc FROM read_parquet(?)",
                          [str(stories)]).fetchone() == ("Digital Twin  Rocks",
                                                         "digital twin rocks")


def test_stories_and_totals_share_the_returned_build_id(tmp_path):
    months = tmp_path / "hn_months"
    months.mkdir()
    write_month(months, "hn_2007-01.csv", [(1, "Hello", "pg", "2007-01-01 00:00:00", "", 1, 0)])
    stories, totals = tmp_path / "stories.parquet", tmp_path / "totals.parquet"
    build_id = combine(months, stories, totals)
    assert build_id and build_id_of(stories) == build_id_of(totals) == build_id


@pytest.mark.parametrize("raw, shown", [
    ("wasn&#8217;t", "wasn’t"),
    ("&lt;canvas&gt; &amp; you", "<canvas> & you"),
    ("eye\u00adtracking", "eyetracking"),
    ("AT&T earnings", "AT&T earnings"),
    ("Generics&macros", "Generics&macros"),       # not &macr (¯) + "os"
    ("cops&paranoia", "cops&paranoia"),           # not &para (¶) + "noia"
    ("Tom &amp Jerry", "Tom & Jerry"),            # bare &amp before a space
    ("plain title", "plain title"),
])
def test_display_title(raw, shown):
    assert display_title(raw) == shown


def test_combine_stores_display_titles_and_matches_on_them(tmp_path):
    months = tmp_path / "hn_months"
    months.mkdir()
    write_month(months, "hn_2007-01.csv", [
        (1, "Eye\u00adTracking wasn&#8217;t easy", "pg", "2007-01-01 00:00:00", "", 1, 0),
        (2, "Plain", "pg", "2007-01-02 00:00:00", "", 1, 0)])
    stories = tmp_path / "stories.parquet"
    combine(months, stories, tmp_path / "totals.parquet")
    assert duckdb.execute("SELECT title, title_lc FROM read_parquet(?) ORDER BY id",
                          [str(stories)]).fetchall() == [
        ("EyeTracking wasn’t easy", "eyetracking wasn’t easy"), ("Plain", "plain")]
