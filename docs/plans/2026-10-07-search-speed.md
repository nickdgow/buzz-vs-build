# Search Speed and Build IDs Implementation Plan (step 4a)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut search time about 4× (laptop about 0.5 s; 2 threads about 2 s) with **identical results**, and replace the file-date check with build IDs that are checked on every search.

**Architecture:**
- `pipeline/build_gh_names.py` writes two search files from the GitHub export:
  - `gh_repo_names.parquet`: `name_id`, `repo_id`, `repo_name`, `name_lc`
  - `gh_name_month.parquet`: `name_id`, `month`, `pushes`

  Both carry one shared `build_id` in their Parquet metadata.
- `pipeline/hn_combine.py` adds a pre-cleaned `title_lc` column and stamps `hn_stories` and `hn_totals` with a shared `build_id`.
- `core/search.py` matches `name_lc` and `title_lc`, joins on the integer `name_id`, and checks build IDs at open time and on every `search()` call, through a `build_ids` view that re-reads file metadata on each query.
- A before/after comparison on real data proves the results are unchanged.

**Tech Stack:** Python 3.12 (`.venv`), DuckDB 1.5 (`COPY … KV_METADATA`, `parquet_kv_metadata`), pytest.

**Spec:** `docs/specs/2026-10-07-search-design.md`: section 2 "Inputs on disk" and "Matching"; section 3 "Speed levers" and "Build IDs and a check on every search"; build order step 4a.

## Global Constraints

- **Results must not change.** The sync-guard test stays, and Task 1's baseline must equal Task 5's after-rebuild results exactly.
- User text reaches DuckDB only as parameters. File paths come from our code; when DuckDB can't take one as a parameter (`COPY … TO`, `CREATE VIEW`), quote it with `''`-escaping.
- Search never reads `gh_repo_month.parquet`.
- Build IDs are `uuid.uuid4().hex`, written with `KV_METADATA {build_id: '<id>'}` and read with `decode(key) = 'build_id'` / `decode(value)`.
- A file with no `build_id` counts as a mismatch.
- `RuntimeError` messages name the rebuild command: `python -m pipeline.build_gh_names` or `python -m pipeline.hn_combine`.
- Tests use tiny Parquet files in `tmp_path`, never `data/`. Run `python -m pytest -q` before every commit that touches `core/`.
- Run commands from the repo root after `source .venv/bin/activate`. Commit messages are short and imperative, and end with the `Co-Authored-By` trailer.
- Overwriting `data/` build outputs (`hn_stories`, `hn_totals`, `gh_repo_names`) by running their own build commands is expected. Don't delete or change `gh_repo_month.parquet` or the `*_totals` export files.

## Review Focus

Inputs or conditions the spec implies but doesn't spell out, most likely first. Each has a test or check in the task named.

1. **A file replaced while the app is running** (half-finished copy to the server) → the next search raises, instead of mixing builds. → Task 4, `test_files_swapped_after_opening_are_refused_on_next_search`
2. **Old-format files with no build ID** (from before this change) → refused, with the rebuild command. → Task 4, `test_hn_files_without_build_ids_are_refused`
3. **The `(NULL, NULL)` repo row** in the real index (13,364 pushes in 2013–14) must still be carried into `gh_name_month` and must not create duplicate or missing rows. → Task 2 joins with `IS NOT DISTINCT FROM`; Task 5 checks the row count equals `gh_repo_month`'s (90,228,165).
4. **Mixed-case repo names** keep matching after lowercasing moves into the build. → Task 2, `test_name_file_has_one_row_per_repo_and_name_with_a_lowercase_copy`; Task 4's existing `acme/ROS_Tutorials` test.
5. **Every real result is unchanged**: tiles, monthly rows, counts and notes. → Task 5, compare against the Task 1 baseline.

---

### Task 1: Capture the real-data baseline (no code changes)

**Files:**
- Create (scratchpad only, not the repo): `<scratchpad>/baseline.py`, `<scratchpad>/baseline.json`

**Interfaces:**
- Consumes: today's `core.search.search` and `open_data`, with today's `data/` files.
- Produces: `baseline.json`, which Task 5 compares against.

- [ ] **Step 1: Write the baseline script**

Write `<scratchpad>/baseline.py`:

