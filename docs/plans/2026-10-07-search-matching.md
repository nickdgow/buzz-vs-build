# Search Matching Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Given a parsed `Query` and a month range, count matching HN stories and GitHub pushes per month, from local Parquet files, with results identical to the slow "match every row" approach.

**Architecture:** A pipeline step writes `gh_repo_names.parquet` (one row per distinct repo ID and name) from the GitHub index. `core/search.py` opens DuckDB views over the Parquet files and refuses to start if the name file is stale. `hn_monthly_matches` matches HN titles directly. `gh_monthly_matches` matches the name file, then sums pushes for months when the repo had a matching name. Steps 3–4 (metrics, what-matched lists) build on these functions.

**Tech Stack:** Python 3.12 (`.venv`), DuckDB 1.5, pytest.

**Spec:** `docs/specs/2026-10-07-search-design.md`, section 2 "Matching" and section 3 build-order step 2. Consumes `core/query.py` (build step 1, merged).

## Global Constraints

- User text reaches DuckDB only as query parameters (`$include`, `$exclude`); SQL text is assembled only from constants in our code (CLAUDE.md hard rule 3).
- Query Parquet through DuckDB from disk; never load whole files into memory.
- GitHub uses pushes only, never PRs.
- A repo counts only in the months when its name matched (spec: "joining on both `repo_id` and `repo_name`").
- HN titles: lowercase, and collapse runs of whitespace, including non-breaking spaces, to one space before matching. RE2's `\s` misses U+00A0, so use `[\s\p{Z}]+`.
- Tests use tiny Parquet files in `tmp_path`, never `data/`.
- Run commands from the repo root after `source .venv/bin/activate`. Run `pytest` before any commit that touches `core/`.
- Commit messages: short, imperative, one change each, ending with the `Co-Authored-By` trailer.

## Review Focus

Inputs or conditions the spec implies but doesn't spell out, most likely first. Each has a test in the task named.

1. **Titles with non-breaking or double spaces** should still match multi-word terms. → Task 3, `test_hn_non_breaking_and_double_spaces_still_match_phrases`
2. **Mixed-case repo names and titles** (`acme/ROS_Tutorials`, "ROS 2 released") should match lowercase terms. → Tasks 3 and 4, the per-month count tests
3. **Hostile text** (`robert'); drop table hn_stories;`) is just a search term: it finds nothing and changes nothing. → Task 3, `test_hn_hostile_text_is_just_text`
4. **A stale or missing name file** after an index rebuild must fail loudly, not return wrong numbers. → Task 2
5. **A repo that keeps the same name for many months** is counted once per month, not multiplied by a join. → Task 4, `test_gh_name_file_search_equals_all_rows_search` (sync guard)

---

### Task 1: Build the repo-name file

**Files:**
- Create: `tests/conftest.py`
- Create: `pipeline/build_gh_names.py`
- Create: `tests/test_build_gh_names.py`
- Modify: `pipeline/export_gh_index.py` (`merge()` and imports)

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `build_names(repo_month: Path, names: Path) -> None` writes distinct `(repo_id, repo_name)` rows.
  - The pytest fixture `write_parquet(path, schema: str, rows: list[tuple]) -> None` (in `tests/conftest.py`), used by later tasks.

- [ ] **Step 1: Write the shared test helper and the failing test**

Create `tests/conftest.py`:

```python
"""Shared pytest fixtures."""

from __future__ import annotations

import duckdb
import pytest


@pytest.fixture
def write_parquet():
    """Write rows to a Parquet file with an explicit schema, via DuckDB."""

    def _write(path, schema: str, rows) -> None:
        con = duckdb.connect()
        con.execute(f"CREATE TABLE t ({schema})")
        rows = list(rows)
        if rows:
            placeholders = ", ".join(["?"] * len(rows[0]))
            con.executemany(f"INSERT INTO t VALUES ({placeholders})", rows)
        con.execute(f"COPY t TO '{path}' (FORMAT parquet)")

    return _write
```

Create `tests/test_build_gh_names.py`:

```python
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
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python -m pytest tests/test_build_gh_names.py -q`
Expected: collection ERROR `ModuleNotFoundError: No module named 'pipeline.build_gh_names'`. Create a stub `pipeline/build_gh_names.py`:

```python
from pathlib import Path


def build_names(repo_month: Path, names: Path) -> None:
    pass
```

Run again. Expected: 1 failed, with an IO error that no file matches `gh_repo_names.parquet`.

- [ ] **Step 3: Write the implementation**

Replace `pipeline/build_gh_names.py` with:

