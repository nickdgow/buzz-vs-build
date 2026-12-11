# SQL

The queries behind Buzz vs. Build's analysis, one file per question. They run in
DuckDB, straight against Parquet files on disk.

| File | Question | Runs where |
| --- | --- | --- |
| [repo_cohorts.sql](repo_cohorts.sql) | When did each GitHub repo start, and was it still being worked on a year later? (17 million repos from 89 million repo-months) | `pipeline/build_gh_names.py`, after each data rebuild |

The per-topic step (what share of a topic's 2023 repos stuck) is the `cohorts` step
of `gh_matches` in `core/search.py`, which reuses the search's own name match.

## Coming next

Practice queries for the case study, written from scratch:

- **Trend runs:** how long has a topic's year-over-year trend run in one direction,
  and how often did runs that long continue? ("Gaps and islands.")
- **Label backtest:** rebuild the label the Categories tab would have shown each
  month since 2016, then check what happened over the next 12 months.

## Running one

```bash
source .venv/bin/activate
python -c "
import duckdb
sql = open('sql/repo_cohorts.sql').read()
print(duckdb.execute(sql + ' LIMIT 5', {
    'name_month': 'data/gh_name_month.parquet',
    'first_start': '2016-01-01', 'last_month': '2026-05-01'}).fetchall())"
```