```python
"""Save or compare full search() results on real data, to prove a refactor changes nothing.

Usage (from the repo root):
    PYTHONPATH=. python <scratchpad>/baseline.py save    <scratchpad>/baseline.json
    PYTHONPATH=. python <scratchpad>/baseline.py compare <scratchpad>/baseline.json
"""
import json
import sys
from dataclasses import asdict
from datetime import date

from core.search import open_data, search

SEARCHES = [
    "digital twin, openfoam, finite element, multiphysics, cfd",
    "freertos, zephyr, esp32, stm32, micropython",
    "tinyml, jetson nano, onnxruntime, edge tpu, tflite micro",
    "ros, ros2, slam, gazebo, moveit",
    "3d printing, prusaslicer, cura, openscad, additive manufacturing",
    "ros", "bun", "kubernetse zzqx", "3d printing, -minecraft", "moore's law", "digital twin",
]
RANGES = [(date(2020, 1, 1), date(2026, 5, 1)), (date(2013, 1, 1), date(2026, 5, 1)),
          (date(2013, 1, 1), date(2013, 6, 1))]


def results() -> dict:
    con = open_data()
    out = {}
    for terms in SEARCHES:
        for start, end in RANGES:
            out[f"{terms} | {start} | {end}"] = asdict(search(terms, start, end, con))
    return json.loads(json.dumps(out, default=str))


mode, path = sys.argv[1], sys.argv[2]
if mode == "save":
    with open(path, "w") as fh:
        json.dump(results(), fh)
    print(f"saved {len(SEARCHES) * len(RANGES)} results")
else:
    with open(path) as fh:
        before = json.load(fh)
    after = results()
    diffs = [k for k in before if before[k] != after.get(k)]
    print(f"compared {len(before)} results; differing: {diffs or 'none'}")
```

- [ ] **Step 2: Save the baseline**

Run: `PYTHONPATH=. python <scratchpad>/baseline.py save <scratchpad>/baseline.json`
Expected: `saved 33 results`. Confirm with `git status --short` that the repo is unchanged.

---

### Task 2: Build the two GitHub search files with a shared build ID

**Files:**
- Modify: `tests/conftest.py` (`write_parquet` gains `select` and `build_id`)
- Modify: `pipeline/build_gh_names.py` (rewrite)
- Modify: `pipeline/export_gh_index.py` (`merge()` call)
- Modify: `tests/test_build_gh_names.py` (rewrite)
- Modify: `tests/test_search.py` (`make_data` passes the new path)

**Interfaces:**
- Consumes: nothing new.
- Produces:
  - `build_names(repo_month: Path, names: Path, name_month: Path) -> str` returns the build ID written to both files.
  - Module constants `NAME_MONTH_PATH = DATA_DIR / "gh_name_month.parquet"` and `sql_path(path: Path) -> str`.
  - Test fixture `write_parquet(path, schema, rows, select="*", build_id=None)`.

- [ ] **Step 1: Extend the test helper (behavior-neutral)**

Replace the `_write` function inside `tests/conftest.py` with:

```python
    def _write(path, schema: str, rows, select: str = "*", build_id: str | None = None) -> None:
        con = duckdb.connect()
        con.execute(f"CREATE TABLE t ({schema})")
        rows = list(rows)
        if rows:
            placeholders = ", ".join(["?"] * len(rows[0]))
            con.executemany(f"INSERT INTO t VALUES ({placeholders})", rows)
        kv = f", KV_METADATA {{build_id: '{build_id}'}}" if build_id else ""
        con.execute(f"COPY (SELECT {select} FROM t) TO '{path}' (FORMAT parquet{kv})")
```

Run: `python -m pytest -q`
Expected: 94 passed.

- [ ] **Step 2: Write the failing tests**

Replace `tests/test_build_gh_names.py` with:

```python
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
        "SELECT n.repo_id, n.repo_name, m.month, m.pushes FROM read_parquet(?) m "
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
```

- [ ] **Step 3: Run them to verify they fail**

Run: `python -m pytest tests/test_build_gh_names.py -q`
Expected: 3 failed with `TypeError: build_names() takes 2 positional arguments but 3 were given`.

- [ ] **Step 4: Write the implementation**

Replace `pipeline/build_gh_names.py` with:

