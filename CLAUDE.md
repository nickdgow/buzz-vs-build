# HN × GitHub Chatter Tracker

A web app that answers one question for any tech topic: is it hype or real?
It compares how much Hacker News talks about a topic with how much GitHub is
building it, month by month.

This is a personal project. The first goal was a
public demo by Nov 1, 2026. **`docs/BUILD_PLAN.md` is the source of truth**
for scope, schedule, and what is deferred. Read it at the start of any task.

## How to work with me

- I'm a product manager, not a software engineer. I'm new to Git and GitHub
  (started Oct 2026) and have some Python from an MBA class.
- The first time a new concept comes up, explain it with one analogy. If it's
  likely to come up again in product work, add a one-line "PM takeaway."
  Skip details I don't need.
- Before running any command, tell me in one sentence what it does and why.
- When something fails, show me the exact error and explain the cause in plain
  language before fixing it.
- Keep changes small and reviewable: one task per session, one logical change
  per commit.

## Hard rules (never break these)

1. **Secrets.** Never read, print, log, or commit `.env`, anything in
   `secrets/`, or any `service-account*.json` file. Code loads keys from
   environment variables only. If a secret ever appears in output or a diff,
   stop and tell me immediately.
2. **BigQuery cost.** Every query sets `maximum_bytes_billed`. Dry-run every
   query first and report the estimated bytes and cost (at $6.25 per TiB).
   Never run a BigQuery query without my explicit approval.
3. **SQL safety.** User input reaches DuckDB only as query parameters. Never
   build SQL by pasting user text into a string.
4. **Data stays out of Git.** Never commit `*.parquet`, `*.csv`, or anything in
   `data/`. These files are too large and are already in `.gitignore`.
5. **Ask first** before installing packages, deleting files, pushing to GitHub,
   or calling any paid API.
6. **Stay in scope.** If a task isn't in the current week of
   `docs/BUILD_PLAN.md`, flag it and ask before doing it.
7. **Separate project.** Never reference, copy, or import anything from other
   projects on this machine.

## Project map

```
pipeline/   One-time and monthly data builds (BigQuery export, HN backfill)
core/       Search engine: search(terms, start, end)
app/        Streamlit user interface
tests/      pytest tests
archive/    Original NYU Stern notebook (reference only; don't edit)
data/       Local Parquet files (gitignored)
docs/       BUILD_PLAN.md
```

**Data files (in `data/`):**

- `gh_repo_month.parquet`: repo_id, repo_name, month, pushes, prs,
  contributors. Bots excluded; repos with 2+ human contributors in any month.
  Source for the two search files below; search doesn't read it.
- `gh_repo_names.parquet` and `gh_name_month.parquet`: search-ready GitHub
  files (integer name IDs, lowercase names, pushes by name per month), built
  by `python -m pipeline.build_gh_names`. They share a build ID.
- `gh_totals.parquet`: monthly totals across all repos.
- `hn_stories.parquet` (with a cleaned `title_lc`) and `hn_totals.parquet`:
  Hacker News stories and monthly totals, built by
  `python -m pipeline.hn_combine`. They share a build ID.

**Stack:** Python 3 (in `.venv`), DuckDB, pandas, Plotly, Streamlit, pytest.
Data sources: Google BigQuery (GH Archive) and the Hacker News Algolia API.
Later: Claude Haiku API for the search assist (week 4); a small VPS with
Docker and Caddy for hosting.

## Conventions

- Activate the environment with `source .venv/bin/activate`.
- Python: small functions with docstrings and type hints; snake_case names.
- Query Parquet through DuckDB from disk; don't load full files into memory.
- Run `pytest` before any commit that touches `core/`.
- Commit messages: short and imperative, one change each
  (e.g., "Add bot filter to index query").

## Current status

- **Week 1 (Oct 5–11). Done Oct 7.** Guardrails, GitHub index (pushes only,
  through May 2026), HN backfill (240 monthly CSVs in `data/hn_months/`),
  taxonomy check. Open: BigQuery daily quota, blocked on the free tier.
- **Week 2 (started early, Oct 7).** Done: HN data; search design spec;
  build steps 1–3 and 4a: parser, matching, `search()` with metrics and
  tiles, and speed (about 0.5 s on the laptop, about 2 s at 2 threads) with
  build-ID checks on every search. Next: step 4b, the what-matched lists,
  concentration, GitHub thin-window rule, and title cleanup (soft hyphens,
  HTML entities). Then the bare-bones Streamlit prototype (user's choice,
  Oct 7).
- Update this section at the end of each week.
