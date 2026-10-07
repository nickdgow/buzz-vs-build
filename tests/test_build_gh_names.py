"""Tests for the two search-ready GitHub files built from the index."""

from __future__ import annotations

from datetime import date

import duckdb

from pipeline.build_gh_names import build_names

REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
JAN, FEB, MAR = date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)
ROWS = [
    (1, "acme/ROS-demo", JAN, 7, 0, 2),
    (1, "acme/ROS-demo", FEB, 3, 0, 2),   # same name again
    (1, "acme/website", MAR, 50, 0, 2),   # renamed
    (2, "acme/x", JAN, 1, 0, 2),
]


def build(tmp_path, write_parquet):
    repo_month = tmp_path / "gh_repo_month.parquet"
    write_parquet(repo_month, REPO_MONTH_SCHEMA, ROWS)
    names, name_month = tmp_path / "gh_repo_names.parquet", tmp_path / "gh_name_month.parquet"
    return build_names(repo_month, names, name_month), repo_month, names, name_month


def build_id_of(path) -> str:
    return duckdb.execute("SELECT decode(value) FROM parquet_kv_metadata(?) "
                          "WHERE decode(key) = 'build_id'", [str(path)]).fetchone()[0]


def test_name_file_has_one_row_per_repo_and_name_with_a_lowercase_copy(tmp_path, write_parquet):
    _, _, names, _ = build(tmp_path, write_parquet)
    rows = duckdb.execute("SELECT repo_id, repo_name, name_lc FROM read_parquet(?) ORDER BY ALL",
                          [str(names)]).fetchall()
    assert rows == [(1, "acme/ROS-demo", "acme/ros-demo"), (1, "acme/website", "acme/website"),
                    (2, "acme/x", "acme/x")]


def test_name_ids_link_pushes_back_to_their_repo_and_name(tmp_path, write_parquet):
    _, _, names, name_month = build(tmp_path, write_parquet)
    rows = duckdb.execute(
        "SELECT m.repo_id, n.repo_name, m.month, m.pushes FROM read_parquet(?) m "
        "JOIN read_parquet(?) n USING (name_id) ORDER BY ALL",
        [str(name_month), str(names)]).fetchall()
    assert rows == [(1, "acme/ROS-demo", JAN, 7), (1, "acme/ROS-demo", FEB, 3),
                    (1, "acme/website", MAR, 50), (2, "acme/x", JAN, 1)]


def test_both_files_share_a_new_build_id_each_build(tmp_path, write_parquet):
    first, repo_month, names, name_month = build(tmp_path, write_parquet)
    assert build_id_of(names) == build_id_of(name_month) == first
    second = build_names(repo_month, names, name_month)
    assert second != first
    assert build_id_of(names) == build_id_of(name_month) == second
