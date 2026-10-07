"""Tests for search matching, on tiny Parquet files written per test."""

from __future__ import annotations

import os
from datetime import date, datetime

import pytest

from core.search import open_data
from pipeline.build_gh_names import build_names

DEC, JAN, FEB, MAR = date(2019, 12, 1), date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)

STORY_SCHEMA = ("id BIGINT, title VARCHAR, author VARCHAR, created_at TIMESTAMP, url VARCHAR, "
                "points INTEGER, num_comments INTEGER, month DATE")
REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")


@pytest.fixture
def make_data(tmp_path, write_parquet):
    """Write stories and repo-months to tmp_path, build the name file, and open it."""

    def _make(stories=(), repo_months=()):
        write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, [
            (i, title, "pg", datetime(m.year, m.month, 1), "", 1, 0, m)
            for i, (title, m) in enumerate(stories)])
        write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
            (repo_id, name, m, pushes, 0, 2) for repo_id, name, m, pushes in repo_months])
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