```python
"""Build the two search-ready GitHub files from data/gh_repo_month.parquet.

- gh_repo_names.parquet: one row per distinct (repo_id, repo_name), with an
  integer name_id and a lowercased copy (name_lc) for matching.
- gh_name_month.parquet: pushes per name_id per month.

Search matches the ~22M lowercase names, then sums pushes by integer ID,
about 4x faster than joining on text (docs/specs/2026-10-07-search-design.md).
Both files carry one build_id in their Parquet metadata, and search refuses
files from different builds. Rebuild whenever gh_repo_month.parquet changes
(export_gh_index's merge step does this).

Usage:
    python -m pipeline.build_gh_names
"""

from __future__ import annotations

import uuid
from pathlib import Path

import duckdb

DATA_DIR = Path("data")
REPO_MONTH_PATH = DATA_DIR / "gh_repo_month.parquet"
NAMES_PATH = DATA_DIR / "gh_repo_names.parquet"
NAME_MONTH_PATH = DATA_DIR / "gh_name_month.parquet"


def sql_path(path: Path) -> str:
    """A file path as a SQL string literal. Paths come from our code, never from users."""
    return "'" + str(path).replace("'", "''") + "'"


def build_names(repo_month: Path, names: Path, name_month: Path) -> str:
    """Write both search files from repo_month, stamped with one new build ID; return it."""
    build_id = uuid.uuid4().hex
    options = f"FORMAT parquet, COMPRESSION zstd, KV_METADATA {{build_id: '{build_id}'}}"
    con = duckdb.connect()
    con.execute(f"""
        COPY (SELECT row_number() OVER () AS name_id, repo_id, repo_name,
                     lower(repo_name) AS name_lc
              FROM (SELECT DISTINCT repo_id, repo_name FROM read_parquet(?)))
        TO {sql_path(names)} ({options})
    """, [str(repo_month)])
    # IS NOT DISTINCT FROM keeps the index's (NULL, NULL) repo row joined.
    con.execute(f"""
        COPY (SELECT n.name_id, g.month, g.pushes
              FROM read_parquet(?) g JOIN read_parquet(?) n
                ON g.repo_id IS NOT DISTINCT FROM n.repo_id
               AND g.repo_name IS NOT DISTINCT FROM n.repo_name
              ORDER BY g.month)
        TO {sql_path(name_month)} ({options})
    """, [str(repo_month), str(names)])
    return build_id


def main() -> None:
    """Build both files from the local GitHub index and report their sizes."""
    build_id = build_names(REPO_MONTH_PATH, NAMES_PATH, NAME_MONTH_PATH)
    for path in (NAMES_PATH, NAME_MONTH_PATH):
        rows = duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
        print(f"{path}: {rows:,} rows, {path.stat().st_size / 2**20:,.0f} MiB")
    print(f"build_id {build_id}")


if __name__ == "__main__":
    main()
```

In `pipeline/export_gh_index.py`, replace the `build_names(...)` call in `merge()` with:

```python
    build_names(DATA_DIR / "gh_repo_month.parquet", DATA_DIR / "gh_repo_names.parquet",
                DATA_DIR / "gh_name_month.parquet")
```

and change the next line's message to `print("Rebuilt the GitHub search files")`.

In `tests/test_search.py`, change the `build_names(...)` line in `make_data` to:

```python
        build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                    tmp_path / "gh_name_month.parquet")
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_build_gh_names.py -q`
Expected: 3 passed.
Run: `python -c "import pipeline.export_gh_index"`
Expected: no output, exit code 0.

- [ ] **Step 6: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 96 passed. Search still uses the old columns, which the new name file keeps.

```bash
git add tests/conftest.py pipeline/build_gh_names.py pipeline/export_gh_index.py tests/test_build_gh_names.py tests/test_search.py
git commit -m "Build integer-ID GitHub search files with a shared build ID"
```

---

### Task 3: Pre-cleaned HN titles and HN build IDs

**Files:**
- Modify: `pipeline/hn_combine.py`
- Modify: `tests/test_hn_combine.py`
- Modify: `tests/test_search.py` (`make_data` writes `title_lc` and build IDs)

**Interfaces:**
- Consumes: the `write_parquet(..., select, build_id)` fixture (Task 2).
- Produces:
  - `CLEAN_TITLE`, the SQL expression over a `title` column.
  - `combine(months_dir, stories_path, totals_path) -> str` returns the build ID.
  - `hn_stories.parquet` gains `title_lc`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_hn_combine.py`, append:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_hn_combine.py -q`
Expected: 2 failed, 7 passed. The title test fails with a binder error saying `title_lc` isn't found. The build-ID test fails because `combine` returns None.

