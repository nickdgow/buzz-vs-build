"""Load the prebuilt category momentum file; pick each table's order, the grid tiles, the
featured topics, and Home's findings.

The file comes from `python -m pipeline.build_categories` and carries the HN and
GitHub build IDs it was made from. A missing, unreadable, or stale file returns
None, and the page falls back to the Try chips rather than show wrong numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from core.momentum import Cuts, gap_size, strength
from core.takeaways import SidePattern, pattern_phrase

CATEGORY_FILE = "category_topics.parquet"
UNLABELED = ("New this year", "Thin data")
# Preset names before Nov 11, still in category files built earlier; read as today's names.
OLD_PRESETS = {"Past year (chart only)": "Past year", "Past 2 years (chart only)": "Past 2 years"}
MIN_FEATURED = 100      # stories and repos in the last 12 months for a story or gap card
# Home's findings columns (Dec 17), with what a file built before them reads as: no thin
# flag and no pattern, so Categories still fills and Home just shows no findings until the
# file is rebuilt. Fixed names, never user text.
FINDINGS_COLUMNS = (("year_thin", "false"), ("talk_pattern", "NULL::VARCHAR"),
                    ("build_pattern", "NULL::VARCHAR"))


@dataclass(frozen=True)
class TopicRow:
    """One topic's 12-month momentum on both sides, its label, and its chart series."""

    category: str
    label: str
    terms: str
    talk: float | None
    build: float | None
    talk_pct: float
    build_pct: float
    stories_12m: int
    repos_12m: int
    signal: str
    best_preset: str
    talk_series: tuple[float, ...]
    build_series: tuple[float, ...]
    quiet: bool = False        # too little HN talk: rated on GitHub building alone
    # The Past-year range the topic page shows (Home findings): any thin flag on it, and
    # each side's stable pattern against the typical topic ("high" / "low"), if any.
    year_thin: bool = False
    talk_pattern: str | None = None
    build_pattern: str | None = None


@dataclass(frozen=True)
class Browse:
    """Every topic row plus the typical topics' cut-offs for each side."""

    rows: tuple[TopicRow, ...]
    talk: Cuts
    build: Cuts


def load_browse(con: duckdb.DuckDBPyConnection, data_dir: Path) -> Browse | None:
    """The category file from data_dir, or None if it's missing, unreadable, or from other builds.

    A file built before Home's findings columns still loads (see FINDINGS_COLUMNS).
    """
    path = Path(data_dir) / CATEGORY_FILE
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
        have = {name for (name,) in con.execute("SELECT name FROM parquet_schema(?)",
                                                [str(path)]).fetchall()}
        findings = ", ".join(name if name in have else f"{default} AS {name}"
                             for name, default in FINDINGS_COLUMNS)
        rows = con.execute(
            "SELECT category, label, terms, talk, build, talk_pct, build_pct, stories_12m, "
            f"repos_12m, signal, best_preset, talk_series, build_series, quiet, {findings} "
            "FROM read_parquet(?) ORDER BY ord",
            [str(path)]).fetchall()
        talk, build = (Cuts(float(meta[f"{side}_low"]), float(meta[f"{side}_median"]),
                            float(meta[f"{side}_high"])) for side in ("talk", "build"))
    except (duckdb.Error, KeyError, ValueError):
        return None
    return Browse(tuple(TopicRow(*r[:10], OLD_PRESETS.get(r[10], r[10]), tuple(r[11]),
                                 tuple(r[12]), bool(r[13]), bool(r[14]), r[15], r[16])
                        for r in rows), talk, build)


def browse_stamp(data_dir: Path) -> int | None:
    """The category file's modification time (ns), or None if it's missing; keys the app's cache."""
    path = Path(data_dir) / CATEGORY_FILE
    return path.stat().st_mtime_ns if path.exists() else None


def _group(row: TopicRow) -> int:
    """0 for labeled rows, 1 for New this year, 2 for Thin data."""
    return UNLABELED.index(row.signal) + 1 if row.signal in UNLABELED else 0


def _movers(rows) -> list[TopicRow]:
    """Strongest movers first, then New this year, then Thin data."""
    return sorted(rows, key=lambda r: (_group(r), -strength(r.talk_pct, r.build_pct)))


