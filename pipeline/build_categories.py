"""Build data/category_topics.parquet: each category topic's 12-month momentum and label.

Runs every topic in pipeline/categories.py, and the 87 reference topics as the
typical baseline, through search() locally. Each topic's Past-year range (the one
Home's findings link to) also gets its thin flag and stable patterns, from the
topic page's own test. Rebuild after any data rebuild (after build_reference), or
after editing the categories. About 10 minutes, local only.

Usage:
    python -m pipeline.build_categories

Stops with exit code 1 when data/reference_month.parquet is missing or stale.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import duckdb

from app.view import building_only, preset_range
from core.browse import CATEGORY_FILE, TopicRow
from core.metrics import add_months
from core.momentum import Cuts, cuts, momentum, percentile, side_state, signal
from core.search import (DATA_DIR, FIRST_MONTH, LAST_MONTH, SearchResult, open_data, search,
                         topic_counts)
from core.takeaways import side_patterns
from core.verdict import Reference, evidence_reasons, load_reference
from pipeline.build_gh_names import sql_path
from pipeline.build_reference import REFERENCE_TERMS
from pipeline.categories import CATEGORIES

CATEGORY_PATH = DATA_DIR / CATEGORY_FILE
# A topic opens on Past 5 years, or, when its data starts later, on the longest
# shorter range where its lines start (user decision, Nov 6).
PRESET_ORDER = ("Past 5 years", "Past 3 years", "Past 2 years", "Past year")
MIN_EVIDENCE = 50          # stories and repos in the last 12 months for a label
MIN_QUIET_REPOS = 200      # repos for a building-only (quiet) topic with fewer stories
MAX_TOP_REPO_SHARE = 0.5   # one repo above this share of matched pushes: thin data


def momenta(con: duckdb.DuckDBPyConnection, terms: str, end: date):
    """The 24-month search and its talk and building momentum (a year back from end)."""
    result = search(terms, add_months(end, -23), end, con)
    then, now = result.months[-13], result.months[-1]
    return result, momentum(then.hn_avg, now.hn_avg), momentum(then.gh_avg, now.gh_avg)


def data_rules(stories: int, repos: int, top_repo_share: float | None) -> tuple[bool, bool]:
    """(thin, quiet) for a topic's last 12 months (taxonomy v2 design, "The data rules").

    Talk + building: 50+ stories and 50+ repos. Quiet (building only): under 50
    stories but 200+ repos. Either way no repo may hold more than half the
    matched pushes. Anything else is thin data.
    """
    concentrated = (top_repo_share or 0) > MAX_TOP_REPO_SHARE
    thin = (concentrated or repos < MIN_EVIDENCE
            or (stories < MIN_EVIDENCE and repos < MIN_QUIET_REPOS))
    return thin, not thin and stories < MIN_EVIDENCE


def lines_start(result, quiet: bool = False) -> bool:
    """True when the result's GitHub line (and, unless quiet, its HN line) has a value at the start."""
    first = result.months[0] if result.months else None
    return first is not None and first.gh_index is not None and (quiet or first.hn_index is not None)


def reaches_back(result, quiet: bool = False) -> bool:
    """True when the lines start and building isn't thin at the start or end.

    Thin talk is fine (the tiles flag it); a missing line or too few repos would chart
    from almost nothing. A quiet topic needs only its GitHub line.
    """
    return lines_start(result, quiet) and "thin_repos" not in evidence_reasons(result)


def best_preset(con: duckdb.DuckDBPyConnection, terms: str, end: date,
                quiet: bool = False) -> str:
    """Past 5 years, unless the topic's data starts later: then the longest shorter preset
    that `reaches_back`. A topic thin at every range but present for years (Zero trust,
    htmx) gets the longest preset whose lines start; else Past year."""
    results = {}
    for preset in PRESET_ORDER:
        try:
            results[preset] = search(terms, *preset_range(preset, FIRST_MONTH, end), con)
        except ValueError:
            continue
        if reaches_back(results[preset], quiet):
            return preset
    return next((p for p, r in results.items() if lines_start(r, quiet)), PRESET_ORDER[-1])


def year_flags(result: SearchResult,
               reference: Reference | None) -> tuple[bool, str | None, str | None]:
    """(year_thin, talk_pattern, build_pattern) for a topic's Past-year result.

    year_thin is any thin flag the topic page would show; the patterns ("high" / "low",
    or None) come from the same side_patterns call the page makes, building-only test
    included, so a Home finding is always repeated on its topic page.
    """
    patterns = {p.side: p.direction
                for p in side_patterns(result, reference, building=building_only(result))}
    return bool(evidence_reasons(result)), patterns.get("talk"), patterns.get("build")


