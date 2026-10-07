"""Build the two search-ready GitHub files from data/gh_repo_month.parquet.

- gh_repo_names.parquet: one row per distinct (repo_id, repo_name), with an
  integer name_id and a lowercased copy (name_lc) for matching.
- gh_name_month.parquet: pushes per name_id per month, with repo_id so search
  can group renamed repos without another join.

Search matches the ~22M lowercase names, then sums pushes by integer ID,
about 4x faster than joining on text (docs/specs/2026-10-07-search-design.md).
Both files carry one build_id in their Parquet metadata, and search refuses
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


def sql_path(path: Path) -> str:
    """A file path as a SQL string literal. Paths come from our code, never from users."""
    return "'" + str(path).replace("'", "''") + "'"


def build_names(repo_month: Path, names: Path, name_month: Path) -> str:
    """Write both search files from repo_month, stamped with one new build ID; return it."""
    build_id = uuid.uuid4().hex
    options = f"FORMAT parquet, COMPRESSION zstd, KV_METADATA {{build_id: '{build_id}'}}"
    con = duckdb.connect()
    con.execute(f"""
        COPY (SELECT row_number() OVER () AS name_id, repo_id, repo_name,
                     lower(repo_name) AS name_lc
              FROM (SELECT DISTINCT repo_id, repo_name FROM read_parquet(?)))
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
    return build_id


def main() -> None:
    """Build both files from the local GitHub index and report their sizes."""
    build_id = build_names(REPO_MONTH_PATH, NAMES_PATH, NAME_MONTH_PATH)
    for path in (NAMES_PATH, NAME_MONTH_PATH):
        rows = duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
        print(f"{path}: {rows:,} rows, {path.stat().st_size / 2**20:,.0f} MiB")
    print(f"build_id {build_id}")


if __name__ == "__main__":
    main()
