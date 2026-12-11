-- Repos that stuck, step 1: when did each GitHub repo start, and was it still
-- being worked on a year later?
-- Design: docs/specs/2026-12-11-repos-that-stuck-design.md
--
-- Input:  gh_name_month.parquet, one row per repo name per month, with its pushes
--         (about 89 million rows). A renamed repo has one row per name.
-- Output: one row per repo that started in 2016 or later (about 17 million):
--         repo_id, first_month, kept
-- Parameters (DuckDB's $name style, filled in by pipeline/build_gh_names.py):
--         $name_month   the input file's path
--         $first_start  2016-01-01: the earliest start counted
--         $last_month   2026-05-01: the last month of reliable data
--
-- Search then answers "what share of this topic's 2023 repos stuck?" by joining
-- the matched repos to this table and averaging `kept` per start year
-- (the `cohorts` step in core/search.py, gh_matches).

WITH active_months AS (
    -- Step 1. One row per repo per month with at least one push.
    -- GROUP BY collapses a renamed repo's several names in a month into one row.
    SELECT repo_id, month
    FROM read_parquet($name_month)
    WHERE pushes > 0
      AND month <= $last_month       -- later months are missing most events
      AND repo_id IS NOT NULL
    GROUP BY repo_id, month
),

starts AS (
    -- Step 2. Each repo's first active month: its start.
    SELECT repo_id, min(month) AS first_month
    FROM active_months
    GROUP BY repo_id
)

-- Step 3. Join each start back to all of that repo's active months and ask:
-- was any of them 12 to 23 months after the start (the repo's second year)?
-- bool_or is true when any row in the group is true, like OR() over a column.
SELECT
    s.repo_id,
    s.first_month,
    bool_or(a.month BETWEEN s.first_month + INTERVAL 12 MONTH
                        AND s.first_month + INTERVAL 23 MONTH) AS kept
FROM starts AS s
JOIN active_months AS a USING (repo_id)
-- The index begins in 2013, so a repo first seen in 2016 or later had at least
-- three quiet years before: it's new, not an old project we joined late.
WHERE s.first_month >= $first_start
GROUP BY s.repo_id, s.first_month
ORDER BY s.first_month, s.repo_id
