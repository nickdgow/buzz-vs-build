# Search Metrics Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `search(terms, start, end)` returns one row per month (volume, share, 3-month average, talk and code indexes, signal-to-code) plus the headline tiles (HN growth, GitHub growth, signal-to-code now) and plain-language notes when a number can't be computed.

**Architecture:**
- A new `core/metrics.py` holds small pure functions: month arithmetic, share, trailing average, and indexing. Being pure, they're easy to test by hand.
- `core/search.py` gains range validation, two totals views, and `search()`. `search()` parses the terms, validates the range, fetches matches and totals for the range plus up to 2 earlier months (for the trailing average), and assembles `MonthRow`s and a `SearchResult`.
- Build step 4 adds the what-matched lists and the speed work.

**Tech Stack:** Python 3.12 (`.venv`), DuckDB 1.5, pytest. No new packages.

**Spec:** `docs/specs/2026-10-07-search-design.md`, section 2 ("Date range", "Monthly rows", "Headline tiles", "Empty start", "Result object") and section 3 build-order step 3.

## Global Constraints

- **Range:** Jan 2013 – May 2026 inclusive, at least 6 months; `start` and `end` are first-of-month dates. Otherwise `ValueError` with a user-facing sentence.
- **Share:** matches ÷ that platform's total for the month (`hn_totals.stories`, `gh_totals.pushes`), or 0 if the total is 0 or missing.
- **3-month average:** the trailing average of share over this month and the 2 before it. It uses months before `start` when they exist, but never before Jan 2013. In Jan and Feb 2013 it averages over the months available.
- **Indexes:** `avg ÷ avg at start × 100`, so both lines start at exactly 100. If the average at the start is 0, that index is None.
- **Growth:** `avg at end ÷ avg at start − 1`; None when the start average is 0.
- **Signal-to-code** (per month): `hn_index ÷ gh_index`. It is None when either index is None or `gh_index` is 0. The tile is the last month's value, which equals `(1 + hn_growth) ÷ (1 + gh_growth)`.
- **Notes:** plain-language reasons whenever a tile is None.
- Results are plain Python dataclasses; no pandas in `core/`.
- **SQL:** user text reaches DuckDB only as parameters. Dates are passed as parameters too.
- Tests use tiny Parquet files in `tmp_path`, never `data/`. Run `python -m pytest -q` before every commit that touches `core/`.
- Run commands from the repo root after `source .venv/bin/activate`. Commit messages are short and imperative, and end with the `Co-Authored-By` trailer.

## Review Focus

Inputs the spec implies but doesn't spell out, most likely first. Each has a test in the task named.

1. **A range starting Jan 2013** must not reach back into 2012 HN data for its average, even though HN data exists then, because GitHub doesn't. → Task 3, `test_range_starting_jan_2013_averages_only_available_months`
2. **Code vanishing by the end of the range** (GitHub average 0 at the end) must not divide by zero; signal-to-code is None, with a note. → Task 3, `test_code_vanishing_at_the_end_gives_no_signal_with_a_note`
3. **Months with no matches at all** inside the range still appear, as 0 rows. → Task 3, `test_months_without_matches_are_zero_rows`
4. **Start after end, or a mid-month date** from a misbehaving caller gives a clear error, not an empty result. → Task 2, `test_check_range_rejects`
5. **Ranges crossing a year boundary** produce the right months and lookback (Nov → Jan). → Task 1, `test_add_months_crosses_year_boundaries` and `test_month_range_is_inclusive_and_crosses_years`

---

### Task 1: Pure metric functions

**Files:**
- Create: `core/metrics.py`
- Create: `tests/test_metrics.py`

**Interfaces:**
- Consumes: nothing.
- Produces (all in `core/metrics.py`):
  - `add_months(month: date, n: int) -> date`
  - `month_range(first: date, last: date) -> list[date]` (inclusive; `[]` if first > last)
  - `shares(matches: dict[date, int], totals: dict[date, int], months: list[date]) -> list[float]`
  - `trailing_average(values: list[float], window: int = 3) -> list[float]`
  - `indexed(values: list[float]) -> list[float] | None`

- [ ] **Step 1: Write the failing tests**

Create `tests/test_metrics.py`:

