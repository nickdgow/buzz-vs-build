"""Combine the monthly HN CSVs into Parquet, then flag months that look incomplete.

Reads data/hn_months/hn_YYYY-MM.csv (written by pipeline.hn_backfill) and writes:
    data/hn_stories.parquet  one row per story, sorted by time
    data/hn_totals.parquet   stories per month (the denominator for share)

DuckDB streams from disk to disk, so the 4.8M stories never sit in memory.

Usage:
    python -m pipeline.hn_combine
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb

MONTHS_DIR = Path("data/hn_months")
STORIES_PATH = Path("data/hn_stories.parquet")
TOTALS_PATH = Path("data/hn_totals.parquet")

# Quote and escape are stated, not auto-detected: Python's csv module escapes
# a quote inside a title by doubling it, and DuckDB's guess missed that.
STORIES_SQL = """
SELECT
  CAST("Object ID" AS BIGINT)                         AS id,
  Title                                               AS title,
  Author                                              AS author,
  CAST("Created At" AS TIMESTAMP)                     AS created_at,
  URL                                                 AS url,
  CAST(Points AS INTEGER)                             AS points,
  CAST("Number of Comments" AS INTEGER)               AS num_comments,
  CAST(date_trunc('month', CAST("Created At" AS TIMESTAMP)) AS DATE) AS month
FROM read_csv($glob, header = true, all_varchar = true,
              quote = '"', escape = '"', strict_mode = true)
ORDER BY created_at
"""

TOTALS_SQL = """
SELECT month, count(*) AS stories
FROM read_parquet($stories)
GROUP BY month
ORDER BY month
"""


def combine(months_dir: Path, stories_path: Path, totals_path: Path) -> None:
    """Write the stories and monthly-totals Parquet files from the monthly CSVs."""
    con = duckdb.connect()
    glob = str(Path(months_dir) / "hn_*.csv")
    con.sql(STORIES_SQL, params={"glob": glob}).write_parquet(str(stories_path))
    con.sql(TOTALS_SQL, params={"stories": str(stories_path)}).write_parquet(str(totals_path))


def flag_gaps(counts: list[tuple[date, int]], drop: float = 0.4) -> list[date]:
    """Months whose count is more than `drop` below the average of their neighbors.

    `counts` is (month, stories) in month order. The first and last months
    have one neighbor, so they are compared with that one alone.
    """
    flagged = []
    for i, (month, n) in enumerate(counts):
        neighbors = [c for _, c in counts[max(i - 1, 0):i] + counts[i + 1:i + 2]]
        if neighbors and n < (1 - drop) * sum(neighbors) / len(neighbors):
            flagged.append(month)
    return flagged


def main() -> None:
    """Combine all months, then print totals and any months to re-fetch."""
    combine(MONTHS_DIR, STORIES_PATH, TOTALS_PATH)
    counts = duckdb.execute(
        "SELECT month, stories FROM read_parquet(?) ORDER BY month",
        [str(TOTALS_PATH)]).fetchall()
    print(f"{sum(n for _, n in counts):,} stories across {len(counts)} months")
    flagged = flag_gaps(counts)
    print("Months down >40% from neighbors:",
          ", ".join(f"{m:%Y-%m}" for m in flagged) or "none")


if __name__ == "__main__":
    main()
