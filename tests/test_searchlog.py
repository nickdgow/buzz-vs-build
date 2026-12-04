"""Tests for the search log: one line per new search, nothing personal, never fatal."""

from __future__ import annotations

import json
import threading
from datetime import date, datetime, timezone

from app.searchlog import FIELDS, append, log_line

NOW = datetime(2026, 10, 15, 17, 20, 45, tzinfo=timezone.utc)


def test_log_line_has_only_the_agreed_fields():
    line = log_line("ros, slam", "typed", date(2020, 1, 1), date(2026, 5, 1), False,
                    "building_only", NOW, "owner")
    assert line == {"time": "2026-10-15T17:20Z", "terms": "ros, slam", "source": "typed",
                    "start": "2020-01", "end": "2026-05", "automated": False,
                    "view": "building_only", "who": "owner"}
    assert tuple(line) == FIELDS          # nothing else, e.g. no IP or session ID


def test_append_writes_one_json_line_per_record(tmp_path):
    path, lock = tmp_path / "search_log.jsonl", threading.Lock()
    assert append(path, {"terms": "a"}, lock) and append(path, {"terms": "b"}, lock)
    assert [json.loads(line)["terms"] for line in path.read_text().splitlines()] == ["a", "b"]


def test_append_never_raises_when_the_file_cannot_be_written(tmp_path):
    assert append(tmp_path / "missing" / "search_log.jsonl", {"terms": "a"},
                  threading.Lock()) is False
