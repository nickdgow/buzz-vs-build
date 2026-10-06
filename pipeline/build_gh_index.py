"""Build the GitHub repo-by-month index in BigQuery (one-time, Week 1).

Three steps, run in order. Each one dry-runs by default (free):
    python -m pipeline.build_gh_index index  [--approve]  # ~$4.29 as of Oct 2026
    python -m pipeline.build_gh_index trim   [--approve]  # ~$0.22 as of Oct 2026
    python -m pipeline.build_gh_index totals [--approve]  # ~$0.01 as of Oct 2026
"""

from __future__ import annotations

import sys

from pipeline.bq_guard import GIB, PROJECT_ID, dry_run, run_query

DATASET = f"{PROJECT_ID}.gh_index"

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

# Keep only repos with 2+ human contributors in at least one month.
TRIM_SQL = f"""
SELECT *
FROM `{DATASET}.repo_month_raw`
WHERE TRUE
QUALIFY MAX(contributors) OVER (PARTITION BY repo_id) >= 2
"""

# Monthly totals over the same trimmed repos, so shares use one filter.
# No contributor total: summing per-repo distinct counts would double-count.
TOTALS_SQL = f"""
SELECT
  month,
  SUM(pushes) AS pushes,
  SUM(prs)    AS prs,
  COUNT(*)    AS active_repos
FROM `{DATASET}.repo_month`
GROUP BY month
"""

# step name -> (sql, destination table, one-time cap just above the estimate)
STEPS = {
    "index": (INDEX_SQL, f"{DATASET}.repo_month_raw", 750 * GIB),
    "trim": (TRIM_SQL, f"{DATASET}.repo_month", 40 * GIB),
    "totals": (TOTALS_SQL, f"{DATASET}.totals", 3 * GIB),
}


def main(step: str, approve: bool) -> None:
    """Dry-run one step, and run it into its destination table if approved."""
    sql, destination, cap = STEPS[step]
    print(f"{step} estimate: {dry_run(sql)}")
    if not approve:
        print("Dry run only. Re-run with --approve to build the table.")
        return
    run_query(sql, approved=True, max_bytes_billed=cap, destination=destination)
    print(f"Built {destination}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in STEPS:
        sys.exit(f"Usage: python -m pipeline.build_gh_index {{{'|'.join(STEPS)}}} [--approve]")
    main(sys.argv[1], approve="--approve" in sys.argv)
