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

DATA_DIR = Path("data")
VIEWS = ("hn_stories", "gh_repo_month", "gh_repo_names")

# Titles: lowercase, and collapse whitespace runs (including non-breaking
# spaces, which RE2's \s misses) so multi-word terms still match.
HN_TEXT = r"lower(regexp_replace(title, '[\s\p{Z}]+', ' ', 'g'))"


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