```python
"""Tests for the pure month-by-month math behind search results."""

from __future__ import annotations

from datetime import date

import pytest

from core.metrics import add_months, indexed, month_range, shares, trailing_average

NOV, DEC = date(2019, 11, 1), date(2019, 12, 1)
JAN, FEB, MAR = date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)


def test_add_months_crosses_year_boundaries():
    assert add_months(JAN, -2) == NOV
    assert add_months(DEC, 1) == JAN
    assert add_months(JAN, 0) == JAN


def test_month_range_is_inclusive_and_crosses_years():
    assert month_range(NOV, FEB) == [NOV, DEC, JAN, FEB]
    assert month_range(FEB, JAN) == []


def test_share_divides_by_that_months_total_and_is_zero_without_one():
    matches = {JAN: 4, FEB: 1}
    totals = {JAN: 200, MAR: 50}   # FEB has no total; MAR has a total but no matches
    assert shares(matches, totals, [JAN, FEB, MAR]) == [0.02, 0.0, 0.0]


def test_trailing_average_uses_up_to_three_months():
    assert trailing_average([3.0, 6.0, 9.0, 12.0]) == [3.0, 4.5, 6.0, 9.0]


def test_indexed_starts_at_100_and_is_none_from_a_zero_start():
    assert indexed([0.02, 0.04, 0.01]) == pytest.approx([100.0, 200.0, 50.0])
    assert indexed([0.0, 0.5]) is None
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_metrics.py -q`
Expected: collection ERROR `ModuleNotFoundError: No module named 'core.metrics'`. Create a stub `core/metrics.py`:

```python
def add_months(month, n):
    return month


def month_range(first, last):
    return []


def shares(matches, totals, months):
    return []


def trailing_average(values, window=3):
    return []


def indexed(values):
    return []
```

Run again. Expected: 5 failed. (`add_months` fails on its first assertion; `month_range` fails on its first.)

- [ ] **Step 3: Write the implementation**

Replace `core/metrics.py` with:

```python
"""Pure month-by-month math for search results.

Spec: docs/specs/2026-10-07-search-design.md, section 2 ("Monthly rows",
"Headline tiles"). No database access, so every rule is easy to test by hand.
"""

from __future__ import annotations

from datetime import date


def add_months(month: date, n: int) -> date:
    """The first of the month n months after `month` (n may be negative)."""
    index = month.year * 12 + month.month - 1 + n
    return date(index // 12, index % 12 + 1, 1)


def month_range(first: date, last: date) -> list[date]:
    """Every first-of-month from first to last, inclusive; empty if first > last."""
    months = []
    month = first
    while month <= last:
        months.append(month)
        month = add_months(month, 1)
    return months


def shares(matches: dict[date, int], totals: dict[date, int], months: list[date]) -> list[float]:
    """Matches ÷ that month's total, per month; 0 when the total is 0 or missing."""
    return [matches.get(m, 0) / totals[m] if totals.get(m) else 0.0 for m in months]


def trailing_average(values: list[float], window: int = 3) -> list[float]:
    """Average of each value and up to window − 1 values before it."""
    averages = []
    for i in range(len(values)):
        recent = values[max(0, i - window + 1): i + 1]
        averages.append(sum(recent) / len(recent))
    return averages


def indexed(values: list[float]) -> list[float] | None:
    """Each value ÷ the first × 100, so the series starts at 100; None if the first is 0."""
    if not values or values[0] == 0:
        return None
    return [v / values[0] * 100 for v in values]
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_metrics.py -q`
Expected: 5 passed.

- [ ] **Step 5: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 75 passed.

```bash
git add core/metrics.py tests/test_metrics.py
git commit -m "Add month, share, average, and index helpers"
```

---

### Task 2: Totals views and range validation

**Files:**
- Modify: `core/search.py` (`VIEWS`, new constants, new `check_range`)
- Modify: `tests/test_search.py` (`make_data` gains totals; new validation test)

**Interfaces:**
- Consumes: `month_range` (Task 1).
- Produces:
  - `FIRST_MONTH = date(2013, 1, 1)`, `LAST_MONTH = date(2026, 5, 1)`, `MIN_MONTHS = 6` in `core/search.py`.
  - `open_data` also creates the views `hn_totals` and `gh_totals`.
  - `check_range(start: date, end: date) -> None`, which raises `ValueError`.
  - Test fixture: `make_data(stories=(), repo_months=(), hn_totals=(), gh_totals=())`. Totals are `(month, count)` pairs; `gh_totals` rows are written as `(month, pushes, 0, 0)`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_search.py`:

(a) Add these schemas below `REPO_MONTH_SCHEMA`:

```python
HN_TOTALS_SCHEMA = "month DATE, stories BIGINT"
GH_TOTALS_SCHEMA = "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT"
```

(b) Replace the `make_data` fixture with:

```python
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
```

(c) Change the `core.search` import to:

```python
from core.search import check_range, gh_monthly_matches, hn_monthly_matches, open_data
```

(d) Append:

```python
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
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: collection ERROR `ImportError: cannot import name 'check_range'`. Add a stub to the end of `core/search.py`:

