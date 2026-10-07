"""Combine the monthly HN CSVs into Parquet, then flag months that look incomplete.

Reads data/hn_months/hn_YYYY-MM.csv (written by pipeline.hn_backfill) and writes:
    data/hn_stories.parquet  one row per story, sorted by time, with title_lc for matching
    data/hn_totals.parquet   stories per month (the denominator for share)
Both files carry one build_id in their Parquet metadata; search refuses a mismatched pair.

DuckDB streams from disk to disk, so the 4.8M stories never sit in memory.

Usage:
    python -m pipeline.hn_combine
"""

from __future__ import annotations

import html
import re
import uuid
from datetime import date
from pathlib import Path

import duckdb

MONTHS_DIR = Path("data/hn_months")
STORIES_PATH = Path("data/hn_stories.parquet")
TOTALS_PATH = Path("data/hn_totals.parquet")

# Titles for matching: lowercase, with whitespace runs (including non-breaking
# spaces, which RE2's \s misses) collapsed, so multi-word terms match. Built
# once here so search() doesn't redo it for 4.8M titles on every query.
CLEAN_TITLE = r"lower(regexp_replace(title, '[\s\p{Z}]+', ' ', 'g'))"

# Quote and escape are stated, not auto-detected: Python's csv module escapes
# a quote inside a title by doubling it, and DuckDB's guess missed that.
CSV_SOURCE = """read_csv($glob, header = true, all_varchar = true,
                         quote = '"', escape = '"', strict_mode = true)"""

# Titles that may hold HTML entities (&#8217;) or soft hyphens (U+00AD):
# about 650 of 4.8M. They're fixed in Python (display_title) and joined back.
NEEDS_CLEANUP_SQL = f"""
SELECT CAST("Object ID" AS BIGINT) AS id, Title AS title
FROM {CSV_SOURCE}
WHERE contains(Title, '&') OR contains(Title, chr(173))
"""

STORIES_SQL = f"""
SELECT *, {CLEAN_TITLE} AS title_lc FROM (
  SELECT
    CAST(r."Object ID" AS BIGINT)                       AS id,
    coalesce(f.title, r.Title)                          AS title,
    r.Author                                            AS author,
    CAST(r."Created At" AS TIMESTAMP)                   AS created_at,
    r.URL                                               AS url,
    CAST(r.Points AS INTEGER)                           AS points,
    CAST(r."Number of Comments" AS INTEGER)             AS num_comments,
    CAST(date_trunc('month', CAST(r."Created At" AS TIMESTAMP)) AS DATE) AS month
  FROM {CSV_SOURCE} r
  LEFT JOIN title_fixes f ON f.id = CAST(r."Object ID" AS BIGINT)
)
ORDER BY created_at
"""

TOTALS_SQL = """
SELECT month, count(*) AS stories
FROM read_parquet($stories)
GROUP BY month
ORDER BY month
"""


# Entities to decode: complete ones ending in ";" (&#8217; &rsquo; &lt;), plus
# the common bare ones (&amp &lt &gt &quot) when no letter or digit follows.
# html.unescape alone also decodes bare legacy names inside ordinary words
# ("Generics&macros" became "Generics¯os"), so it's applied to these only.
_ENTITY = re.compile(r"&(?:#\d+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);"
                     r"|&(?:lt|gt|amp|quot)(?![A-Za-z0-9])")


def display_title(raw: str) -> str:
    """A title as readers should see it: HTML entities decoded (&#8217; becomes ’)
    and invisible soft hyphens (U+00AD) removed, so words also match search."""
    return _ENTITY.sub(lambda m: html.unescape(m.group()), raw).replace("\u00ad", "")


def sql_path(path: Path) -> str:
    """A file path as a SQL string literal. Paths come from our code, never from users."""
    return "'" + str(path).replace("'", "''") + "'"


def combine(months_dir: Path, stories_path: Path, totals_path: Path) -> str:
    """Write the stories and monthly-totals Parquet files, stamped with one build ID; return it."""
    build_id = uuid.uuid4().hex
    options = f"FORMAT parquet, KV_METADATA {{build_id: '{build_id}'}}"
    con = duckdb.connect()
    glob = str(Path(months_dir) / "hn_*.csv")
    fixes = [(story_id, display_title(title)) for story_id, title
             in con.execute(NEEDS_CLEANUP_SQL, {"glob": glob}).fetchall()]
    con.execute("CREATE TEMP TABLE title_fixes (id BIGINT, title VARCHAR)")
    if fixes:
        con.executemany("INSERT INTO title_fixes VALUES (?, ?)", fixes)
    con.execute(f"COPY ({STORIES_SQL}) TO {sql_path(stories_path)} ({options})", {"glob": glob})
    con.execute(f"COPY ({TOTALS_SQL}) TO {sql_path(totals_path)} ({options})",
                {"stories": str(stories_path)})
    return build_id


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
