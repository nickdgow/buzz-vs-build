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


def test_all_three_files_share_a_new_build_id_each_build(tmp_path, write_parquet):
    first, repo_month, names, name_month = build(tmp_path, write_parquet)
    automated_month = tmp_path / "gh_automated_month.parquet"
    assert build_id_of(names) == build_id_of(name_month) == build_id_of(automated_month) == first
    second = build_names(repo_month, names, name_month)
    assert second != first
    assert build_id_of(names) == build_id_of(name_month) == build_id_of(automated_month) == second


AUTOMATED_ROWS = [
    (1, "acme/status", JAN, 700, 0, 2),        # 350 per contributor
    (1, "acme/status-page", FEB, 900, 0, 1),   # renamed; 900 per contributor
    (1, "acme/status-page", MAR, 10, 0, 2),    # 5; median of 350, 900, 5 is 350 > 300
    (2, "acme/llvm", JAN, 2000, 0, 2),         # one spike month (1000)...
    (2, "acme/llvm", FEB, 10, 0, 2),
    (2, "acme/llvm", MAR, 12, 0, 2),           # ...but the median is 6
    (3, "acme/edge", JAN, 600, 0, 2),          # exactly 300: not more than 300
    (4, "acme/quiet", JAN, 0, 1, 1),           # PR-only month: ignored
    (4, "acme/quiet", FEB, 4, 0, 2),
]


def build_automated(tmp_path, write_parquet):
    repo_month = tmp_path / "gh_repo_month.parquet"
    write_parquet(repo_month, REPO_MONTH_SCHEMA, AUTOMATED_ROWS)
    names = tmp_path / "gh_repo_names.parquet"
    build_names(repo_month, names, tmp_path / "gh_name_month.parquet")
    return names, tmp_path / "gh_automated_month.parquet"


def test_automated_flag_is_set_per_repo_on_every_name(tmp_path, write_parquet):
    names, _ = build_automated(tmp_path, write_parquet)
    rows = duckdb.execute("SELECT repo_name, automated FROM read_parquet(?) ORDER BY ALL",
                          [str(names)]).fetchall()
    assert rows == [("acme/edge", False), ("acme/llvm", False), ("acme/quiet", False),
                    ("acme/status", True), ("acme/status-page", True)]


def test_automated_month_file_sums_automated_pushes(tmp_path, write_parquet):
    _, automated_month = build_automated(tmp_path, write_parquet)
    rows = duckdb.execute("SELECT month, pushes FROM read_parquet(?) ORDER BY month",
                          [str(automated_month)]).fetchall()
    assert rows == [(JAN, 700), (FEB, 900), (MAR, 10)]


def test_automated_month_file_is_written_when_nothing_is_automated(tmp_path, write_parquet):
    build(tmp_path, write_parquet)
    path = tmp_path / "gh_automated_month.parquet"
    assert duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone() == (0,)
