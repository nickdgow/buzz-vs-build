"""Build the raw GitHub repo-by-month index in BigQuery (one-time, Week 1).

Usage:
    python -m pipeline.build_gh_index            # dry run only (free)
    python -m pipeline.build_gh_index --approve  # run it (~$4.29 as of Oct 2026)
"""

from __future__ import annotations

import sys

from pipeline.bq_guard import GIB, PROJECT_ID, dry_run, run_query

DESTINATION = f"{PROJECT_ID}.gh_index.repo_month_raw"
# One-time cap, just above the 703 GiB dry-run estimate.
MAX_BYTES_BILLED = 750 * GIB

# Push and PR activity per repo per month, with bot accounts excluded.
INDEX_SQL = """
SELECT
  repo.id                               AS repo_id,
  ANY_VALUE(repo.name)                  AS repo_name,
  DATE_TRUNC(DATE(created_at), MONTH)   AS month,
  COUNTIF(type = 'PushEvent')           AS pushes,
  COUNTIF(type = 'PullRequestEvent')    AS prs,
  COUNT(DISTINCT actor.login)           AS contributors
FROM `githubarchive.month.*`
WHERE _TABLE_SUFFIX BETWEEN '201301' AND '202608'
  AND type IN ('PushEvent', 'PullRequestEvent')
  AND NOT ENDS_WITH(actor.login, '[bot]')
GROUP BY repo_id, month
"""


def main(approve: bool) -> None:
    """Dry-run the index query, and run it into DESTINATION if approved."""
    print(f"Estimate: {dry_run(INDEX_SQL)}")
    if not approve:
        print("Dry run only. Re-run with --approve to build the table.")
        return
    run_query(
        INDEX_SQL,
        approved=True,
        max_bytes_billed=MAX_BYTES_BILLED,
        destination=DESTINATION,
    )
    print(f"Built {DESTINATION}")


if __name__ == "__main__":
    main(approve="--approve" in sys.argv)
