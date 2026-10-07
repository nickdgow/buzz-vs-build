"""Tests for the Hacker News backfill. Uses a fake API, so nothing hits Algolia."""

from __future__ import annotations

import csv
import re

import pytest

from pipeline.hn_backfill import fetch_month


def story(object_id: int, ts: int) -> dict:
    return {"objectID": str(object_id), "title": f"Story {object_id}", "author": "pg",
            "created_at_i": ts, "url": "", "points": 1, "num_comments": 0}


class FakeAlgolia:
    """Serves stories newest-first, at most `page_size` per call, like Algolia."""

    def __init__(self, stories: list[dict], page_size: int = 2, fail_on_call: int | None = None):
        self.stories = sorted(stories, key=lambda s: -s["created_at_i"])
        self.page_size = page_size
        self.fail_on_call = fail_on_call
        self.calls = 0

    def __call__(self, params: dict) -> list[dict]:
        self.calls += 1
        if self.calls == self.fail_on_call:
            raise ConnectionError("network down")
        hi = int(re.search(r"created_at_i<=(\d+)", params["numericFilters"]).group(1))
        lo = int(re.search(r"created_at_i>=(\d+)", params["numericFilters"]).group(1))
        return [s for s in self.stories if lo <= s["created_at_i"] <= hi][: self.page_size]


JAN_2007 = 1167609600  # 2007-01-01 00:00:00 UTC


def read_ids(path) -> list[str]:
    with open(path, newline="", encoding="utf-8") as fh:
        return sorted(row["Object ID"] for row in csv.DictReader(fh))


def test_stories_sharing_a_second_across_pages_are_all_kept(tmp_path):
    # Two per page, and the first page ends between stories 3 and 4, which
    # share a second. The notebook version skipped story 4.
    stories = [story(1, JAN_2007 + 10), story(2, JAN_2007 + 60),
               story(3, JAN_2007 + 50), story(4, JAN_2007 + 50)]
    path = fetch_month(2007, 1, tmp_path, search=FakeAlgolia(stories), pause=0)
    assert read_ids(path) == ["1", "2", "3", "4"]


def test_failed_month_leaves_no_file(tmp_path):
    stories = [story(i, JAN_2007 + i) for i in range(1, 6)]
    with pytest.raises(ConnectionError):
        fetch_month(2007, 1, tmp_path, search=FakeAlgolia(stories, fail_on_call=2), pause=0)
    assert list(tmp_path.iterdir()) == []


def test_completed_month_is_skipped(tmp_path):
    api = FakeAlgolia([story(1, JAN_2007 + 1)])
    fetch_month(2007, 1, tmp_path, search=api, pause=0)
    calls_after_first_run = api.calls
    fetch_month(2007, 1, tmp_path, search=api, pause=0)
    assert api.calls == calls_after_first_run
