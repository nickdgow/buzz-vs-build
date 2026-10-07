"""Tests for search matching, on tiny Parquet files written per test."""

from __future__ import annotations

import os
from datetime import date, datetime

import pytest

from core.query import parse_query
from core.search import check_range, gh_monthly_matches, hn_monthly_matches, open_data
from pipeline.build_gh_names import build_names

DEC, JAN, FEB, MAR = date(2019, 12, 1), date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)

STORY_SCHEMA = ("id BIGINT, title VARCHAR, author VARCHAR, created_at TIMESTAMP, url VARCHAR, "
                "points INTEGER, num_comments INTEGER, month DATE")
REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
HN_TOTALS_SCHEMA = "month DATE, stories BIGINT"
GH_TOTALS_SCHEMA = "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT"


@pytest.fixture
def make_data(tmp_path, write_parquet):
    """Write stories, repo-months, and totals to tmp_path, build the name file, and open it."""

    def _make(stories=(), repo_months=(), hn_totals=(), gh_totals=()):
        write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, [
            (i, title, "pg", datetime(m.year, m.month, 1), "", 1, 0, m)
            for i, (title, m) in enumerate(stories)])
        write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
            (repo_id, name, m, pushes, 0, 2) for repo_id, name, m, pushes in repo_months])
        write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA, list(hn_totals))
        write_parquet(tmp_path / "gh_totals.parquet", GH_TOTALS_SCHEMA,
                      [(m, pushes, 0, 0) for m, pushes in gh_totals])
        build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet")
        return open_data(tmp_path)

    return _make


def test_stale_name_file_is_refused(tmp_path, make_data):
    make_data(repo_months=[(1, "acme/ros", JAN, 1)])
    repo_month = tmp_path / "gh_repo_month.parquet"
    newer = (tmp_path / "gh_repo_names.parquet").stat().st_mtime + 60
    os.utime(repo_month, (newer, newer))   # index rebuilt after the name file
    with pytest.raises(RuntimeError, match="python -m pipeline.build_gh_names"):
        open_data(tmp_path)


def test_missing_name_file_is_refused(tmp_path, make_data):
    make_data(repo_months=[(1, "acme/ros", JAN, 1)])
    (tmp_path / "gh_repo_names.parquet").unlink()
    with pytest.raises(RuntimeError, match="python -m pipeline.build_gh_names"):
        open_data(tmp_path)


def test_hn_counts_matching_stories_per_month(make_data):
    con = make_data(stories=[("ROS 2 released", JAN), ("Across the board", JAN),
                             ("Show HN: ros tools", FEB), ("ros news", FEB)])
    assert hn_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 1, FEB: 2}


def test_hn_ignores_months_outside_the_range(make_data):
    con = make_data(stories=[("ros", DEC), ("ros", JAN), ("ros", MAR)])
    assert hn_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 1}


def test_hn_excluded_term_removes_matches(make_data):
    con = make_data(stories=[("ROS and Minecraft", JAN), ("ros tips", JAN)])
    assert hn_monthly_matches(con, parse_query("ros"), JAN, JAN) == {JAN: 2}
    assert hn_monthly_matches(con, parse_query("ros, -minecraft"), JAN, JAN) == {JAN: 1}


def test_hn_non_breaking_and_double_spaces_still_match_phrases(make_data):
    con = make_data(stories=[("Digital Twin for factories", JAN), ("Digital  Twin", JAN)])
    assert hn_monthly_matches(con, parse_query("digital twin"), JAN, JAN) == {JAN: 2}


def test_hn_hostile_text_is_just_text(make_data):
    con = make_data(stories=[("ros", JAN)])
    hostile = parse_query("robert'); drop table hn_stories;")
    assert hn_monthly_matches(con, hostile, JAN, JAN) == {}
    assert hn_monthly_matches(con, parse_query("ros"), JAN, JAN) == {JAN: 1}