```python
def check_range(start, end):
    pass
```

Run again. Expected:
- 6 failed: `test_open_data_exposes_totals` fails because the `hn_totals` view doesn't exist, and the 5 rejection cases fail with `DID NOT RAISE`.
- 13 passed: the 12 step-2 tests and the accept test, which passes trivially for now.

- [ ] **Step 3: Write the implementation**

In `core/search.py`:

(a) Add `from core.metrics import month_range` right after `from core.query import Query`.

(b) Replace the `VIEWS` line with:

```python
VIEWS = ("hn_stories", "gh_repo_month", "gh_repo_names", "hn_totals", "gh_totals")

# The comparison window: GitHub data starts Jan 2013 and is reliable through
# May 2026 (docs/DATA_NOTES.md). Both sources use the same months.
FIRST_MONTH = date(2013, 1, 1)
LAST_MONTH = date(2026, 5, 1)
MIN_MONTHS = 6
```

(c) Replace the `check_range` stub with:

```python
def check_range(start: date, end: date) -> None:
    """Raise ValueError, with a message for the user, unless start–end is a valid range."""
    if start.day != 1 or end.day != 1:
        raise ValueError("Start and end must be the first day of a month.")
    if start < FIRST_MONTH:
        raise ValueError("Pick a start month from January 2013 on.")
    if end > LAST_MONTH:
        raise ValueError("Pick an end month no later than May 2026.")
    if len(month_range(start, end)) < MIN_MONTHS:
        raise ValueError(f"Pick a range of at least {MIN_MONTHS} months.")
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_search.py -q`
Expected: 19 passed.

- [ ] **Step 5: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 82 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Add totals views and search range validation"
```

---

### Task 3: `search()` with monthly rows and headline tiles

**Files:**
- Modify: `core/search.py` (imports, `MonthRow`, `SearchResult`, `monthly_totals`, `search`)
- Modify: `tests/test_search.py` (new tests at the end)

**Interfaces:**
- Consumes: `add_months`, `indexed`, `month_range`, `shares`, `trailing_average` (Task 1); `check_range`, `FIRST_MONTH` and the totals views (Task 2); `hn_monthly_matches`, `gh_monthly_matches`, `open_data` (step 2); `parse_query`, `Query` (step 1).
- Produces, for build step 4 and the Week 3 app:
  - `@dataclass(frozen=True) class MonthRow` with fields `month: date`, `hn_stories: int`, `gh_pushes: int`, `hn_share: float`, `gh_share: float`, `hn_avg: float`, `gh_avg: float`, `hn_index: float | None`, `gh_index: float | None`, `signal_to_code: float | None`.
  - `@dataclass(frozen=True) class SearchResult` with fields `query: Query`, `start: date`, `end: date`, `months: tuple[MonthRow, ...]`, `hn_growth: float | None`, `gh_growth: float | None`, `signal_to_code_now: float | None`, `notes: tuple[str, ...]`.
  - `monthly_totals(con, start: date, end: date) -> tuple[dict[date, int], dict[date, int]]` returns (HN stories, GitHub pushes) per month.
  - `search(terms: str, start: date, end: date, con: duckdb.DuckDBPyConnection | None = None) -> SearchResult`. It raises `ValueError` (from `parse_query` or `check_range`) with a user-facing message, and calls `open_data()` when `con` is None.

- [ ] **Step 1: Write the failing tests**

In `tests/test_search.py`:

(a) Change the `core.search` import to:

```python
from core.search import (check_range, gh_monthly_matches, hn_monthly_matches, open_data,
                         search)
```

(b) Below the `DEC, JAN, FEB, MAR = ...` line, add:

```python
APR, MAY, JUN, JUL, AUG = (date(2020, m, 1) for m in range(4, 9))
```

(c) Append:

```python
def ros_stories(counts: dict) -> list:
    """(title, month) pairs: `n` stories titled "ros" in each month."""
    return [("ros", m) for m, n in counts.items() for _ in range(n)]


def ros_pushes(counts: dict) -> list:
    """One matching repo with the given pushes per month."""
    return [(1, "acme/ros", m, n) for m, n in counts.items()]