- [ ] **Step 3: Write the implementation**

In `pipeline/hn_combine.py`:

(a) Add `import uuid` after `from __future__ import annotations` (in the stdlib block, before `from datetime import date`).

(b) Replace `STORIES_SQL` and its comment with:

```python
# Titles for matching: lowercase, with whitespace runs (including non-breaking
# spaces, which RE2's \s misses) collapsed, so multi-word terms match. Built
# once here so search() doesn't redo it for 4.8M titles on every query.
CLEAN_TITLE = r"lower(regexp_replace(title, '[\s\p{Z}]+', ' ', 'g'))"

# Quote and escape are stated, not auto-detected: Python's csv module escapes
# a quote inside a title by doubling it, and DuckDB's guess missed that.
STORIES_SQL = f"""
SELECT
  CAST("Object ID" AS BIGINT)                         AS id,
  Title                                               AS title,
  Author                                              AS author,
  CAST("Created At" AS TIMESTAMP)                     AS created_at,
  URL                                                 AS url,
  CAST(Points AS INTEGER)                             AS points,
  CAST("Number of Comments" AS INTEGER)               AS num_comments,
  CAST(date_trunc('month', CAST("Created At" AS TIMESTAMP)) AS DATE) AS month,
  {CLEAN_TITLE}                                       AS title_lc
FROM read_csv($glob, header = true, all_varchar = true,
              quote = '"', escape = '"', strict_mode = true)
ORDER BY created_at
"""
```

(c) Replace `combine` with:

```python
def sql_path(path: Path) -> str:
    """A file path as a SQL string literal. Paths come from our code, never from users."""
    return "'" + str(path).replace("'", "''") + "'"


def combine(months_dir: Path, stories_path: Path, totals_path: Path) -> str:
    """Write the stories and monthly-totals Parquet files, stamped with one build ID; return it."""
    build_id = uuid.uuid4().hex
    options = f"FORMAT parquet, KV_METADATA {{build_id: '{build_id}'}}"
    con = duckdb.connect()
    glob = str(Path(months_dir) / "hn_*.csv")
    con.execute(f"COPY ({STORIES_SQL}) TO {sql_path(stories_path)} ({options})", {"glob": glob})
    con.execute(f"COPY ({TOTALS_SQL}) TO {sql_path(totals_path)} ({options})",
                {"stories": str(stories_path)})
    return build_id
```

(d) In the module docstring, change the stories line to:
`    data/hn_stories.parquet  one row per story, sorted by time, with title_lc for matching`
and add a line after the totals line:
`Both files carry one build_id in their Parquet metadata; search refuses a mismatched pair.`

In `tests/test_search.py`:

(e) Add `from pipeline.hn_combine import CLEAN_TITLE` after the `pipeline.build_gh_names` import.

(f) In `make_data`, replace the `hn_stories` and `hn_totals` `write_parquet` calls with:

```python
        write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, [
            (i, title, "pg", datetime(m.year, m.month, 1), "", 1, 0, m)
            for i, (title, m) in enumerate(stories)],
            select=f"*, {CLEAN_TITLE} AS title_lc", build_id="hn-test")
        write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA, list(hn_totals),
                      build_id="hn-test")
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_hn_combine.py -q`
Expected: 9 passed.

- [ ] **Step 5: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 98 passed.

```bash
git add pipeline/hn_combine.py tests/test_hn_combine.py tests/test_search.py
git commit -m "Pre-clean HN titles and stamp HN files with a build ID"
```

---

### Task 4: Search on the new files, checking build IDs on every search

**Files:**
- Modify: `core/search.py`
- Modify: `tests/test_search.py`

**Interfaces:**
- Consumes:
  - `gh_repo_names` (`name_id`, `name_lc`) and `gh_name_month` from Task 2;
  - `title_lc` and the HN build IDs from Task 3;
  - `build_names` and `CLEAN_TITLE` in tests.
- Produces:
  - `open_data(data_dir)` (no file-date check now);
  - `check_builds(con) -> None`, which raises `RuntimeError`;
  - `BUILD_PAIRS`.
  - `search()` calls `check_builds` first. Every other public signature is unchanged.

- [ ] **Step 1: Write the failing tests**

In `tests/test_search.py`:

(a) Delete `test_stale_name_file_is_refused` and `test_missing_name_file_is_refused`. They test the file-date check this task replaces. Also delete the now-unused `import os`.

