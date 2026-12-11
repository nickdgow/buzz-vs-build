"""Search the local data for one topic (docs/specs/2026-10-07-search-design.md).

Build steps 2–4: matching (HN titles; GitHub repo names in each month),
monthly metrics with headline tiles and notes, the what-matched lists, and
build-ID checks on every search.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import duckdb

from core.metrics import (add_months, first_sustained, indexed, month_range, shares,
                          trailing_average)
from core.query import Query, parse_query

DATA_DIR = Path("data")
VIEWS = ("hn_stories", "hn_totals", "gh_repo_names", "gh_name_month", "gh_automated_month",
         "gh_repo_cohorts", "gh_totals")
# File groups that must come from one build, and the command that rebuilds each.
BUILD_GROUPS = {
    ("gh_repo_names", "gh_name_month", "gh_automated_month", "gh_repo_cohorts"):
        "python -m pipeline.build_gh_names (or --cohorts for gh_repo_cohorts.parquet alone)",
    ("hn_stories", "hn_totals"): "python -m pipeline.hn_combine",
}

# The comparison window (docs/DATA_NOTES.md). GitHub repo names include the
# owner only from Jan 2015, so owner matches (ros-planning/*) would fake a jump
# there; GitHub data is reliable through May 2026. Both sources use the same months.
FIRST_MONTH = date(2015, 1, 1)
LAST_MONTH = date(2026, 5, 1)
# Repos that stuck (docs/specs/2026-12-11-repos-that-stuck-design.md): the index
# starts in 2013, so repos first active from 2016 on are counted as new.
COHORT_START = date(2016, 1, 1)
# A start year counts (for a topic, or a typical topic's term) only with this many new repos.
MIN_NEW_REPOS = 50
MIN_MONTHS = 6
# Talk growth resting on fewer stories than this in its start or end window
# is shown but labeled rough (decided Oct 7; spec section 2).
MIN_STORIES = 30
# Length of the what-matched lists (spec section 2, "What matched").
TOP_N = 20
# Code growth resting on fewer distinct repos than this in its start or end
# window is labeled rough; a top repo with more than this share of matched
# pushes gets a concentration note (decided Oct 7; spec section 2).
MIN_REPOS = 30
CONCENTRATION = 0.5
# A term is in steady use from the first month whose 12 months hold this many
# matches (stories, or repos with pushes); decided Oct 15 from real-data checks.
SUSTAINED = 6
# How many automated repos the page names (docs/specs/2026-10-08-automated-repos-design.md).
AUTOMATED_NAMES = 3

# Matched columns, prepared once at build time (spec section 2, "Matching"):
# title_lc is lowercased and whitespace-collapsed by pipeline/hn_combine.py;
# name_lc is lowercased by pipeline/build_gh_names.py.
HN_TEXT = "title_lc"
GH_TEXT = "name_lc"


def _sql_path(path: Path) -> str:
    """A file path as a SQL string literal. Paths come from our code, never from users."""
    return "'" + str(path).replace("'", "''") + "'"


def open_data(data_dir: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    """Connect to DuckDB with one view per Parquet file, read from disk.

    Also creates a build_ids view over the files' Parquet metadata. Raises
    RuntimeError if grouped files come from different builds (check_builds).
    """
    data_dir = Path(data_dir)
    con = duckdb.connect()
    for view in VIEWS:
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM read_parquet("
                    f"{_sql_path(data_dir / f'{view}.parquet')})")
    parts = []
    for group in BUILD_GROUPS:
        files = ", ".join(_sql_path(data_dir / f"{view}.parquet") for view in group)
        parts.append(f"SELECT '{group[0]}' AS file_group, {len(group)} AS files, "
                     f"decode(value) AS build_id FROM parquet_kv_metadata([{files}]) "
                     "WHERE decode(key) = 'build_id'")
    con.execute("CREATE VIEW build_ids AS " + " UNION ALL ".join(parts))
    check_builds(con)
    return con


def check_builds(con: duckdb.DuckDBPyConnection) -> None:
    """Raise RuntimeError unless each file group carries one shared build ID.

    Called on every search: the views re-read the files on each query, so a
    file replaced while the app runs (say, mid-copy) is caught, not miscounted.
    A file with no build ID counts as a mismatch.
    """
    ok = dict(con.execute(
        "SELECT file_group, count(*) = any_value(files) AND count(DISTINCT build_id) = 1 "
        "FROM build_ids GROUP BY file_group").fetchall())
    for group, command in BUILD_GROUPS.items():
        if not ok.get(group[0]):
            files = ", ".join(f"{view}.parquet" for view in group)
            raise RuntimeError(f"{files} come from different builds "
                               f"(or predate build IDs). Rebuild them: {command}")


def match_condition(text_sql: str, query: Query) -> tuple[str, dict[str, str]]:
    """SQL condition and parameters: text matches an included term and no excluded one."""
    condition = f"regexp_matches({text_sql}, $include)"
    params = {"include": query.include_pattern}
    if query.exclude_pattern is not None:
        condition += f" AND NOT regexp_matches({text_sql}, $exclude)"
        params["exclude"] = query.exclude_pattern
    return condition, params


@dataclass(frozen=True)
class StoryMatch:
    """One matched HN story for the what-matched list."""

    id: int
    title: str
    created_at: datetime
    points: int
    num_comments: int
    url: str
    hn_url: str


@dataclass(frozen=True)
class HnMatches:
    """Matched stories per month (lookback..end) and the top stories (start..end)."""

    monthly: dict[date, int]
    top_stories: tuple[StoryMatch, ...]


def hn_matches(con: duckdb.DuckDBPyConnection, query: Query,
               lookback: date, start: date, end: date) -> HnMatches:
    """Match HN titles once; return the monthly series and the top stories by points.

    Top stories are ordered by points, then newest, then ID, and come only from
    start..end; the lookback months only feed the monthly series.
    """
    condition, params = match_condition(HN_TEXT, query)
    monthly, top = con.execute(f"""
        WITH hits AS MATERIALIZED (
            SELECT id, title, created_at, points, num_comments, url, month FROM hn_stories
            WHERE month BETWEEN $lookback AND $end AND {condition})
        SELECT
            (SELECT list({{'month': month, 'n': n}})
               FROM (SELECT month, count(*) AS n FROM hits GROUP BY month)),
            (SELECT list({{'id': id, 'title': title, 'created_at': created_at, 'points': points,
                          'num_comments': num_comments, 'url': url}}
                         ORDER BY points DESC, created_at DESC, id)
               FROM (SELECT * FROM hits WHERE month >= $start
                     ORDER BY points DESC, created_at DESC, id LIMIT {TOP_N}))
    """, {**params, "lookback": lookback, "start": start, "end": end}).fetchone()
    return HnMatches(
        monthly={row["month"]: row["n"] for row in monthly or []},
        top_stories=tuple(
            StoryMatch(**story, hn_url=f"https://news.ycombinator.com/item?id={story['id']}")
            for story in top or []))


def hn_monthly_matches(con: duckdb.DuckDBPyConnection, query: Query,
                       start: date, end: date) -> dict[date, int]:
    """Matched HN stories per month, start to end inclusive; months with none are absent."""
    return hn_matches(con, query, start, start, end).monthly


@dataclass(frozen=True)
class RepoMatch:
    """One matched GitHub repo for the what-matched list, under its latest matching name."""

    name: str
    pushes: int
    url: str


@dataclass(frozen=True)
class Cohort:
    """Matched repos that started in one year, and how many were still active a year later."""

    year: int
    new_repos: int
    kept: int


@dataclass(frozen=True)
class GhMatches:
    """Matched pushes per month (lookback..end), plus repo facts for the tiles and lists."""

    monthly: dict[date, int]
    top_repos: tuple[RepoMatch, ...]
    range_pushes: int
    start_repos: int
    end_repos: int
    # Matched automated repos in start..end, whether or not they're included,
    # and every matched push in start..end (for the automated share).
    automated_repos: int
    automated_pushes: int
    automated_names: tuple[str, ...]
    all_range_pushes: int
    # Distinct repos with pushes in each month's trailing 3-month window (start..end),
    # and in start..end as a whole (result page redesign, Nov 6).
    repos_by_month: dict[date, int]
    range_repos: int
    cohorts: tuple[Cohort, ...] = ()


def last_judged_year(last_month: date) -> int:
    """The newest start year whose December starts have a full second year of data.

    A repo is kept if it pushed 12 to 23 months after starting, so year Y can be judged
    when Dec Y + 23 months is no later than last_month (2023 for data through May 2026).
    """
    latest_start = add_months(last_month, -23)
    return latest_start.year if latest_start.month == 12 else latest_start.year - 1


def gh_matches(con: duckdb.DuckDBPyConnection, query: Query,
               lookback: date, start: date, end: date,
               include_automated: bool = False) -> GhMatches:
    """Match lowercase names once; return the monthly series, top repos, and repo counts.

    Pushes are read from gh_name_month by integer name_id. Each name_id is one
    (repo_id, repo_name) pair, so a repo counts only in the months it had a
    matching name. The file also carries repo_id, so renamed repos group as
    one without another join. Automated repos (flagged at build time) are
    left out unless include_automated; the automated_* facts describe the
    matched automated repos in start..end either way. Top repos and
    range_pushes cover start..end. start_repos and end_repos count distinct
    repos with pushes in the 3-month windows behind the start and end averages.
    Names are looked up only for the repos shown; ties at the TOP_N cutoff
    fall back to repo ID. Cohorts count every matched repo (automated ones always
    left out) by start year, whatever the range: the Repos that stuck tile.
    """
    condition, params = match_condition(GH_TEXT, query)
    (monthly, top, range_pushes, start_repos, end_repos, automated_repos, automated_pushes,
     automated_names, all_range_pushes, repos_by_month, range_repos, cohorts) = con.execute(f"""
        WITH matched AS MATERIALIZED (
            SELECT name_id, repo_id, automated FROM gh_repo_names WHERE {condition}),
        all_hits AS MATERIALIZED (
            SELECT g.name_id, g.repo_id, g.month, g.pushes, m.automated FROM gh_name_month g
            JOIN matched m ON g.name_id = m.name_id
            WHERE g.month BETWEEN $lookback AND $end),
        hits AS MATERIALIZED (
            SELECT name_id, repo_id, month, pushes FROM all_hits
            WHERE $include_automated OR NOT automated),
        per_repo AS MATERIALIZED (
            SELECT repo_id,
                   arg_max(name_id, month) FILTER (WHERE month >= $start) AS name_id,
                   coalesce(sum(pushes) FILTER (WHERE month >= $start), 0) AS pushes,
                   bool_or(pushes > 0 AND month <= $start) AS in_start,
                   bool_or(pushes > 0 AND month >= $end_window) AS in_end
            FROM hits GROUP BY repo_id),
        top AS MATERIALIZED (
            SELECT * FROM per_repo WHERE pushes > 0 ORDER BY pushes DESC, repo_id LIMIT {TOP_N}),
        auto_repos AS MATERIALIZED (
            SELECT repo_id, arg_max(name_id, month) AS name_id, sum(pushes) AS pushes
            FROM all_hits WHERE automated AND month >= $start
            GROUP BY repo_id HAVING sum(pushes) > 0),
        auto_top AS MATERIALIZED (
            SELECT * FROM auto_repos ORDER BY pushes DESC, repo_id LIMIT {AUTOMATED_NAMES}),
        -- Repos that stuck: each start year's matched repos (gh_repo_cohorts.parquet,
        -- built by sql/repo_cohorts.sql) and how many were still active a year later.
        cohorts AS MATERIALIZED (
            SELECT year(c.first_month) AS year, count(*) AS new_repos,
                   count(*) FILTER (WHERE c.kept) AS kept
            FROM gh_repo_cohorts c
            WHERE c.repo_id IN (SELECT repo_id FROM matched WHERE NOT automated)
            GROUP BY year(c.first_month))
        SELECT
            (SELECT list({{'month': month, 'pushes': pushes}})
               FROM (SELECT month, sum(pushes) AS pushes FROM hits GROUP BY month)),
            (SELECT list({{'name': n.repo_name, 'pushes': t.pushes}}
                         ORDER BY t.pushes DESC, n.repo_name)
               FROM top t JOIN gh_repo_names n ON n.name_id = t.name_id),
            (SELECT coalesce(sum(pushes), 0) FROM per_repo),
            (SELECT count(*) FILTER (WHERE in_start) FROM per_repo),
            (SELECT count(*) FILTER (WHERE in_end) FROM per_repo),
            (SELECT count(*) FROM auto_repos),
            (SELECT coalesce(sum(pushes), 0) FROM auto_repos),
            (SELECT list(n.repo_name ORDER BY t.pushes DESC, t.repo_id)
               FROM auto_top t JOIN gh_repo_names n ON n.name_id = t.name_id),
            (SELECT coalesce(sum(pushes), 0) FROM all_hits WHERE month >= $start),
            (SELECT list({{'month': w.month, 'repos': w.repos}})
               FROM (SELECT s.month, count(DISTINCT h.repo_id) AS repos
                     FROM (SELECT unnest(generate_series($start, $end, INTERVAL 1 MONTH))::DATE
                           AS month) s
                     JOIN hits h ON h.pushes > 0
                      AND h.month BETWEEN s.month - INTERVAL 2 MONTH AND s.month
                     GROUP BY s.month) w),
            (SELECT count(*) FILTER (WHERE pushes > 0) FROM per_repo),
            (SELECT list({{'year': year, 'new_repos': new_repos, 'kept': kept}} ORDER BY year)
               FROM cohorts)
    """, {**params, "lookback": lookback, "start": start, "end": end,
          "end_window": add_months(end, -2), "include_automated": include_automated}).fetchone()
    return GhMatches(
        monthly={row["month"]: int(row["pushes"]) for row in monthly or []},
        top_repos=tuple(RepoMatch(name=r["name"], pushes=int(r["pushes"]),
                                  url=f"https://github.com/{r['name']}") for r in top or []),
        range_pushes=int(range_pushes),
        start_repos=start_repos,
        end_repos=end_repos,
        automated_repos=automated_repos,
        automated_pushes=int(automated_pushes),
        automated_names=tuple(automated_names or ()),
        all_range_pushes=int(all_range_pushes),
        repos_by_month={row["month"]: int(row["repos"]) for row in repos_by_month or []},
        range_repos=int(range_repos),
        cohorts=tuple(Cohort(row["year"], row["new_repos"], row["kept"]) for row in cohorts or []))


def gh_monthly_matches(con: duckdb.DuckDBPyConnection, query: Query,
                       start: date, end: date) -> dict[date, int]:
    """Matched GitHub pushes per month, start to end inclusive; months with none are absent.

    Automated repos are left out.
    """
    return gh_matches(con, query, start, start, end).monthly


def term_counts(con: duckdb.DuckDBPyConnection, terms: list[str], start: date,
                end: date) -> dict[str, tuple[int, int]]:
    """Per term: matched HN stories and distinct non-automated repos with pushes, start..end.

    For the AI assist's checkboxes. Each table is read once for all terms, and
    every pattern is a parameter ($p0, $p1, ...).
    """
    if not terms:
        return {}
    patterns = {f"p{i}": parse_query(term).include_pattern for i, term in enumerate(terms)}
    stories = con.execute(
        "SELECT " + ", ".join(f"count(*) FILTER (WHERE regexp_matches({HN_TEXT}, ${key}))"
                              for key in patterns)
        + " FROM hn_stories WHERE month BETWEEN $start AND $end",
        {**patterns, "start": start, "end": end}).fetchone()
    flags = ", ".join(f"regexp_matches({GH_TEXT}, ${key}) AS {key}" for key in patterns)
    any_flag = " OR ".join(patterns)
    repos = con.execute(f"""
        WITH named AS MATERIALIZED (
            SELECT * FROM (SELECT name_id, {flags} FROM gh_repo_names WHERE NOT automated)
            WHERE {any_flag}),
        hits AS MATERIALIZED (
            SELECT DISTINCT n.*, g.repo_id FROM gh_name_month g JOIN named n USING (name_id)
            WHERE g.month BETWEEN $start AND $end AND g.pushes > 0)
        SELECT {", ".join(f"count(DISTINCT repo_id) FILTER (WHERE {key})" for key in patterns)}
        FROM hits
    """, {**patterns, "start": start, "end": end}).fetchone()
    return {term: (int(stories[i]), int(repos[i])) for i, term in enumerate(terms)}


def topic_counts(con: duckdb.DuckDBPyConnection, text: str, start: date,
                 end: date) -> tuple[int, int]:
    """Matched HN stories and distinct non-automated repos with pushes for a whole query.

    Includes minus excludes, start..end; for the category table's evidence rule.
    """
    query = parse_query(text)
    hn_condition, hn_params = match_condition(HN_TEXT, query)
    stories = con.execute(
        f"SELECT count(*) FROM hn_stories WHERE month BETWEEN $start AND $end AND {hn_condition}",
        {**hn_params, "start": start, "end": end}).fetchone()[0]
    gh_condition, gh_params = match_condition(GH_TEXT, query)
    repos = con.execute(f"""
        WITH named AS MATERIALIZED (
            SELECT name_id FROM gh_repo_names WHERE NOT automated AND {gh_condition})
        SELECT count(DISTINCT g.repo_id) FROM gh_name_month g JOIN named n USING (name_id)
        WHERE g.month BETWEEN $start AND $end AND g.pushes > 0
    """, {**gh_params, "start": start, "end": end}).fetchone()[0]
    return int(stories), int(repos)



def term_history(con: duckdb.DuckDBPyConnection,
                 terms: list[str]) -> dict[str, tuple[date | None, date | None]]:
    """Per term: the first month of steady use on HN and on GitHub, over all the data.

    Steady use means SUSTAINED matches within 12 months (first_sustained); GitHub
    counts distinct non-automated repos with pushes each month. Patterns are
    parameters, and each table is read once for all terms.
    """
    if not terms:
        return {}
    patterns = {f"p{i}": parse_query(term).include_pattern for i, term in enumerate(terms)}
    hn_rows = con.execute(
        "SELECT month, " + ", ".join(f"count(*) FILTER (WHERE regexp_matches({HN_TEXT}, ${key}))"
                                     for key in patterns)
        + " FROM hn_stories GROUP BY month", patterns).fetchall()
    flags = ", ".join(f"regexp_matches({GH_TEXT}, ${key}) AS {key}" for key in patterns)
    any_flag = " OR ".join(patterns)
    gh_rows = con.execute(f"""
        WITH named AS MATERIALIZED (
            SELECT * FROM (SELECT name_id, {flags} FROM gh_repo_names WHERE NOT automated)
            WHERE {any_flag})
        SELECT g.month, {", ".join(f"count(DISTINCT g.repo_id) FILTER (WHERE n.{key})"
                                   for key in patterns)}
        FROM gh_name_month g JOIN named n USING (name_id)
        WHERE g.pushes > 0 GROUP BY g.month
    """, patterns).fetchall()
    history = {}
    for i, term in enumerate(terms):
        hn = first_sustained({row[0]: row[i + 1] for row in hn_rows}, SUSTAINED)
        gh = first_sustained({row[0]: row[i + 1] for row in gh_rows}, SUSTAINED)
        history[term] = (hn, gh)
    return history

def check_range(start: date, end: date) -> None:
    """Raise ValueError, with a message for the user, unless start–end is a valid range."""
    if start.day != 1 or end.day != 1:
        raise ValueError("Start and end must be the first day of a month.")
    if start < FIRST_MONTH:
        raise ValueError("Pick a start month from January 2015 on.")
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
    gh_repos: int = 0            # distinct repos with pushes in this month or the two before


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
    gh_start_repos: int
    gh_end_repos: int
    # What matched (spec section 2): top stories and repos in start..end.
    top_stories: tuple[StoryMatch, ...]
    top_repos: tuple[RepoMatch, ...]
    top_repo_share: float | None
    # Automated repos (docs/specs/2026-10-08-automated-repos-design.md): whether
    # they're included, and the matched ones in start..end either way.
    include_automated: bool
    automated_repos: int
    automated_share: float | None
    automated_names: tuple[str, ...]
    gh_range_repos: int = 0      # distinct matched repos with pushes in start..end
    # Matched repos by start year, whatever the range (Repos that stuck, Dec 11).
    cohorts: tuple[Cohort, ...] = ()


def monthly_totals(con: duckdb.DuckDBPyConnection, start: date, end: date,
                   include_automated: bool = False) -> tuple[dict[date, int], dict[date, int]]:
    """All HN stories and GitHub pushes per month, start to end inclusive.

    GitHub totals always leave out excluded repos' pushes (test systems and
    bots), and automated repos' pushes unless include_automated.
    """
    hn = con.execute("SELECT month, stories FROM hn_totals WHERE month BETWEEN ? AND ?",
                     [start, end]).fetchall()
    gh = con.execute("""
        SELECT t.month, t.pushes - coalesce(a.excluded, 0)
                        - CASE WHEN $include THEN 0 ELSE coalesce(a.pushes, 0) END
        FROM gh_totals t LEFT JOIN gh_automated_month a ON a.month = t.month
        WHERE t.month BETWEEN $start AND $end
    """, {"include": include_automated, "start": start, "end": end}).fetchall()
    return dict(hn), dict(gh)


def search(terms: str, start: date, end: date,
           con: duckdb.DuckDBPyConnection | None = None,
           include_automated: bool = False) -> SearchResult:
    """Talk vs code for one topic, month by month (spec section 2).

    Automated GitHub repos are left out of matches and totals unless
    include_automated. Raises ValueError with a user-facing message for bad
    terms or ranges.
    Fetches up to 2 months before `start` so each 3-month average is full,
    but never before FIRST_MONTH.
    """
    query = parse_query(terms)
    check_range(start, end)
    con = con if con is not None else open_data()
    check_builds(con)

    lookback = max(add_months(start, -2), FIRST_MONTH)
    months = month_range(lookback, end)
    first = months.index(start)
    hn = hn_matches(con, query, lookback, start, end)
    gh = gh_matches(con, query, lookback, start, end, include_automated)
    hn_monthly, gh_monthly = hn.monthly, gh.monthly
    hn_totals, gh_totals = monthly_totals(con, lookback, end, include_automated)
    # Check again: a file replaced while the queries above ran (a refresh
    # finishing mid-search) would otherwise mix builds in this one result.
    check_builds(con)

    hn_share = shares(hn_monthly, hn_totals, months)
    gh_share = shares(gh_monthly, gh_totals, months)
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
    hn_start_stories = sum(hn_monthly.get(m, 0) for m in months[:first + 1])
    hn_end_stories = sum(hn_monthly.get(m, 0) for m in months[-3:])

    # A later start only helps if matches exist later in the range.
    in_range = months[first:]
    notes = []
    if hn_index is None:
        notes.append(
            "No Hacker News matches at the start of the range. Try a later start month."
            if any(hn_monthly.get(m) for m in in_range)
            else "No Hacker News stories match this search in the selected months.")
    if gh_index is None:
        notes.append(
            "No GitHub matches at the start of the range. Try a later start month."
            if any(gh_monthly.get(m) for m in in_range)
            else "No GitHub repos match this search in the selected months.")
    elif hn_index is not None and gh_index[-1] == 0:
        notes.append("No GitHub matches at the end of the range, so talk and code can't be compared.")
    if hn_index is not None and min(hn_start_stories, hn_end_stories) < MIN_STORIES:
        notes.append(f"Talk growth is rough: it rests on fewer than {MIN_STORIES} Hacker News "
                     "stories at the start or end of the range. Try a wider range or more terms.")
    # Skipped when code vanished by the end: that note already says it.
    if gh_index is not None and gh_index[-1] != 0 and min(gh.start_repos, gh.end_repos) < MIN_REPOS:
        notes.append(f"Code growth is rough: it rests on fewer than {MIN_REPOS} GitHub repos "
                     "at the start or end of the range. Try a wider range or more terms.")
    top_share = gh.top_repos[0].pushes / gh.range_pushes if gh.top_repos else None
    if top_share is not None and top_share > CONCENTRATION:
        notes.append(f"{top_share:.0%} of matched GitHub pushes come from one repo, "
                     f"{gh.top_repos[0].name}. This trend may reflect one project, "
                     "not the whole field.")

    rows = tuple(
        MonthRow(
            month=m,
            hn_stories=hn_monthly.get(m, 0),
            gh_pushes=gh_monthly.get(m, 0),
            hn_share=hn_share[first + i],
            gh_share=gh_share[first + i],
            hn_avg=hn_avg[i],
            gh_avg=gh_avg[i],
            hn_index=hn_index[i] if hn_index else None,
            gh_index=gh_index[i] if gh_index else None,
            signal_to_code=signal[i],
            gh_repos=gh.repos_by_month.get(m, 0),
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
        gh_start_pushes=sum(gh_monthly.get(m, 0) for m in months[:first + 1]),
        gh_end_pushes=sum(gh_monthly.get(m, 0) for m in months[-3:]),
        gh_start_repos=gh.start_repos,
        gh_end_repos=gh.end_repos,
        top_stories=hn.top_stories,
        top_repos=gh.top_repos,
        top_repo_share=top_share,
        include_automated=include_automated,
        automated_repos=gh.automated_repos,
        automated_share=(gh.automated_pushes / gh.all_range_pushes
                         if gh.all_range_pushes else None),
        automated_names=gh.automated_names,
        gh_range_repos=gh.range_repos,
        cohorts=gh.cohorts,
    )