def flat_totals(months, n) -> list:
    return [(m, n) for m in months]


ALL_2020 = [JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG]


def test_search_metrics_match_hand_calculation(make_data):
    # HN share: 1,2,3,3,3,6,6,6 % (totals 100). GitHub share: 1,1,1,1.5,1.5,1.5,1.5,1.5 %
    # (totals 1000). The range starts in March, so March's average uses Jan–Mar.
    con = make_data(
        stories=ros_stories({JAN: 1, FEB: 2, MAR: 3, APR: 3, MAY: 3, JUN: 6, JUL: 6, AUG: 6}),
        repo_months=ros_pushes({JAN: 10, FEB: 10, MAR: 10, APR: 15, MAY: 15, JUN: 15,
                                JUL: 15, AUG: 15}),
        hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000))
    result = search("ros", MAR, AUG, con)

    assert [r.month for r in result.months] == [MAR, APR, MAY, JUN, JUL, AUG]
    mar, apr, aug = result.months[0], result.months[1], result.months[-1]
    assert (mar.hn_stories, mar.gh_pushes) == (3, 10)
    assert (mar.hn_share, mar.gh_share) == pytest.approx((0.03, 0.01))
    assert (mar.hn_avg, mar.gh_avg) == pytest.approx((0.02, 0.01))      # (1+2+3)/3 %, 1 %
    assert (mar.hn_index, mar.gh_index, mar.signal_to_code) == pytest.approx((100, 100, 1))
    assert apr.hn_index == pytest.approx(133.3333, rel=1e-4)            # (2+3+3)/3 ÷ 2
    assert apr.gh_index == pytest.approx(116.6667, rel=1e-4)            # (1+1+1.5)/3 ÷ 1
    assert apr.signal_to_code == pytest.approx(1.142857, rel=1e-4)
    assert (aug.hn_index, aug.gh_index, aug.signal_to_code) == pytest.approx((300, 150, 2))
    assert (result.hn_growth, result.gh_growth) == pytest.approx((2.0, 0.5))
    assert result.signal_to_code_now == pytest.approx(2.0)
    assert result.notes == ()


def test_months_without_matches_are_zero_rows(make_data):
    con = make_data(stories=ros_stories({MAR: 2, AUG: 2}),
                    repo_months=ros_pushes({MAR: 5, AUG: 5}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000))
    rows = search("ros", MAR, AUG, con).months
    assert [(r.hn_stories, r.gh_pushes) for r in rows] == [
        (2, 5), (0, 0), (0, 0), (0, 0), (0, 0), (2, 5)]
    assert rows[1].hn_share == 0.0


def test_range_starting_jan_2013_averages_only_available_months(make_data):
    d = [date(2012, 12, 1)] + [date(2013, m, 1) for m in range(1, 7)]
    con = make_data(stories=ros_stories({d[0]: 9, d[1]: 1, d[2]: 3}),   # Dec 2012 must be ignored
                    repo_months=ros_pushes({m: 10 for m in d[1:]}),
                    hn_totals=flat_totals(d, 100), gh_totals=flat_totals(d[1:], 1000))
    rows = search("ros", d[1], d[6], con).months
    assert rows[0].hn_avg == pytest.approx(0.01)       # Jan alone, not Dec + Jan
    assert rows[1].hn_avg == pytest.approx(0.02)       # (1 + 3) / 2 %
    assert rows[1].hn_index == pytest.approx(200)


def test_empty_start_gives_none_with_a_note(make_data):
    con = make_data(stories=ros_stories({m: 2 for m in ALL_2020}),
                    repo_months=ros_pushes({MAY: 5, JUN: 5, JUL: 5, AUG: 5}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000))
    result = search("ros", MAR, AUG, con)
    assert result.gh_growth is None and result.signal_to_code_now is None
    assert all(r.gh_index is None and r.signal_to_code is None for r in result.months)
    assert result.hn_growth == pytest.approx(0.0)
    assert result.notes == ("No GitHub matches at the start of the range. Try a later start month.",)


def test_code_vanishing_at_the_end_gives_no_signal_with_a_note(make_data):
    con = make_data(stories=ros_stories({m: 2 for m in ALL_2020}),
                    repo_months=ros_pushes({JAN: 5, FEB: 5, MAR: 5, APR: 5, MAY: 5}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000))
    result = search("ros", MAR, AUG, con)
    assert result.gh_growth == pytest.approx(-1.0)
    assert result.months[-1].gh_index == pytest.approx(0.0)
    assert result.signal_to_code_now is None
    assert result.notes == (
        "No GitHub matches at the end of the range, so talk and code can't be compared.",)