(b) Replace `all_rows_reference` and `test_gh_name_file_search_equals_all_rows_search` with this version, which reads the fixture's `gh_repo_month.parquet` directly, since search no longer has that view:

```python
def all_rows_reference(repo_month, query, start, end) -> dict:
    """The slow, obvious way: match every row against its own name that month."""
    sql = ("SELECT month, sum(pushes) FROM read_parquet(?) WHERE month BETWEEN ? AND ? "
           "AND regexp_matches(lower(repo_name), ?)")
    params = [str(repo_month), start, end, query.include_pattern]
    if query.exclude_pattern is not None:
        sql += " AND NOT regexp_matches(lower(repo_name), ?)"
        params.append(query.exclude_pattern)
    return dict(duckdb.execute(sql + " GROUP BY month", params).fetchall())


def test_gh_name_file_search_equals_all_rows_search(tmp_path, make_data):
    # Sync guard: the fast path must give exactly the slow path's answer.
    con = make_data(repo_months=[
        (1, "ros-planning/navigation2", JAN, 10), (1, "ros-planning/navigation2", FEB, 20),
        (1, "ros-planning/navigation2", MAR, 30),
        (2, "acme/ROS_Tutorials", JAN, 5), (3, "acme/across", JAN, 100),
        (4, "acme/ros-demo", JAN, 7), (4, "acme/website", FEB, 50), (4, "acme/ros-demo", MAR, 2),
        (5, "acme/ros-minecraft-mod", FEB, 3), (6, "acme/ros", DEC, 1000),
    ])
    repo_month = tmp_path / "gh_repo_month.parquet"
    for text in ["ros", "ros, -minecraft", "website", "navigation2, tutorials", "nothing here"]:
        q = parse_query(text)
        assert gh_monthly_matches(con, q, JAN, MAR) == all_rows_reference(repo_month, q, JAN, MAR), text
    assert all_rows_reference(repo_month, parse_query("ros"), JAN, MAR)   # not trivially empty
```

Add `import duckdb` to the imports (after `import pytest`).

(c) Append:

```python
def test_gh_files_from_different_builds_are_refused(tmp_path, make_data):
    make_data(repo_months=[(1, "acme/ros", JAN, 1)])
    old_names = (tmp_path / "gh_repo_names.parquet").read_bytes()
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")                  # a newer build
    (tmp_path / "gh_repo_names.parquet").write_bytes(old_names)      # pair it with an old file
    with pytest.raises(RuntimeError, match="python -m pipeline.build_gh_names"):
        open_data(tmp_path)


def test_files_swapped_after_opening_are_refused_on_next_search(tmp_path, make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({m: 5 for m in ALL_2020}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000))
    search("ros", MAR, AUG, con)                                     # works before the swap
    old_names = (tmp_path / "gh_repo_names.parquet").read_bytes()
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    (tmp_path / "gh_repo_names.parquet").write_bytes(old_names)
    with pytest.raises(RuntimeError, match="different builds"):
        search("ros", MAR, AUG, con)


def test_hn_files_without_build_ids_are_refused(tmp_path, make_data, write_parquet):
    make_data(hn_totals=[(JAN, 100)])
    write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA, [(JAN, 100)])  # no build ID
    with pytest.raises(RuntimeError, match="python -m pipeline.hn_combine"):
        open_data(tmp_path)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: 3 failed (the three new tests, with `DID NOT RAISE`), 29 passed. The sync guard passes against both old and new code.

- [ ] **Step 3: Write the implementation**

In `core/search.py`:

(a) Replace the `VIEWS = (...)` line with:

```python
VIEWS = ("hn_stories", "hn_totals", "gh_repo_names", "gh_name_month", "gh_totals")
# File pairs that must come from one build, and the command that rebuilds each.
BUILD_PAIRS = {
    ("gh_repo_names", "gh_name_month"): "python -m pipeline.build_gh_names",
    ("hn_stories", "hn_totals"): "python -m pipeline.hn_combine",
}
```

(b) Replace the `HN_TEXT` comment and line, and the `GH_TEXT` line, with:

```python
# Matched columns, prepared once at build time (spec section 2, "Matching"):
# title_lc is lowercased and whitespace-collapsed by pipeline/hn_combine.py;
# name_lc is lowercased by pipeline/build_gh_names.py.
HN_TEXT = "title_lc"
GH_TEXT = "name_lc"
```

(c) Replace `open_data` with:

```python
def _sql_path(path: Path) -> str:
    """A file path as a SQL string literal. Paths come from our code, never from users."""
    return "'" + str(path).replace("'", "''") + "'"


