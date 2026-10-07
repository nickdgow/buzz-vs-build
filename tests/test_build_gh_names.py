"""Tests for the repo-name file used to match GitHub repos quickly."""

from __future__ import annotations

from datetime import date

import duckdb

from pipeline.build_gh_names import build_names

REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")


def test_name_file_has_one_row_per_repo_and_name(tmp_path, write_parquet):
    repo_month, names = tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet"
    write_parquet(repo_month, REPO_MONTH_SCHEMA, [
        (1, "acme/ros-demo", date(2020, 1, 1), 7, 0, 2),
        (1, "acme/ros-demo", date(2020, 2, 1), 3, 0, 2),   # same name again
        (1, "acme/website", date(2020, 3, 1), 50, 0, 2),   # renamed
        (2, "acme/x", date(2020, 1, 1), 1, 0, 2),
    ])
    build_names(repo_month, names)
    rows = duckdb.execute(
        "SELECT repo_id, repo_name FROM read_parquet(?) ORDER BY ALL", [str(names)]).fetchall()
    assert rows == [(1, "acme/ros-demo"), (1, "acme/website"), (2, "acme/x")]
