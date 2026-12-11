# Repos that stuck: plan (Dec 11, 2026)

Spec: `docs/specs/2026-12-11-repos-that-stuck-design.md`. Tests first for each task;
one commit per task; `pytest` before every commit.

1. **Cohort file.** `sql/repo_cohorts.sql` (commented worked example) and
   `build_cohorts(name_month, out, build_id)` in `pipeline/build_gh_names.py`;
   `build_names` calls it; `--cohorts` builds it alone, reusing the current build ID.
   `core/search.py` adds `gh_repo_cohorts` to the views and the GitHub build group.
   Tests: first month, the 12–23 month window, months after LAST_MONTH ignored, repos
   first seen before 2016 left out, shared build ID.
2. **Search carries cohorts.** `Cohort(year, new_repos, kept)`, `SearchResult.cohorts`,
   one CTE in `gh_matches` (automated repos left out, excluded terms respected),
   `last_judged_year(last_month)`. Tests in `tests/test_search.py`.
3. **Typical retention.** `build_reference` writes `reference_cohort.parquet`;
   `Reference.cohorts`; `typical_retention(result, reference) -> dict[int, float]`
   (median over other terms with 50+ new repos, 20+ terms); `reference_stamp` covers
   both files. Tests in `tests/test_build_reference.py` and `tests/test_verdict.py`.
4. **Tile content.** `view.stuck_years`, `view.stuck_tile` (value, caption, columns),
   `view.stuck_html` (legend, columns, hover text, "too early", "–"). Tests in
   `tests/test_view.py`.
5. **Page layout.** Switch and notes inside the chart card; Download button removed;
   Talk vs. building (or Hacker News stories) as its own card under the overview; tile
   row with Repos that stuck; CSS for the tile, the legend, the hover, and the side
   column. Tests in `tests/test_app.py` and `tests/test_style.py`.
6. **Words and docs.** Our data (the new tile, the switch's place, no CSV line),
   `sql/README.md`, `CLAUDE.md`, `docs/BUILD_PLAN.md`, `docs/DEPLOY.md` (new files in
   the rsync line).
7. **Data and deploy.** Build the cohort file and rebuild the reference locally; check
   the page in the browser (light, dark, phone); copy the three data files to the
   server, then deploy the code; check the live site; push to PR #18.
