"""Tests for the market file: built from search() and refused when stale."""

from __future__ import annotations

from datetime import date, datetime

import duckdb
import pytest

from core.metrics import month_range
from core.search import open_data
from core.verdict import load_reference, reference_stamp
from pipeline.build_gh_names import build_names
from pipeline.build_reference import REFERENCE_TERMS, build_reference
from pipeline.hn_combine import CLEAN_TITLE

JAN, JUN = date(2020, 1, 1), date(2020, 6, 1)
MONTHS = month_range(date(2019, 11, 1), JUN)
# The real files' columns (same as tests/test_app.py).
STORY_SCHEMA = ("id BIGINT, title VARCHAR, author VARCHAR, created_at TIMESTAMP, url VARCHAR, "
                "points INTEGER, num_comments INTEGER, month DATE")
REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
HN_TOTALS_SCHEMA = "month DATE, stories BIGINT"
GH_TOTALS_SCHEMA = "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT"


@pytest.fixture
def sample(tmp_path, write_parquet):
    """Sample ROS data with one automated repo; returns the folder."""
    write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, [
        (i, f"ROS news {i}", "pg", datetime(m.year, m.month, 2), "", 10, 0, m)
        for i, m in enumerate(MONTHS)],
        select=f"*, {CLEAN_TITLE} AS title_lc", build_id="hn-test")
    write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA,
                  [(m, 100) for m in MONTHS], build_id="hn-test")
    write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
        (repo_id, name, m, pushes, 0, 2) for m in MONTHS
        for repo_id, name, pushes in [(1, "acme/ros_tools", 20), (2, "acme/ros-status", 700)]])
    write_parquet(tmp_path / "gh_totals.parquet", GH_TOTALS_SCHEMA,
                  [(m, 1000, 0, 0) for m in MONTHS])
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    return tmp_path


def build(folder):
    con = open_data(folder)
    rows = build_reference(con, ("ros", "nothing"), folder / "reference_month.parquet", JAN, JUN)
    return con, rows


def test_reference_terms_match_the_spec_list():
    assert len(REFERENCE_TERMS) == 87
    assert len(set(REFERENCE_TERMS)) == 87
    assert REFERENCE_TERMS[0] == "python" and REFERENCE_TERMS[-1] == "godot"


def test_writes_one_row_per_term_per_month_in_both_modes(sample):
    _, rows = build(sample)
    assert rows == 12                                  # 2 terms x 6 months
    path = sample / "reference_month.parquet"
    jan = duckdb.execute("SELECT hn_stories, gh_avg, gh_avg_all FROM read_parquet(?) "
                         "WHERE term = 'ros' AND month = ?", [str(path), JAN]).fetchone()
    assert jan[0] == 1                                 # one ROS story a month
    assert jan[1] == pytest.approx(20 / 300)           # automated repo left out of both
    assert jan[2] == pytest.approx(720 / 1000)         # ...and included


def test_records_the_source_build_ids(sample):
    con, _ = build(sample)
    meta = dict(duckdb.execute(
        "SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)",
        [str(sample / "reference_month.parquet")]).fetchall())
    builds = dict(con.execute("SELECT file_group, any_value(build_id) FROM build_ids "
                              "GROUP BY file_group").fetchall())
    assert meta["hn_build_id"] == builds["hn_stories"] == "hn-test"
    assert meta["gh_build_id"] == builds["gh_repo_names"]


def test_load_reference_reads_every_term(sample):
    con, _ = build(sample)
    ref = load_reference(con, sample)
    assert set(ref.terms) == {"ros", "nothing"}
    assert ref.terms["ros"][JAN].gh_avg_all == pytest.approx(0.72)


def test_missing_reference_loads_as_none(sample):
    assert load_reference(open_data(sample), sample) is None


def test_reference_from_another_build_is_stale(sample):
    build(sample)
    build_names(sample / "gh_repo_month.parquet", sample / "gh_repo_names.parquet",
                sample / "gh_name_month.parquet")          # GitHub data rebuilt afterwards
    assert load_reference(open_data(sample), sample) is None


def test_corrupt_reference_loads_as_none(sample):
    # Found by the final review: an interrupted build must not hide the whole search.
    (sample / "reference_month.parquet").write_bytes(b"not a parquet file")
    assert load_reference(open_data(sample), sample) is None


def test_reference_stamp_changes_when_the_file_is_rebuilt(sample):
    # Found by the final review: the page's cache must notice a rebuilt market file.
    assert reference_stamp(sample) is None
    build(sample)
    first = reference_stamp(sample)
    build(sample)
    assert first is not None and reference_stamp(sample) != first


# Repos that stuck (docs/specs/2026-12-11-repos-that-stuck-design.md): the typical topic.
def test_writes_each_terms_new_and_kept_repos_per_start_year(sample):
    con, _ = build(sample)
    path = sample / "reference_cohort.parquet"
    rows = duckdb.execute("SELECT term, year, new_repos, kept FROM read_parquet(?)",
                          [str(path)]).fetchall()
    assert rows == [("ros", 2019, 1, 0)]                # the automated repo left out
    meta = dict(duckdb.execute("SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)",
                               [str(path)]).fetchall())
    assert meta["hn_build_id"] == "hn-test"
    assert meta["gh_build_id"] == dict(con.execute(
        "SELECT file_group, any_value(build_id) FROM build_ids GROUP BY file_group").fetchall()
    )["gh_repo_names"]


def test_load_reference_reads_the_cohorts_and_works_without_them(sample):
    con, _ = build(sample)
    assert load_reference(con, sample).cohorts == {"ros": {2019: (1, 0)}}
    (sample / "reference_cohort.parquet").unlink()
    ref = load_reference(con, sample)
    assert ref.cohorts == {} and set(ref.terms) == {"ros", "nothing"}


def test_reference_stamp_changes_when_only_the_cohort_file_is_rebuilt(sample):
    import os
    build(sample)
    first = reference_stamp(sample)
    path = sample / "reference_cohort.parquet"
    os.utime(path, ns=(path.stat().st_atime_ns, path.stat().st_mtime_ns + 10**9))
    assert reference_stamp(sample) != first