def test_gh_sums_pushes_of_matching_repos_per_month(make_data):
    con = make_data(repo_months=[
        (1, "ros-planning/navigation2", JAN, 10),   # owner matches
        (1, "ros-planning/navigation2", FEB, 20),
        (2, "acme/ROS_Tutorials", JAN, 5),         # mixed case
        (3, "acme/across", JAN, 100),              # not a whole word
    ])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 15, FEB: 20}


def test_gh_renamed_repo_counts_only_in_months_its_name_matched(make_data):
    con = make_data(repo_months=[(4, "acme/ros-demo", JAN, 7), (4, "acme/website", FEB, 50)])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 7}


def test_gh_excluded_term_removes_matches(make_data):
    con = make_data(repo_months=[(5, "acme/ros-minecraft-mod", JAN, 3),
                                 (2, "acme/ros_tutorials", JAN, 5)])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, JAN) == {JAN: 8}
    assert gh_monthly_matches(con, parse_query("ros, -minecraft"), JAN, JAN) == {JAN: 5}


def test_gh_ignores_months_outside_the_range(make_data):
    con = make_data(repo_months=[(6, "acme/ros", DEC, 1000), (6, "acme/ros", JAN, 1),
                                 (6, "acme/ros", MAR, 9)])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 1}


def all_rows_reference(con, query, start, end) -> dict:
    """The slow, obvious way: match every row against its own name that month."""
    sql = ("SELECT month, sum(pushes) FROM gh_repo_month WHERE month BETWEEN ? AND ? "
           "AND regexp_matches(lower(repo_name), ?)")
    params = [start, end, query.include_pattern]
    if query.exclude_pattern is not None:
        sql += " AND NOT regexp_matches(lower(repo_name), ?)"
        params.append(query.exclude_pattern)
    return dict(con.execute(sql + " GROUP BY month", params).fetchall())


def test_gh_name_file_search_equals_all_rows_search(make_data):
    # Sync guard: the fast path must give exactly the slow path's answer.
    con = make_data(repo_months=[
        (1, "ros-planning/navigation2", JAN, 10), (1, "ros-planning/navigation2", FEB, 20),
        (1, "ros-planning/navigation2", MAR, 30),
        (2, "acme/ROS_Tutorials", JAN, 5), (3, "acme/across", JAN, 100),
        (4, "acme/ros-demo", JAN, 7), (4, "acme/website", FEB, 50), (4, "acme/ros-demo", MAR, 2),
        (5, "acme/ros-minecraft-mod", FEB, 3), (6, "acme/ros", DEC, 1000),
    ])
    for text in ["ros", "ros, -minecraft", "website", "navigation2, tutorials", "nothing here"]:
        q = parse_query(text)
        assert gh_monthly_matches(con, q, JAN, MAR) == all_rows_reference(con, q, JAN, MAR), text
    assert all_rows_reference(con, parse_query("ros"), JAN, MAR)   # not trivially empty


def test_open_data_exposes_totals(make_data):
    con = make_data(hn_totals=[(JAN, 100)], gh_totals=[(JAN, 1000)])
    assert con.execute("SELECT stories FROM hn_totals").fetchall() == [(100,)]
    assert con.execute("SELECT pushes FROM gh_totals").fetchall() == [(1000,)]


@pytest.mark.parametrize("start, end, message", [
    (date(2012, 12, 1), date(2013, 6, 1), "January 2013"),
    (date(2026, 1, 1), date(2026, 6, 1), "May 2026"),
    (date(2020, 3, 1), date(2020, 7, 1), "at least 6 months"),
    (date(2020, 8, 1), date(2020, 3, 1), "at least 6 months"),
    (date(2020, 3, 15), date(2020, 8, 1), "first day of a month"),
])
def test_check_range_rejects(start, end, message):
    with pytest.raises(ValueError, match=message):
        check_range(start, end)


def test_check_range_accepts_the_full_window_and_six_months():
    check_range(date(2013, 1, 1), date(2026, 5, 1))
    check_range(date(2020, 3, 1), date(2020, 8, 1))