def build_categories(con: duckdb.DuckDBPyConnection, path: Path, categories=CATEGORIES,
                     reference: tuple[str, ...] = REFERENCE_TERMS, end: date = LAST_MONTH) -> int:
    """Write one row per category topic to `path`, stamped with build IDs and cut-offs.

    The typical topic for the Past-year patterns is loaded from path's folder; it must
    be current (rebuild order build_gh_names → build_reference → build_categories).
    Returns the number of rows written.
    """
    typical = load_reference(con, Path(path).parent)
    if typical is None:
        print("  No current reference file: no Home findings. Run build_reference first.",
              flush=True)
    typical_talk, typical_build = [], []
    for term in reference:
        _, talk, build = momenta(con, term, end)
        typical_talk += [talk] if talk is not None else []
        typical_build += [build] if build is not None else []
    talk_cuts, build_cuts = cuts(typical_talk), cuts(typical_build)

    rows, year_start = [], add_months(end, -11)
    for category, topics in categories:
        for label, terms in topics:
            result, talk, build = momenta(con, terms, end)
            stories = sum(m.hn_stories for m in result.months[-12:])
            repos = topic_counts(con, terms, year_start, end)[1]
            thin, quiet = data_rules(stories, repos, result.top_repo_share)
            year_thin, talk_pattern, build_pattern = year_flags(
                search(terms, *preset_range("Past year", FIRST_MONTH, end), con), typical)
            label_text = signal(side_state(talk, talk_cuts), side_state(build, build_cuts), thin,
                                quiet)
            rows.append(TopicRow(
                category=category, label=label, terms=terms, talk=talk, build=build,
                talk_pct=0.5 if talk is None else percentile(talk, typical_talk),
                build_pct=0.5 if build is None else percentile(build, typical_build),
                stories_12m=stories, repos_12m=repos, signal=label_text,
                best_preset=best_preset(con, terms, end, quiet),
                talk_series=tuple(m.hn_avg for m in result.months),
                build_series=tuple(m.gh_avg for m in result.months), quiet=quiet,
                year_thin=year_thin, talk_pattern=talk_pattern, build_pattern=build_pattern))
            print(f"  {category} · {label}: {label_text}", flush=True)
    write_category_file(con, path, rows, talk_cuts, build_cuts)
    return len(rows)


def write_category_file(con: duckdb.DuckDBPyConnection, path: Path, rows: list[TopicRow],
                        talk: Cuts, build: Cuts) -> None:
    """Write rows to `path` in order, stamped with con's build IDs and the cut-offs."""
    builds = dict(con.execute("SELECT file_group, any_value(build_id) FROM build_ids "
                              "GROUP BY file_group").fetchall())
    out = duckdb.connect()
    out.execute("CREATE TABLE c (ord INTEGER, category VARCHAR, label VARCHAR, terms VARCHAR, "
                "talk DOUBLE, build DOUBLE, talk_pct DOUBLE, build_pct DOUBLE, "
                "stories_12m BIGINT, repos_12m BIGINT, signal VARCHAR, best_preset VARCHAR, "
                "talk_series DOUBLE[], build_series DOUBLE[], quiet BOOLEAN, "
                "year_thin BOOLEAN, talk_pattern VARCHAR, build_pattern VARCHAR)")
    out.executemany("INSERT INTO c VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [(i, r.category, r.label, r.terms, r.talk, r.build, r.talk_pct, r.build_pct,
                      r.stories_12m, r.repos_12m, r.signal, r.best_preset, list(r.talk_series),
                      list(r.build_series), r.quiet, r.year_thin, r.talk_pattern,
                      r.build_pattern) for i, r in enumerate(rows)])
    # Every value below comes from our own files and arithmetic, never from users.
    meta = {"hn_build_id": builds["hn_stories"], "gh_build_id": builds["gh_repo_names"],
            **{f"talk_{k}": repr(getattr(talk, k)) for k in ("low", "median", "high")},
            **{f"build_{k}": repr(getattr(build, k)) for k in ("low", "median", "high")}}
    kv = "KV_METADATA {" + ", ".join(f"{k}: '{v}'" for k, v in meta.items()) + "}"
    out.execute(f"COPY c TO {sql_path(path)} (FORMAT parquet, {kv})")


def main() -> None:
    """Build the category file from the local data and report its size.

    Stops (exit 1, nothing written) when the reference file is missing or stale: the file
    would carry no Home findings. Run build_reference first.
    """
    con = open_data()
    if load_reference(con, CATEGORY_PATH.parent) is None:
        print("No current reference file, so Home would have no findings. Run "
              "python -m pipeline.build_reference first, then this again.", file=sys.stderr)
        sys.exit(1)
    rows = build_categories(con, CATEGORY_PATH)
    print(f"{CATEGORY_PATH}: {rows} rows, {len(CATEGORIES)} categories")


if __name__ == "__main__":
    main()