```python
"""Build data/gh_repo_names.parquet: one row per distinct GitHub repo ID and name.

search() matches a topic against these ~22M names instead of all ~90M
repo-month rows, then sums pushes for the months each name was in use. Rebuild
whenever gh_repo_month.parquet changes (export_gh_index's merge step does this),
or search() refuses to start.

Usage:
    python -m pipeline.build_gh_names
"""

from __future__ import annotations

from pathlib import Path

import duckdb

DATA_DIR = Path("data")
REPO_MONTH_PATH = DATA_DIR / "gh_repo_month.parquet"
NAMES_PATH = DATA_DIR / "gh_repo_names.parquet"


def build_names(repo_month: Path, names: Path) -> None:
    """Write the distinct (repo_id, repo_name) pairs in repo_month to names."""
    con = duckdb.connect()
    con.sql("SELECT DISTINCT repo_id, repo_name FROM read_parquet($path)",
            params={"path": str(repo_month)}).write_parquet(str(names), compression="zstd")


def main() -> None:
    """Build the name file from the local GitHub index and report its size."""
    build_names(REPO_MONTH_PATH, NAMES_PATH)
    rows = duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(NAMES_PATH)]).fetchone()[0]
    print(f"{NAMES_PATH}: {rows:,} names, {NAMES_PATH.stat().st_size / 2**20:,.0f} MiB")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run it to verify it passes**

Run: `python -m pytest tests/test_build_gh_names.py -q`
Expected: 1 passed.

- [ ] **Step 5: Rebuild names whenever the index is merged**

In `pipeline/export_gh_index.py`, add `from pipeline.build_gh_names import build_names` after the `from pipeline.bq_guard import ...` line. At the end of `merge()`, after the `for` loop, add:

```python
    build_names(DATA_DIR / "gh_repo_month.parquet", DATA_DIR / "gh_repo_names.parquet")
    print("Rebuilt data/gh_repo_names.parquet")
