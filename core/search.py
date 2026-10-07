"""Search the local data for one topic (docs/specs/2026-10-07-search-design.md).

Build steps 2–3: matching (HN titles; GitHub repo names in each month) and
monthly metrics with headline tiles. Step 4 adds the what-matched lists.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb

from core.metrics import add_months, indexed, month_range, shares, trailing_average
from core.query import Query, parse_query

DATA_DIR = Path("data")
VIEWS = ("hn_stories", "gh_repo_month", "gh_repo_names", "hn_totals", "gh_totals")

# The comparison window: GitHub data starts Jan 2013 and is reliable through
# May 2026 (docs/DATA_NOTES.md). Both sources use the same months.
FIRST_MONTH = date(2013, 1, 1)
LAST_MONTH = date(2026, 5, 1)
MIN_MONTHS = 6
# Talk growth resting on fewer stories than this in its start or end window
# is shown but labeled rough (decided Oct 7; spec section 2).
MIN_STORIES = 30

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
    # Matches in the 3-month windows behind the start and end averages, so
    # the app can show how many stories or pushes a growth figure rests on.
    hn_start_stories: int
    hn_end_stories: int
    gh_start_pushes: int
    gh_end_pushes: int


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

    # Matches in the windows behind the start and end averages. months[:first + 1]
    # is exactly the start window (lookback never reaches before FIRST_MONTH);
    # the range is at least 6 months, so months[-3:] is inside it.
    hn_start_stories = sum(hn_matches.get(m, 0) for m in months[:first + 1])
    hn_end_stories = sum(hn_matches.get(m, 0) for m in months[-3:])

    # A later start only helps if matches exist later in the range.
    in_range = months[first:]
    notes = []
    if hn_index is None:
        notes.append(
            "No Hacker News matches at the start of the range. Try a later start month."
            if any(hn_matches.get(m) for m in in_range)
            else "No Hacker News stories match this search in the selected months.")
    if gh_index is None:
        notes.append(
            "No GitHub matches at the start of the range. Try a later start month."
            if any(gh_matches.get(m) for m in in_range)
            else "No GitHub repos match this search in the selected months.")
    elif hn_index is not None and gh_index[-1] == 0:
        notes.append("No GitHub matches at the end of the range, so talk and code can't be compared.")
    if hn_index is not None and min(hn_start_stories, hn_end_stories) < MIN_STORIES:
        notes.append(f"Talk growth is rough: it rests on fewer than {MIN_STORIES} Hacker News "
                     "stories at the start or end of the range. Try a wider range or more terms.")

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
        hn_start_stories=hn_start_stories,
        hn_end_stories=hn_end_stories,
        gh_start_pushes=sum(gh_matches.get(m, 0) for m in months[:first + 1]),
        gh_end_pushes=sum(gh_matches.get(m, 0) for m in months[-3:]),
    )
