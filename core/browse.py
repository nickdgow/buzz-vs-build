"""Load the prebuilt category momentum file, and pick each table's order and the featured topics.

The file comes from `python -m pipeline.build_categories` and carries the HN and
GitHub build IDs it was made from. A missing, unreadable, or stale file returns
None, and the page falls back to the Try chips rather than show wrong numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from core.momentum import Cuts, gap_size, strength

CATEGORY_FILE = "category_topics.parquet"
UNLABELED = ("New this year", "Thin data")
MIN_FEATURED = 100      # stories and repos in the last 12 months for a story or gap card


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


@dataclass(frozen=True)
class Browse:
    """Every topic row plus the typical topics' cut-offs for each side."""

    rows: tuple[TopicRow, ...]
    talk: Cuts
    build: Cuts


def load_browse(con: duckdb.DuckDBPyConnection, data_dir: Path) -> Browse | None:
    """The category file from data_dir, or None if it's missing, unreadable, or from other builds."""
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
        rows = con.execute(
            "SELECT category, label, terms, talk, build, talk_pct, build_pct, stories_12m, "
            "repos_12m, signal, best_preset, talk_series, build_series, quiet "
            "FROM read_parquet(?) ORDER BY ord", [str(path)]).fetchall()
        talk, build = (Cuts(float(meta[f"{side}_low"]), float(meta[f"{side}_median"]),
                            float(meta[f"{side}_high"])) for side in ("talk", "build"))
    except (duckdb.Error, KeyError, ValueError):
        return None
    return Browse(tuple(TopicRow(*r[:11], tuple(r[11]), tuple(r[12]), bool(r[13])) for r in rows),
                  talk, build)


def browse_stamp(data_dir: Path) -> int | None:
    """The category file's modification time (ns), or None if it's missing; keys the app's cache."""
    path = Path(data_dir) / CATEGORY_FILE
    return path.stat().st_mtime_ns if path.exists() else None


def _group(row: TopicRow) -> int:
    """0 for labeled rows, 1 for New this year, 2 for Thin data."""
    return UNLABELED.index(row.signal) + 1 if row.signal in UNLABELED else 0


def table(browse: Browse, category: str) -> list[TopicRow]:
    """A category's rows: strongest movers first, then New this year, then Thin data."""
    rows = [r for r in browse.rows if r.category == category]
    return sorted(rows, key=lambda r: (_group(r), -strength(r.talk_pct, r.build_pct)))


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