```

Run: `python -c "import pipeline.export_gh_index"`
Expected: no output and exit code 0. This only imports the module, so nothing touches BigQuery.

- [ ] **Step 6: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 58 passed.

```bash
git add tests/conftest.py tests/test_build_gh_names.py pipeline/build_gh_names.py pipeline/export_gh_index.py
git commit -m "Add repo-name file build for fast GitHub matching"
```

---

### Task 2: Open the data, refusing a stale name file

**Files:**
- Create: `core/search.py`
- Create: `tests/test_search.py`

**Interfaces:**
- Consumes: `build_names(repo_month: Path, names: Path) -> None` and the `write_parquet` fixture (Task 1).
- Produces:
  - `DATA_DIR = Path("data")`.
  - `open_data(data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection` creates views `hn_stories`, `gh_repo_month`, `gh_repo_names`. It raises `RuntimeError` naming `python -m pipeline.build_gh_names` if the name file is missing or older than `gh_repo_month.parquet`.
  - The test fixture `make_data(stories=(), repo_months=())` in `tests/test_search.py`, used by Tasks 3–4. `stories` are `(title, month)` pairs and `repo_months` are `(repo_id, repo_name, month, pushes)` tuples. It writes the files, builds names, and returns `open_data(tmp_path)`.

- [ ] **Step 1: Write the failing tests**

Create `tests/test_search.py`:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: collection ERROR `ModuleNotFoundError: No module named 'core.search'`. Create a stub `core/search.py`:

```python
from pathlib import Path

import duckdb

DATA_DIR = Path("data")


def open_data(data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    return duckdb.connect()
```

Run again. Expected: 2 failed with `DID NOT RAISE`.

- [ ] **Step 3: Write the implementation**

Replace `core/search.py` with:

```python
"""Search the local data for one topic (docs/specs/2026-10-07-search-design.md).

Build step 2, matching: HN stories match on their title; GitHub pushes match
on the repo's name in that month. Later steps add metrics and the
what-matched lists.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

DATA_DIR = Path("data")
VIEWS = ("hn_stories", "gh_repo_month", "gh_repo_names")


def open_data(data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    """Connect to DuckDB with one view per Parquet file, read from disk.

    Refuses to open if gh_repo_names.parquet is missing or older than
    gh_repo_month.parquet, since GitHub matches would then silently come from
    an outdated list of names.
    """
    data_dir = Path(data_dir)
    names = data_dir / "gh_repo_names.parquet"
    repo_month = data_dir / "gh_repo_month.parquet"
    if not names.exists() or names.stat().st_mtime < repo_month.stat().st_mtime:
        raise RuntimeError(
            "gh_repo_names.parquet is missing or older than gh_repo_month.parquet. "
            "Rebuild it: python -m pipeline.build_gh_names")
    con = duckdb.connect()
    for view in VIEWS:
        # Paths come from this module, never from user input.
        path = str(data_dir / f"{view}.parquet").replace("'", "''")
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM read_parquet('{path}')")
    return con
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_search.py -q`
Expected: 2 passed.

- [ ] **Step 5: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 60 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Open search data and refuse a stale repo-name file"
```

---

### Task 3: Match Hacker News stories

**Files:**
- Modify: `core/search.py`
- Modify: `tests/test_search.py`

**Interfaces:**
- Consumes: `open_data` and `make_data` (Task 2); `parse_query(text) -> Query`, which has `include_pattern: str` and `exclude_pattern: str | None` (`core/query.py`).
- Produces:
  - `HN_TEXT` is the SQL expression for a normalized title.
  - `match_condition(text_sql: str, query: Query) -> tuple[str, dict[str, str]]` returns a SQL condition using `$include` (and `$exclude` when there are exclusions), plus their parameters.
  - `hn_monthly_matches(con, query: Query, start: date, end: date) -> dict[date, int]` returns matched stories per month, inclusive of both ends. Months with no matches are absent; step 3 fills them with 0.

- [ ] **Step 1: Write the failing tests**

In `tests/test_search.py`, add `from core.query import parse_query` above the `core.search` import, and change that import to `from core.search import hn_monthly_matches, open_data`. Append:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: collection ERROR `ImportError: cannot import name 'hn_monthly_matches'`. Add a stub to `core/search.py`:

```python
def hn_monthly_matches(con, query, start, end):
    return {}
```

Run again. Expected: 5 failed, 2 passed. (The hostile-text test fails on its second assertion.)

- [ ] **Step 3: Write the implementation**

In `core/search.py`, add `from datetime import date` before `from pathlib import Path`, and `from core.query import Query` after `import duckdb`. Below `VIEWS`, add:

```python
# Titles: lowercase, and collapse whitespace runs (including non-breaking
# spaces, which RE2's \s misses) so multi-word terms still match.
HN_TEXT = r"lower(regexp_replace(title, '[\s\p{Z}]+', ' ', 'g'))"
```

Replace the stub with:

```python
def match_condition(text_sql: str, query: Query) -> tuple[str, dict[str, str]]:
    """SQL condition and parameters: text matches an included term and no excluded one."""
    condition = f"regexp_matches({text_sql}, $include)"
    params = {"include": query.include_pattern}
    if query.exclude_pattern is not None:
        condition += f" AND NOT regexp_matches({text_sql}, $exclude)"
        params["exclude"] = query.exclude_pattern
    return condition, params


def hn_monthly_matches(con: duckdb.DuckDBPyConnection, query: Query,
                       start: date, end: date) -> dict[date, int]:
    """Matched HN stories per month, start to end inclusive; months with none are absent."""
    condition, params = match_condition(HN_TEXT, query)
    rows = con.execute(f"""
        SELECT month, count(*) FROM hn_stories
        WHERE month BETWEEN $start AND $end AND {condition}
        GROUP BY month
    """, {**params, "start": start, "end": end}).fetchall()
    return dict(rows)
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_search.py -q`
Expected: 7 passed.

- [ ] **Step 5: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 65 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Match Hacker News stories by month"
```

---

### Task 4: Match GitHub pushes, with the sync guard

**Files:**
- Modify: `core/search.py`
- Modify: `tests/test_search.py`

**Interfaces:**
- Consumes: `match_condition`, `open_data`, `make_data` (Tasks 2–3).
- Produces:
  - `GH_TEXT = "lower(repo_name)"`.
  - `gh_monthly_matches(con, query: Query, start: date, end: date) -> dict[date, int]` returns matched pushes per month, inclusive of both ends. Months with no matches are absent.

- [ ] **Step 1: Write the failing tests**

Change the `core.search` import in `tests/test_search.py` to `from core.search import gh_monthly_matches, hn_monthly_matches, open_data`. Append:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: collection ERROR `ImportError: cannot import name 'gh_monthly_matches'`. Add a stub to `core/search.py`:

```python
def gh_monthly_matches(con, query, start, end):
    return {}
```

Run again. Expected: 5 failed, 7 passed.

- [ ] **Step 3: Write the implementation**

In `core/search.py`, below `HN_TEXT`, add:

```python
GH_TEXT = "lower(repo_name)"
```

Replace the stub with:

```python
def gh_monthly_matches(con: duckdb.DuckDBPyConnection, query: Query,
                       start: date, end: date) -> dict[date, int]:
    """Matched GitHub pushes per month, start to end inclusive; months with none are absent.

    Names are matched once in gh_repo_names (one row per repo and name), then
    pushes are summed for the months when the repo had that name. A semi join
    adds each repo-month at most once.
    """
    condition, params = match_condition(GH_TEXT, query)
    rows = con.execute(f"""
        WITH matched AS (SELECT repo_id, repo_name FROM gh_repo_names WHERE {condition})
        SELECT g.month, sum(g.pushes) FROM gh_repo_month g
        SEMI JOIN matched m ON g.repo_id = m.repo_id AND g.repo_name = m.repo_name
        WHERE g.month BETWEEN $start AND $end
        GROUP BY g.month
    """, {**params, "start": start, "end": end}).fetchall()
    return {month: int(pushes) for month, pushes in rows}
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_search.py -q`
Expected: 12 passed.

- [ ] **Step 5: Mutation check**

For each mutation, edit `core/search.py`, run `python -m pytest tests/test_search.py -q`, confirm at least one failure, then revert. Check the file's `shasum` before and after.

1. Join on `repo_id` only (drop `AND g.repo_name = m.repo_name`). Expected failures: the rename test and the sync guard.
2. Drop `g.month BETWEEN $start AND $end` from the GitHub query. Expected failures: the GitHub range test and the sync guard.
3. Remove the whitespace collapse (`HN_TEXT = "lower(title)"`). Expected failure: the non-breaking-spaces test.
4. Drop the exclude clause in `match_condition`. Expected failures: both excluded-term tests.

- [ ] **Step 6: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 70 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Match GitHub pushes by repo name and month"
```

---

### Task 5: Build the real name file and verify on real data

**Files:**
- Create (gitignored, not committed): `data/gh_repo_names.parquet`
- Modify: `CLAUDE.md` ("Current status", Week 2 bullet)

**Interfaces:**
- Consumes: `build_gh_names.main`, `open_data`, `hn_monthly_matches`, `gh_monthly_matches`.
- Produces: the real `data/gh_repo_names.parquet`, which step 3 and the app need.

- [ ] **Step 1: Build the name file**

Run: `python -m pipeline.build_gh_names`
Expected: about 21.9M names (21,942,538 distinct pairs measured on Oct 7). Confirm `git check-ignore data/gh_repo_names.parquet` prints the path.

- [ ] **Step 2: Real-data sync check and timing**

Write the script below to the session scratchpad, not the repo, and run it. It compares the fast path with the all-rows path over Jan 2013 – May 2026 for six searches, and times each fast-path search at default threads and at 2 threads.

```python
"""Real-data check: fast GitHub matching equals all-rows matching; timings."""
import time
from datetime import date

from core.query import parse_query
from core.search import gh_monthly_matches, hn_monthly_matches, open_data

START, END = date(2013, 1, 1), date(2026, 5, 1)
SEARCHES = ["ros", "ros, slam, gazebo", "freertos, zephyr, esp32", "digital twin, openfoam",
            "tinyml, jetson nano, onnxruntime", "3d printing, prusaslicer, -minecraft"]

con = open_data()
for threads in (None, 2):
    if threads:
        con.execute(f"SET threads = {threads}")
    for text in SEARCHES:
        q = parse_query(text)
        t = time.time()
        fast = gh_monthly_matches(con, q, START, END)
        hn = hn_monthly_matches(con, q, START, END)
        elapsed = time.time() - t
        sql = ("SELECT month, sum(pushes) FROM gh_repo_month WHERE month BETWEEN ? AND ? "
               "AND regexp_matches(lower(repo_name), ?)")
        params = [START, END, q.include_pattern]
        if q.exclude_pattern:
            sql += " AND NOT regexp_matches(lower(repo_name), ?)"
            params.append(q.exclude_pattern)
        slow = {m: int(n) for m, n in con.execute(sql + " GROUP BY month", params).fetchall()}
        print(f"threads={threads or 'all'} {text!r}: equal={fast == slow} "
              f"gh={sum(fast.values()):,} hn={sum(hn.values()):,} {elapsed:.2f}s")
```

Run from the repo root: `PYTHONPATH=. python <scratchpad>/check_matching.py`. Don't add `-I`: it ignores `PYTHONPATH`, so `core` wouldn't import.
Expected: `equal=True` for all 12 lines. Record the timings. Times over 2 seconds at 2 threads are a finding for the step-4 benchmark, not a failure of this step.

- [ ] **Step 3: Update status and commit**

In `CLAUDE.md`, replace the Week 2 status bullet with:

```markdown
- **Week 2 (started early, Oct 7).** Done: HN data combined; search design
  spec (`docs/specs/2026-10-07-search-design.md`); build step 1, search-box
  parser (`core/query.py`); build step 2, matching (`core/search.py`,
  `data/gh_repo_names.parquet`). Next: build step 3, monthly metrics and
  headline tiles.
```

Run: `python -m pytest -q`
Expected: 70 passed.

```bash
git add CLAUDE.md
git commit -m "Update status after search matching step"
```