def test_search_rejects_bad_input_before_reading_data(make_data):
    con = make_data()
    with pytest.raises(ValueError, match="at least one topic"):
        search("", MAR, AUG, con)
    with pytest.raises(ValueError, match="at least 6 months"):
        search("ros", MAR, MAY, con)
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: collection ERROR `ImportError: cannot import name 'search'`. Add a stub to the end of `core/search.py`:

```python
def search(terms, start, end, con=None):
    raise NotImplementedError
```

Run again. Expected: 6 failed (5 with `NotImplementedError`; `test_search_rejects_bad_input_before_reading_data` fails because it gets `NotImplementedError` instead of `ValueError`), 19 passed.

- [ ] **Step 3: Write the implementation**

In `core/search.py`:

(a) Add `from dataclasses import dataclass` after `from __future__ import annotations`, and replace the two `core.` imports with:

```python
from core.metrics import add_months, indexed, month_range, shares, trailing_average
from core.query import Query, parse_query
```

(b) Update the module docstring's second paragraph to:

```python
Build steps 2–3: matching (HN titles; GitHub repo names in each month) and
monthly metrics with headline tiles. Step 4 adds the what-matched lists.
```

(c) Replace the `search` stub with:

```python
@dataclass(frozen=True)
class MonthRow:
    """One month of a search result (spec section 2, "Monthly rows")."""

    month: date
    hn_stories: int
    gh_pushes: int
    hn_share: float
    gh_share: float
    hn_avg: float
    gh_avg: float
    hn_index: float | None
    gh_index: float | None
    signal_to_code: float | None


@dataclass(frozen=True)
class SearchResult:
    """Everything the app shows for one search; notes explain any None tile."""

    query: Query
    start: date
    end: date
    months: tuple[MonthRow, ...]
    hn_growth: float | None
    gh_growth: float | None
    signal_to_code_now: float | None
    notes: tuple[str, ...]


def monthly_totals(con: duckdb.DuckDBPyConnection, start: date,
                   end: date) -> tuple[dict[date, int], dict[date, int]]:
    """All HN stories and all GitHub pushes per month, start to end inclusive."""
    hn = con.execute("SELECT month, stories FROM hn_totals WHERE month BETWEEN ? AND ?",
                     [start, end]).fetchall()
    gh = con.execute("SELECT month, pushes FROM gh_totals WHERE month BETWEEN ? AND ?",
                     [start, end]).fetchall()
    return dict(hn), dict(gh)


def search(terms: str, start: date, end: date,
           con: duckdb.DuckDBPyConnection | None = None) -> SearchResult:
    """Talk vs code for one topic, month by month (spec section 2).

    Raises ValueError with a user-facing message for bad terms or ranges.
    Fetches up to 2 months before `start` so each 3-month average is full,
    but never before FIRST_MONTH.
    """
    query = parse_query(terms)
    check_range(start, end)
    con = con if con is not None else open_data()

    lookback = max(add_months(start, -2), FIRST_MONTH)
    months = month_range(lookback, end)
    first = months.index(start)
    hn_matches = hn_monthly_matches(con, query, lookback, end)
    gh_matches = gh_monthly_matches(con, query, lookback, end)
    hn_totals, gh_totals = monthly_totals(con, lookback, end)

    hn_share = shares(hn_matches, hn_totals, months)
    gh_share = shares(gh_matches, gh_totals, months)
    hn_avg = trailing_average(hn_share)[first:]
    gh_avg = trailing_average(gh_share)[first:]
    hn_index = indexed(hn_avg)
    gh_index = indexed(gh_avg)

    signal = [None] * len(hn_avg)
    if hn_index is not None and gh_index is not None:
        signal = [h / g if g else None for h, g in zip(hn_index, gh_index)]

    notes = []
    if hn_index is None:
        notes.append("No Hacker News matches at the start of the range. Try a later start month.")
    if gh_index is None:
        notes.append("No GitHub matches at the start of the range. Try a later start month.")
    elif hn_index is not None and gh_index[-1] == 0:
        notes.append("No GitHub matches at the end of the range, so talk and code can't be compared.")

    rows = tuple(
        MonthRow(
            month=m,
            hn_stories=hn_matches.get(m, 0),
            gh_pushes=gh_matches.get(m, 0),
            hn_share=hn_share[first + i],
            gh_share=gh_share[first + i],
            hn_avg=hn_avg[i],
            gh_avg=gh_avg[i],
            hn_index=hn_index[i] if hn_index else None,
            gh_index=gh_index[i] if gh_index else None,
            signal_to_code=signal[i],
        )
        for i, m in enumerate(months[first:]))
    return SearchResult(
        query=query,
        start=start,
        end=end,
        months=rows,
        hn_growth=hn_index[-1] / 100 - 1 if hn_index else None,
        gh_growth=gh_index[-1] / 100 - 1 if gh_index else None,
        signal_to_code_now=signal[-1],
        notes=tuple(notes),
    )
```

