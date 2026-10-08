"""Build the three search-ready GitHub files from data/gh_repo_month.parquet.

- gh_repo_names.parquet: one row per distinct (repo_id, repo_name), with an
  integer name_id, a lowercased copy (name_lc) for matching, and an
  `automated` flag (the same for every name of a repo).
- gh_name_month.parquet: pushes per name_id per month, with repo_id so search
  can group renamed repos without another join.
- gh_automated_month.parquet: pushes per month from automated repos, so search
  can leave them out of the GitHub totals too.

Search matches the ~22M lowercase names, then sums pushes by integer ID,
about 4x faster than joining on text (docs/specs/2026-10-07-search-design.md).
All three files carry one build_id in their Parquet metadata, and search refuses
files from different builds. Rebuild whenever gh_repo_month.parquet changes
(export_gh_index's merge step does this).

Usage:
    python -m pipeline.build_gh_names
"""

from __future__ import annotations

import uuid
from pathlib import Path

import duckdb

DATA_DIR = Path("data")
REPO_MONTH_PATH = DATA_DIR / "gh_repo_month.parquet"
NAMES_PATH = DATA_DIR / "gh_repo_names.parquet"
NAME_MONTH_PATH = DATA_DIR / "gh_name_month.parquet"
AUTOMATED_MONTH_PATH = DATA_DIR / "gh_automated_month.parquet"
# A repo is automated when its median month (months with pushes) has more than
# this many pushes per contributor (docs/specs/2026-10-08-automated-repos-design.md).
# Humans don't work this way: 20 famous projects have medians of 1 to 31.
AUTOMATED_PUSHES_PER_CONTRIBUTOR = 300


def sql_path(path: Path) -> str:
    """A file path as a SQL string literal. Paths come from our code, never from users."""
    return "'" + str(path).replace("'", "''") + "'"


def build_names(repo_month: Path, names: Path, name_month: Path,
                automated_month: Path | None = None) -> str:
    """Write the three search files from repo_month, stamped with one new build ID; return it.

    automated_month defaults to gh_automated_month.parquet next to `names`.
    """
    automated_month = automated_month or names.with_name(AUTOMATED_MONTH_PATH.name)
    build_id = uuid.uuid4().hex
    options = f"FORMAT parquet, COMPRESSION zstd, KV_METADATA {{build_id: '{build_id}'}}"
    con = duckdb.connect()
    con.execute(f"""
        CREATE TEMP TABLE automated AS
        SELECT repo_id,
               median(pushes / contributors) > {AUTOMATED_PUSHES_PER_CONTRIBUTOR} AS automated
        FROM read_parquet(?) WHERE pushes > 0 AND contributors > 0 GROUP BY repo_id
    """, [str(repo_month)])
    con.execute(f"""
        COPY (SELECT row_number() OVER () AS name_id, r.repo_id, r.repo_name,
                     lower(r.repo_name) AS name_lc, coalesce(a.automated, false) AS automated
              FROM (SELECT DISTINCT repo_id, repo_name FROM read_parquet(?)) r
              LEFT JOIN automated a ON a.repo_id = r.repo_id)
        TO {sql_path(names)} ({options})
    """, [str(repo_month)])
    # IS NOT DISTINCT FROM keeps the index's (NULL, NULL) repo row joined.
    con.execute(f"""
        COPY (SELECT n.name_id, n.repo_id, g.month, g.pushes
              FROM read_parquet(?) g JOIN read_parquet(?) n
                ON g.repo_id IS NOT DISTINCT FROM n.repo_id
               AND g.repo_name IS NOT DISTINCT FROM n.repo_name
              ORDER BY g.month)
        TO {sql_path(name_month)} ({options})
    """, [str(repo_month), str(names)])
    con.execute(f"""
        COPY (SELECT g.month, sum(g.pushes)::BIGINT AS pushes
              FROM read_parquet(?) g JOIN automated a ON a.repo_id = g.repo_id
              WHERE a.automated GROUP BY g.month ORDER BY g.month)
        TO {sql_path(automated_month)} ({options})
    """, [str(repo_month)])
    return build_id


def main() -> None:
    """Build all three files from the local GitHub index and report their sizes."""
    build_id = build_names(REPO_MONTH_PATH, NAMES_PATH, NAME_MONTH_PATH)
    for path in (NAMES_PATH, NAME_MONTH_PATH, AUTOMATED_MONTH_PATH):
        rows = duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
        print(f"{path}: {rows:,} rows, {path.stat().st_size / 2**20:,.0f} MiB")
    print(f"build_id {build_id}")


if __name__ == "__main__":
    main()
