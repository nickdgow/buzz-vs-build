"""The typical topic: everyday tech terms that searches are compared with.

The reference file (`pipeline/build_reference.py`) holds monthly averages for 87
everyday tech terms. The result page compares a topic's talk-vs-building ratio and
its building growth with the typical term's over the same dates (the verdict was
removed Nov 6, 2026: docs/specs/2026-11-06-result-page-redesign-design.md).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import median

import duckdb

from core.metrics import add_months
from core.query import parse_query
from core.search import CONCENTRATION, MIN_REPOS, MIN_STORIES, SearchResult

MIN_MARKET_TERMS = 20        # usable reference terms needed at a start month
REFERENCE_FILE = "reference_month.parquet"


@dataclass(frozen=True)
class RefMonth:
    """One reference term's month: matched HN stories and the 3-month average shares."""

    hn_stories: int
    hn_avg: float
    gh_avg: float
    gh_avg_all: float


@dataclass(frozen=True)
class Reference:
    """The market: monthly averages per reference term."""

    terms: dict[str, dict[date, RefMonth]]


def _ratio(hn_start: float, gh_start: float, hn_end: float, gh_end: float) -> float:
    """Talk growth over building growth from a start month to the end."""
    return (hn_end / hn_start) / (gh_end / gh_start)


def _window(series: dict[date, RefMonth], month: date) -> int:
    """Matched HN stories in the 3 months ending at `month`."""
    months = (add_months(month, -2), add_months(month, -1), month)
    return sum(series[m].hn_stories for m in months if m in series)


def _term_ratio(series: dict[date, RefMonth], start: date, end: date,
                include_automated: bool) -> float | None:
    """A reference term's ratio from start to end, or None if it isn't usable there."""
    first, last = series.get(start), series.get(end)
    if first is None or last is None:
        return None
    if _window(series, start) < MIN_STORIES or _window(series, end) < MIN_STORIES:
        return None
    gh_first, gh_last = ((first.gh_avg_all, last.gh_avg_all) if include_automated
                         else (first.gh_avg, last.gh_avg))
    if min(first.hn_avg, last.hn_avg, gh_first, gh_last) <= 0:
        return None
    return _ratio(first.hn_avg, gh_first, last.hn_avg, gh_last)


def evidence_reasons(result: SearchResult) -> tuple[str, ...]:
    """Why the result is too thin for a verdict, using the search notes' rules; empty if fine."""
    reasons = []
    if result.months and (result.months[0].hn_index is None or result.months[0].gh_index is None):
        reasons.append("missing_index")
    if min(result.hn_start_stories, result.hn_end_stories) < MIN_STORIES:
        reasons.append("thin_hn")
    if min(result.gh_start_repos, result.gh_end_repos) < MIN_REPOS:
        reasons.append("thin_repos")
    if result.top_repo_share is not None and result.top_repo_share > CONCENTRATION:
        reasons.append("concentrated")
    return tuple(reasons)


def _other_terms(result: SearchResult, reference: Reference) -> dict[str, dict[date, RefMonth]]:
    """Reference terms except the topic's own (a market term searched exactly)."""
    return {term: series for term, series in reference.terms.items()
            if parse_query(term) != result.query}


def typical_ratio(result: SearchResult, reference: Reference | None) -> float | None:
    """The market's talk-vs-building ratio for the result's own start and end.

    None without a reference or with fewer than MIN_MARKET_TERMS usable terms.
    """
    if reference is None:
        return None
    ratios = [ratio for series in _other_terms(result, reference).values()
              if (ratio := _term_ratio(series, result.start, result.end,
                                       result.include_automated)) is not None]
    return median(ratios) if len(ratios) >= MIN_MARKET_TERMS else None


def typical_building_growth(result: SearchResult, reference: Reference | None) -> float | None:
    """The typical topic's GitHub growth over the result's own start and end.

    The median, over reference terms except the topic's own, of the 3-month
    average share at end ÷ at start − 1, with all pushes when the toggle is on.
    Terms with no building at the start are skipped. None without a reference or
    with fewer than MIN_MARKET_TERMS usable terms. Used by the building-only view.
    """
    if reference is None:
        return None
    growths = []
    for series in _other_terms(result, reference).values():
        first, last = series.get(result.start), series.get(result.end)
        if first is None or last is None:
            continue
        then, now = ((first.gh_avg_all, last.gh_avg_all) if result.include_automated
                     else (first.gh_avg, last.gh_avg))
        if then > 0:
            growths.append(now / then - 1)
    return median(growths) if len(growths) >= MIN_MARKET_TERMS else None


def typical_series(result: SearchResult, reference: Reference | None,
                   months: list[date]) -> dict[date, float]:
    """The typical topic's talk-vs-building ratio from the result's start to each month.

    Same rules as typical_ratio (the topic's own term left out, the toggle followed).
    Months with fewer than MIN_MARKET_TERMS usable terms are left out.
    """
    if reference is None:
        return {}
    terms = list(_other_terms(result, reference).values())
    series = {}
    for month in months:
        ratios = [ratio for s in terms
                  if (ratio := _term_ratio(s, result.start, month,
                                           result.include_automated)) is not None]
        if len(ratios) >= MIN_MARKET_TERMS:
            series[month] = median(ratios)
    return series


def load_reference(con: duckdb.DuckDBPyConnection, data_dir: Path) -> Reference | None:
    """The market from data_dir, or None if its file is missing, unreadable, or from other builds.

    An unreadable file (an interrupted build, say) only hides the verdict; search still works.
    """
    path = Path(data_dir) / REFERENCE_FILE
    if not path.exists():
        return None
    try:
        meta = dict(con.execute("SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)",
                                [str(path)]).fetchall())
        builds = dict(con.execute("SELECT file_group, any_value(build_id) FROM build_ids "
                                  "GROUP BY file_group").fetchall())
        if (meta.get("hn_build_id") != builds.get("hn_stories")
                or meta.get("gh_build_id") != builds.get("gh_repo_names")):
            return None
        rows = con.execute(
            "SELECT term, month, hn_stories, hn_avg, gh_avg, gh_avg_all FROM read_parquet(?)",
            [str(path)]).fetchall()
    except duckdb.Error:
        return None
    terms: dict[str, dict[date, RefMonth]] = {}
    for term, month, stories, hn_avg, gh_avg, gh_avg_all in rows:
        terms.setdefault(term, {})[month] = RefMonth(stories, hn_avg, gh_avg, gh_avg_all)
    return Reference(terms)


def reference_stamp(data_dir: Path) -> int | None:
    """The market file's modification time (ns), or None if it's missing; keys the app's cache."""
    path = Path(data_dir) / REFERENCE_FILE
    return path.stat().st_mtime_ns if path.exists() else None
