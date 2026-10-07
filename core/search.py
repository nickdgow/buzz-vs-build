"""Search the local data for one topic (docs/specs/2026-10-07-search-design.md).

Build step 2, matching: HN stories match on their title; GitHub pushes match
on the repo's name in that month. Later steps add metrics and the
what-matched lists.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb

from core.query import Query
from core.metrics import month_range

DATA_DIR = Path("data")
VIEWS = ("hn_stories", "gh_repo_month", "gh_repo_names", "hn_totals", "gh_totals")

# The comparison window: GitHub data starts Jan 2013 and is reliable through
# May 2026 (docs/DATA_NOTES.md). Both sources use the same months.
FIRST_MONTH = date(2013, 1, 1)
LAST_MONTH = date(2026, 5, 1)
MIN_MONTHS = 6

# Titles: lowercase, and collapse whitespace runs (including non-breaking
# spaces, which RE2's \s misses) so multi-word terms still match.
HN_TEXT = r"lower(regexp_replace(title, '[\s\p{Z}]+', ' ', 'g'))"
GH_TEXT = "lower(repo_name)"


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