def table(browse: Browse, category: str) -> list[TopicRow]:
    """A category's rows: strongest movers first, then New this year, then Thin data."""
    return _movers(r for r in browse.rows if r.category == category)


def all_topics(browse: Browse) -> list[TopicRow]:
    """Every topic in one table (the Categories grid's last tile), strongest movers first."""
    return _movers(browse.rows)


SORTS = ("Biggest movers", "HN stories", "GH pushes", "Story count")   # Dec 20 labels


def sort_rows(rows, how: str) -> list[TopicRow]:
    """A table's rows in one of SORTS' orders. Quiet talk and missing changes go last."""
    movers = _movers(rows)
    if how == "HN stories":
        return sorted(movers, key=lambda r: (r.quiet or r.talk is None, -(r.talk or 0.0)))
    if how == "GH pushes":
        return sorted(movers, key=lambda r: (r.build is None, -(r.build or 0.0)))
    if how == "Story count":
        return sorted(movers, key=lambda r: -r.stories_12m)
    return movers


@dataclass(frozen=True)
class CategoryTile:
    """One Categories grid tile: the category, its topic count, and its biggest-gap topic."""

    category: str
    topics: int
    gap: TopicRow | None


def category_tiles(browse: Browse) -> list[CategoryTile]:
    """A tile per category in file order; the gap is the labeled, non-quiet topic whose talk
    and building pull apart most (the same measure as the featured topics)."""
    tiles: dict[str, list[TopicRow]] = {}
    for r in browse.rows:
        tiles.setdefault(r.category, []).append(r)
    out = []
    for category, rows in tiles.items():
        labeled = [r for r in rows if r.signal not in UNLABELED and not r.quiet
                   and r.talk is not None and r.build is not None]
        gap = max(labeled, key=lambda r: gap_size(r.talk, r.build)) if labeled else None
        out.append(CategoryTile(category, len(rows), gap))
    return out


def featured(browse: Browse) -> tuple[TopicRow | None, list[TopicRow]]:
    """The story card's topic (biggest talk-vs-building gap in size) and up to 3 gap cards.

    Only labeled topics with at least MIN_FEATURED stories and repos qualify, and
    never a quiet topic (it has no talk to split from). Gap cards prefer
    categories not yet shown, then fill from any category.
    """
    labeled = sorted((r for r in browse.rows if r.signal not in UNLABELED and not r.quiet
                      and min(r.stories_12m, r.repos_12m) >= MIN_FEATURED),
                     key=lambda r: (-gap_size(r.talk, r.build), -r.stories_12m))
    if not labeled:
        return None, []
    story, rest = labeled[0], labeled[1:]
    gaps, used = [], {story.category}
    for r in rest:
        if len(gaps) < 3 and r.category not in used:
            gaps.append(r)
            used.add(r.category)
    gaps += [r for r in rest if r not in gaps][:3 - len(gaps)]
    return story, gaps


@dataclass(frozen=True)
class Finding:
    """One Home finding: the topic's row and its lowercase pattern phrase."""

    row: TopicRow
    phrase: str


def _patterns(row: TopicRow) -> tuple[SidePattern, ...]:
    """The row's stored Past-year patterns, each with its side's change (the tile's number)."""
    sides = (("talk", row.talk_pattern, row.talk), ("build", row.build_pattern, row.build))
    return tuple(SidePattern(side, direction, change) for side, direction, change in sides
                 if direction is not None and change is not None)


def home_findings(browse: Browse, limit: int = 3) -> list[Finding]:
    """Up to `limit` findings for Home: the biggest talk-vs-building gaps, one per category.

    A topic qualifies when it is labeled and not quiet, has no thin flag on the Past-year
    range, and has at least one side beyond 9 in 10 of the typical topic, stably (the
    flags the category build stored from the topic page's own test). Fewer qualify,
    fewer findings.
    """
    eligible = sorted((r for r in browse.rows
                       if r.signal not in UNLABELED and not r.quiet and not r.year_thin
                       and r.talk is not None and r.build is not None and _patterns(r)),
                      key=lambda r: -gap_size(r.talk, r.build))
    findings, used = [], set()
    for r in eligible:
        if len(findings) == limit:
            break
        if r.category not in used:
            findings.append(Finding(r, pattern_phrase(_patterns(r))))
            used.add(r.category)
    return findings