- [ ] **Step 4: Run them to verify they pass**

Run: `python -m pytest tests/test_search.py -q`
Expected: 25 passed.

- [ ] **Step 5: Mutation check**

For each mutation, edit `core/search.py` or `core/metrics.py` with a whole-line replacement (match the line, not a substring), run `python -m pytest tests/test_search.py tests/test_metrics.py -q`, confirm at least one failure, then restore. Check `shasum` before and after.

1. No lookback: `lookback = start`. Expected: `test_search_metrics_match_hand_calculation` fails (March average becomes 3 %).
2. Lookback ignores `FIRST_MONTH`: `lookback = add_months(start, -2)`. Expected: the Jan 2013 test fails.
3. Signal is never None at zero code: `signal = [h / g if g else 0.0 ...]`. Expected: the code-vanishing test fails.
4. `trailing_average` window 2 (`def trailing_average(values, window=2)` default). Expected: the hand-calculation test and `test_trailing_average_uses_up_to_three_months` fail.

- [ ] **Step 6: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 88 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Add search() with monthly metrics and headline tiles"
```

---

### Task 4: First real results and status

**Files:**
- Modify: `CLAUDE.md` ("Current status", Week 2 bullet)

**Interfaces:**
- Consumes: `search()` (Task 3) and the real files in `data/`.
- Produces: no code. It produces evidence that `search()` works on real data, and the first real numbers for the five taxonomies.

- [ ] **Step 1: Real-data run**

Write this script to the session scratchpad (not the repo) and run it from the repo root with `PYTHONPATH=. python <scratchpad>/first_results.py`:

```python
"""First real search() results: five taxonomies, Jan 2020 – May 2026."""
import time
from datetime import date

from core.search import open_data, search

SEARCHES = {
    "Simulation": "digital twin, openfoam, finite element, multiphysics, cfd",
    "Embedded": "freertos, zephyr, esp32, stm32, micropython",
    "Edge AI": "tinyml, jetson nano, onnxruntime, edge tpu, tflite micro",
    "Robotics": "ros, ros2, slam, gazebo, moveit",
    "Polymer AM": "3d printing, prusaslicer, cura, openscad, additive manufacturing",
}
con = open_data()
for name, terms in SEARCHES.items():
    t = time.time()
    r = search(terms, date(2020, 1, 1), date(2026, 5, 1), con)
    s = r.signal_to_code_now
    identity = (1 + r.hn_growth) / (1 + r.gh_growth) if None not in (r.hn_growth, r.gh_growth) else None
    print(f"{name:11} HN {r.hn_growth:+.0%}  GitHub {r.gh_growth:+.0%}  "
          f"signal-to-code {s:.2f}  identity_ok={abs(s - identity) < 1e-9}  "
          f"rows={len(r.months)}  notes={r.notes}  {time.time() - t:.1f}s")
```

Expected:
- Five lines, each with `rows=77` and `identity_ok=True`.
- Any `notes` explained.
- Timings around 2–4 s at default threads, consistent with step 2. Speed is step 4's job.

If any growth is None, the script fails on the format string. In that case, print `r.notes` and report it; it's a finding, not a crash to patch.

- [ ] **Step 2: Update status and commit**

In `CLAUDE.md`, replace the Week 2 status bullet with:

```markdown
- **Week 2 (started early, Oct 7).** Done: HN data combined; search design
  spec (`docs/specs/2026-10-07-search-design.md`); build steps 1–3: parser
  (`core/query.py`), matching (`core/search.py`, `data/gh_repo_names.parquet`),
  and `search()` with monthly metrics and tiles (`core/metrics.py`). Next:
  build step 4, what-matched lists, concentration, speed levers, and the
  per-query freshness check (may take two sessions). Known: searches take
  9–11 s on 2 threads (target 2 s).
```

Run: `python -m pytest -q`
Expected: 88 passed.

```bash
git add CLAUDE.md
git commit -m "Update status after search metrics step"
```
