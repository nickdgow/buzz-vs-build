"""Build the four search-ready GitHub files from data/gh_repo_month.parquet.

- gh_repo_names.parquet: one row per distinct (repo_id, repo_name), with an
  integer name_id, a lowercased copy (name_lc) for matching, and an
  `automated` flag (the same for every name of a repo).
- gh_name_month.parquet: pushes per name_id per month, with repo_id so search
  can group renamed repos without another join.
- gh_automated_month.parquet: pushes per month from automated repos (`pushes`),
  so search can leave them out of the GitHub totals too, and pushes from
  excluded repos (`excluded`), which search always leaves out.
- gh_repo_cohorts.parquet: each repo first active from 2016 on, with its first
  month and whether it pushed again 12 to 23 months later (sql/repo_cohorts.sql),
  for the Repos that stuck tile. `--cohorts` rebuilds this file alone.

Excluded repos (test systems, bots, and throwaway-repo farms; see
pipeline/excluded_owners.py) are dropped from the name and name-month files.

Search matches the ~22M lowercase names, then sums pushes by integer ID,
about 4x faster than joining on text (docs/specs/2026-10-07-search-design.md).
All four files carry one build_id in their Parquet metadata, and search refuses
files from different builds. Rebuild whenever gh_repo_month.parquet changes
(export_gh_index's merge step does this).

Usage:
    python -m pipeline.build_gh_names
    python -m pipeline.build_gh_names --cohorts
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

import duckdb

from core.search import COHORT_START, LAST_MONTH
from pipeline.excluded_owners import EXCLUDED_OWNERS, FARM_MAX_MONTHS, FARM_MIN_REPOS

DATA_DIR = Path("data")
REPO_MONTH_PATH = DATA_DIR / "gh_repo_month.parquet"
NAMES_PATH = DATA_DIR / "gh_repo_names.parquet"
NAME_MONTH_PATH = DATA_DIR / "gh_name_month.parquet"
AUTOMATED_MONTH_PATH = DATA_DIR / "gh_automated_month.parquet"
COHORTS_PATH = DATA_DIR / "gh_repo_cohorts.parquet"
COHORTS_SQL = Path(__file__).resolve().parents[1] / "sql" / "repo_cohorts.sql"
# A repo is automated when its median month (months with pushes) has more than
# this many pushes per contributor (docs/specs/2026-10-08-automated-repos-design.md).
# Humans don't work this way: 20 famous projects have medians of 1 to 31.
AUTOMATED_PUSHES_PER_CONTRIBUTOR = 300


# Repo IDs to drop: any repo with a name under a listed owner, or under a farm
# (an owner with at least $farm_repos repos whose median repo has pushes in at
# most $farm_months months). Owner = lowercased name before "/".
EXCLUDED_SQL = """
    CREATE TEMP TABLE excluded AS
    WITH repo_owner AS (
        SELECT repo_id, split_part(lower(repo_name), '/', 1) AS owner,
               count(DISTINCT month) FILTER (WHERE pushes > 0) AS active_months
        FROM read_parquet($repo_month)
        WHERE repo_id IS NOT NULL AND repo_name IS NOT NULL
        GROUP BY ALL),
    farms AS (
        SELECT owner FROM repo_owner GROUP BY owner
        HAVING count(DISTINCT repo_id) >= $farm_repos AND median(active_months) <= $farm_months)
    SELECT DISTINCT repo_id FROM repo_owner
    WHERE list_contains($owners, owner) OR owner IN (SELECT owner FROM farms)
"""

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
    con.execute(EXCLUDED_SQL, {"repo_month": str(repo_month), "owners": list(EXCLUDED_OWNERS),
                               "farm_repos": FARM_MIN_REPOS, "farm_months": FARM_MAX_MONTHS})
    # Keep the index's (NULL, NULL) repo row; excluded IDs are never NULL.
    con.execute(f"""
        COPY (SELECT row_number() OVER () AS name_id, r.repo_id, r.repo_name,
                     lower(r.repo_name) AS name_lc, coalesce(a.automated, false) AS automated
              FROM (SELECT DISTINCT repo_id, repo_name FROM read_parquet(?)) r
              LEFT JOIN automated a ON a.repo_id = r.repo_id
              WHERE r.repo_id NOT IN (SELECT repo_id FROM excluded) OR r.repo_id IS NULL)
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
    # An excluded repo's pushes count once, as excluded, even if it is also automated.
    con.execute(f"""
        COPY (SELECT g.month,
                     coalesce(sum(g.pushes) FILTER (WHERE e.repo_id IS NULL), 0)::BIGINT AS pushes,
                     coalesce(sum(g.pushes) FILTER (WHERE e.repo_id IS NOT NULL), 0)::BIGINT
                         AS excluded
              FROM read_parquet(?) g
              LEFT JOIN automated a ON a.repo_id = g.repo_id
              LEFT JOIN excluded e ON e.repo_id = g.repo_id
              WHERE coalesce(a.automated, false) OR e.repo_id IS NOT NULL
              GROUP BY g.month ORDER BY g.month)
        TO {sql_path(automated_month)} ({options})
    """, [str(repo_month)])
    build_cohorts(name_month, name_month.with_name(COHORTS_PATH.name), build_id)
    return build_id


def build_cohorts(name_month: Path, cohorts: Path, build_id: str | None = None) -> int:
    """Write each new repo's first month and whether it stuck (sql/repo_cohorts.sql).

    Stamped with build_id, or by default the name-month file's own, so search checks it
    with the other GitHub files. Returns the number of repos written.
    """
    con = duckdb.connect()
    if build_id is None:
        build_id = con.execute("SELECT decode(value) FROM parquet_kv_metadata(?) "
                               "WHERE decode(key) = 'build_id'", [str(name_month)]).fetchone()[0]
    con.execute(f"CREATE TEMP TABLE cohorts AS {COHORTS_SQL.read_text()}",
                {"name_month": str(name_month), "first_start": COHORT_START,
                 "last_month": LAST_MONTH})
    # The build ID comes from our own files (a hex ID), never from users.
    con.execute(f"COPY cohorts TO {sql_path(cohorts)} "
                f"(FORMAT parquet, COMPRESSION zstd, KV_METADATA {{build_id: '{build_id}'}})")
    return con.execute("SELECT count(*) FROM cohorts").fetchone()[0]


def main(argv: list[str] | None = None) -> None:
    """Build the search files from the local GitHub index and report their sizes.

    With --cohorts, build only gh_repo_cohorts.parquet from the current name-month file.
    """
    argv = sys.argv[1:] if argv is None else argv
    if "--cohorts" in argv:
        rows = build_cohorts(NAME_MONTH_PATH, COHORTS_PATH)
        print(f"{COHORTS_PATH}: {rows:,} repos, {COHORTS_PATH.stat().st_size / 2**20:,.0f} MiB")
        return
    build_id = build_names(REPO_MONTH_PATH, NAMES_PATH, NAME_MONTH_PATH)
    for path in (NAMES_PATH, NAME_MONTH_PATH, AUTOMATED_MONTH_PATH, COHORTS_PATH):
        rows = duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone()[0]
        print(f"{path}: {rows:,} rows, {path.stat().st_size / 2**20:,.0f} MiB")
    print(f"build_id {build_id}")


if __name__ == "__main__":
    main()