def open_data(data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    """Connect to DuckDB with one view per Parquet file, read from disk.

    Also creates a build_ids view over the files' Parquet metadata. Raises
    RuntimeError if paired files come from different builds (check_builds).
    """
    data_dir = Path(data_dir)
    con = duckdb.connect()
    for view in VIEWS:
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM read_parquet("
                    f"{_sql_path(data_dir / f'{view}.parquet')})")
    parts = []
    for pair in BUILD_PAIRS:
        files = ", ".join(_sql_path(data_dir / f"{view}.parquet") for view in pair)
        parts.append(f"SELECT '{pair[0]}' AS pair, decode(value) AS build_id "
                     f"FROM parquet_kv_metadata([{files}]) WHERE decode(key) = 'build_id'")
    con.execute("CREATE VIEW build_ids AS " + " UNION ALL ".join(parts))
    check_builds(con)
    return con


def check_builds(con: duckdb.DuckDBPyConnection) -> None:
    """Raise RuntimeError unless each file pair carries one shared build ID.

    Called on every search: the views re-read the files on each query, so a
    file replaced while the app runs (say, mid-copy) is caught, not miscounted.
    A file with no build ID counts as a mismatch.
    """
    ok = dict(con.execute(
        "SELECT pair, count(*) = 2 AND count(DISTINCT build_id) = 1 FROM build_ids GROUP BY pair"
    ).fetchall())
    for (first, second), command in BUILD_PAIRS.items():
        if not ok.get(first):
            raise RuntimeError(
                f"{first}.parquet and {second}.parquet come from different builds "
                f"(or predate build IDs). Rebuild both: {command}")
```

(d) Replace the body of `gh_monthly_matches`, including its docstring, with:

```python
    """Matched GitHub pushes per month, start to end inclusive; months with none are absent.

    Lowercase names are matched once in gh_repo_names, then pushes are summed
    in gh_name_month by integer name_id. Each name_id is one (repo_id,
    repo_name) pair, so a repo counts only in the months it had that name.
    """
    condition, params = match_condition(GH_TEXT, query)
    rows = con.execute(f"""
        WITH matched AS (SELECT name_id FROM gh_repo_names WHERE {condition})
        SELECT g.month, sum(g.pushes) FROM gh_name_month g
        SEMI JOIN matched m ON g.name_id = m.name_id
        WHERE g.month BETWEEN $start AND $end
        GROUP BY g.month
    """, {**params, "start": start, "end": end}).fetchall()
    return {month: int(pushes) for month, pushes in rows}
```

(e) In `search()`, replace `con = con if con is not None else open_data()` with:

```python
    con = con if con is not None else open_data()
    check_builds(con)
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_search.py -q`
Expected: 32 passed.

- [ ] **Step 5: Mutation check**

For each mutation, replace the whole matching line in `core/search.py`, run `python -m pytest tests/test_search.py -q`, confirm at least one failure, then restore. Compare `shasum` before and after.

1. Remove the `check_builds(con)` line inside `search()`. It's the second of two identical lines; the first is in `open_data`. Expected: `test_files_swapped_after_opening_are_refused_on_next_search` fails.
2. Weaken the check to `"SELECT pair, count(DISTINCT build_id) = 1 FROM build_ids GROUP BY pair"`. Expected: `test_hn_files_without_build_ids_are_refused` fails.
3. `HN_TEXT = "lower(title)"`. Expected: `test_hn_non_breaking_and_double_spaces_still_match_phrases` fails.

- [ ] **Step 6: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 99 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Search on integer-ID files and check build IDs on every search"
```

---

### Task 5: Rebuild real data, prove identical results, benchmark

**Files:**
- Create: `pipeline/benchmark_search.py`
- Modify (rebuilt by their own commands, gitignored): `data/hn_stories.parquet`, `data/hn_totals.parquet`, `data/gh_repo_names.parquet`
- Create (gitignored): `data/gh_name_month.parquet`
- Modify: `CLAUDE.md` (Data files list, Current status)

**Interfaces:**
- Consumes: everything above, plus `<scratchpad>/baseline.json` from Task 1.
- Produces: rebuilt real data, a committed benchmark script, and evidence of identical results.

- [ ] **Step 1: Rebuild the real data**

Run: `python -m pipeline.hn_combine`
Expected: `4,788,280 stories across 238 months`, flagged months `2006-12, 2007-02` (same as before).

Run: `python -m pipeline.build_gh_names`
Expected:
- `data/gh_repo_names.parquet: 21,942,538 rows`
- `data/gh_name_month.parquet: 90,228,165 rows`, the same as `gh_repo_month` (Review Focus 3)
- a build ID line

Confirm all four rebuilt files are gitignored: `git check-ignore data/hn_stories.parquet data/hn_totals.parquet data/gh_repo_names.parquet data/gh_name_month.parquet` prints all four.

- [ ] **Step 2: Compare against the baseline**

Run: `PYTHONPATH=. python <scratchpad>/baseline.py compare <scratchpad>/baseline.json`
Expected: `compared 33 results; differing: none`. Any difference is a finding: stop and debug (superpowers:systematic-debugging). Don't adjust the baseline.

- [ ] **Step 3: Write the benchmark script**

Create `pipeline/benchmark_search.py`:

```python
"""Time search() on the real data: the five taxonomies plus typical searches.

Runs each search over the full window at the machine's default thread count,
then at 2 threads to mimic the smallest server. Targets (spec section 3):
under 2 s on the laptop; about 2 s at 2 threads, with the Week 3 app caching
repeat searches.

Usage:
    python -m pipeline.benchmark_search
"""

from __future__ import annotations

import time
from datetime import date

from core.search import FIRST_MONTH, LAST_MONTH, open_data, search

SEARCHES = [
    "digital twin, openfoam, finite element, multiphysics, cfd",
    "freertos, zephyr, esp32, stm32, micropython",
    "tinyml, jetson nano, onnxruntime, edge tpu, tflite micro",
    "ros, ros2, slam, gazebo, moveit",
    "3d printing, prusaslicer, cura, openscad, additive manufacturing",
    "rust",
    "kubernetes",
    "llm, large language model",
]


def main() -> None:
    """Print one timing line per search per thread setting."""
    con = open_data()
    for threads in (None, 2):
        if threads:
            con.execute(f"SET threads = {threads}")
        label = f"{threads} threads" if threads else "default threads"
        for terms in SEARCHES:
            start = time.perf_counter()
            search(terms, FIRST_MONTH, LAST_MONTH, con)
            print(f"{label:16} {time.perf_counter() - start:5.2f}s  {terms}")


if __name__ == "__main__":
    main()
```

Run: `python -m pipeline.benchmark_search`
Expected: default threads about 0.5–1 s each; 2 threads about 2 s each. Record the numbers for the PR. A 2-thread time well above 2.5 s is a finding to report, not a failure of this step.

- [ ] **Step 4: Update CLAUDE.md**

In `CLAUDE.md`, replace the `gh_repo_month.parquet` and `gh_totals.parquet` bullets in "Data files" with:

```markdown
- `gh_repo_month.parquet`: repo_id, repo_name, month, pushes, prs,
  contributors. Bots excluded; repos with 2+ human contributors in any month.
  Source for the two search files below; search doesn't read it.
- `gh_repo_names.parquet` and `gh_name_month.parquet`: search-ready GitHub
  files (integer name IDs, lowercase names, pushes by name per month), built
  by `python -m pipeline.build_gh_names`. They share a build ID.
- `gh_totals.parquet`: monthly totals across all repos.
```

and the HN bullet with:

```markdown
- `hn_stories.parquet` (with a cleaned `title_lc`) and `hn_totals.parquet`:
  Hacker News stories and monthly totals, built by
  `python -m pipeline.hn_combine`. They share a build ID.
```

Replace the Week 2 status bullet with:

```markdown
- **Week 2 (started early, Oct 7).** Done: HN data; search design spec;
  build steps 1–3 and 4a: parser, matching, `search()` with metrics and
  tiles, and speed (about 0.5 s on the laptop, about 2 s at 2 threads) with
  build-ID checks on every search. Next: step 4b, the what-matched lists,
  concentration, GitHub thin-window rule, and title cleanup (soft hyphens,
  HTML entities). Then the bare-bones Streamlit prototype (user's choice,
  Oct 7).
```

- [ ] **Step 5: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 99 passed.

```bash
git add pipeline/benchmark_search.py CLAUDE.md
git commit -m "Add search benchmark and update data docs after speedup"
```
