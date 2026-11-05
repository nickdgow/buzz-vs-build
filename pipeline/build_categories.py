"""Build data/category_topics.parquet: each category topic's 12-month momentum and label.

Runs every topic in pipeline/categories.py, and the 87 reference topics as the
typical baseline, through search() locally. Rebuild after any data rebuild, or
after editing the categories. About 10 minutes, local only.

Usage:
    python -m pipeline.build_categories
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb

from app.view import preset_range
from core.browse import CATEGORY_FILE
from core.metrics import add_months
from core.momentum import cuts, momentum, percentile, side_state, signal
from core.search import DATA_DIR, FIRST_MONTH, LAST_MONTH, open_data, search, topic_counts
from core.verdict import evidence_reasons
from pipeline.build_gh_names import sql_path
from pipeline.build_reference import REFERENCE_TERMS
from pipeline.categories import CATEGORIES

CATEGORY_PATH = DATA_DIR / CATEGORY_FILE
# Longest first: a topic opens on the longest range its data supports.
PRESET_ORDER = ("All (since 2015)", "Past 10 years", "Past 5 years", "Past 3 years",
                "Past 2 years (chart only)", "Past year (chart only)")
THIN_REASONS = {"missing_index", "thin_hn", "thin_repos"}
MIN_EVIDENCE = 50          # stories and repos in the last 12 months for a label


def momenta(con: duckdb.DuckDBPyConnection, terms: str, end: date):
    """The 24-month search and its talk and building momentum (a year back from end)."""
    result = search(terms, add_months(end, -23), end, con)
    then, now = result.months[-13], result.months[-1]
    return result, momentum(then.hn_avg, now.hn_avg), momentum(then.gh_avg, now.gh_avg)


def best_preset(con: duckdb.DuckDBPyConnection, terms: str, end: date) -> str:
    """The longest preset whose start has both indexes and enough matches, else Past year."""
    seen = set()
    for preset in PRESET_ORDER:
        span = preset_range(preset, FIRST_MONTH, end)
        if span in seen:
            continue
        seen.add(span)
        try:
            result = search(terms, *span, con)
        except ValueError:
            continue
        if not THIN_REASONS & set(evidence_reasons(result)):
            return preset
    return PRESET_ORDER[-1]


def build_categories(con: duckdb.DuckDBPyConnection, path: Path, categories=CATEGORIES,
                     reference: tuple[str, ...] = REFERENCE_TERMS, end: date = LAST_MONTH) -> int:
    """Write one row per category topic to `path`, stamped with build IDs and cut-offs.

    Returns the number of rows written.
    """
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
            thin = min(stories, repos) < MIN_EVIDENCE
            label_text = signal(side_state(talk, talk_cuts), side_state(build, build_cuts), thin)
            rows.append((len(rows), category, label, terms, talk, build,
                         0.5 if talk is None else percentile(talk, typical_talk),
                         0.5 if build is None else percentile(build, typical_build),
                         stories, repos, label_text, best_preset(con, terms, end),
                         [m.hn_avg for m in result.months], [m.gh_avg for m in result.months]))
            print(f"  {category} · {label}: {label_text}", flush=True)

    builds = dict(con.execute("SELECT file_group, any_value(build_id) FROM build_ids "
                              "GROUP BY file_group").fetchall())
    out = duckdb.connect()
    out.execute("CREATE TABLE c (ord INTEGER, category VARCHAR, label VARCHAR, terms VARCHAR, "
                "talk DOUBLE, build DOUBLE, talk_pct DOUBLE, build_pct DOUBLE, "
                "stories_12m BIGINT, repos_12m BIGINT, signal VARCHAR, best_preset VARCHAR, "
                "talk_series DOUBLE[], build_series DOUBLE[])")
    out.executemany("INSERT INTO c VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
    # Every value below comes from our own files and arithmetic, never from users.
    meta = {"hn_build_id": builds["hn_stories"], "gh_build_id": builds["gh_repo_names"],
            **{f"talk_{k}": repr(getattr(talk_cuts, k)) for k in ("low", "median", "high")},
            **{f"build_{k}": repr(getattr(build_cuts, k)) for k in ("low", "median", "high")}}
    kv = "KV_METADATA {" + ", ".join(f"{k}: '{v}'" for k, v in meta.items()) + "}"
    out.execute(f"COPY c TO {sql_path(path)} (FORMAT parquet, {kv})")
    return len(rows)


def main() -> None:
    """Build the category file from the local data and report its size."""
    rows = build_categories(open_data(), CATEGORY_PATH)
    print(f"{CATEGORY_PATH}: {rows} rows, {len(CATEGORIES)} categories")


if __name__ == "__main__":
    main()
