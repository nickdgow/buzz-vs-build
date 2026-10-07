"""Build data/gh_repo_names.parquet: one row per distinct GitHub repo ID and name.

search() matches a topic against these ~22M names instead of all ~90M
repo-month rows, then sums pushes for the months each name was in use. Rebuild
whenever gh_repo_month.parquet changes (export_gh_index's merge step does this),
or search() refuses to start.

Usage:
    python -m pipeline.build_gh_names
"""

from __future__ import annotations

from pathlib import Path

import duckdb

DATA_DIR = Path("data")
REPO_MONTH_PATH = DATA_DIR / "gh_repo_month.parquet"
NAMES_PATH = DATA_DIR / "gh_repo_names.parquet"


def build_names(repo_month: Path, names: Path) -> None:
    """Write the distinct (repo_id, repo_name) pairs in repo_month to names."""
    con = duckdb.connect()
    con.sql("SELECT DISTINCT repo_id, repo_name FROM read_parquet($path)",
            params={"path": str(repo_month)}).write_parquet(str(names), compression="zstd")


def main() -> None:
    """Build the name file from the local GitHub index and report its size."""
    build_names(REPO_MONTH_PATH, NAMES_PATH)
    rows = duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(NAMES_PATH)]).fetchone()[0]
    print(f"{NAMES_PATH}: {rows:,} names, {NAMES_PATH.stat().st_size / 2**20:,.0f} MiB")


if __name__ == "__main__":
    main()
