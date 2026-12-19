# Buzz vs. Build

Formerly "HN × GitHub Chatter Tracker" (renamed Oct 12, 2026). The GitHub
repo is now `nickdgow/buzz-vs-build` (old links redirect). The local folder and
the Google Cloud project ID keep the old name, `hn-github-chatter-tracker`.
Never change `PROJECT_ID` in `pipeline/bq_guard.py`: Google Cloud project IDs
can't be renamed.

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
  Source for the four search files below; search doesn't read it.
- `gh_repo_names.parquet`, `gh_name_month.parquet`, `gh_automated_month.parquet`,
  and `gh_repo_cohorts.parquet`: search-ready GitHub files (integer name IDs,
  lowercase names, an `automated` flag per repo, pushes by name and repo per
  month, and per month the automated pushes plus an `excluded` column of junk
  repos' pushes; and each repo first active from 2016 with whether it pushed again
  12–23 months later, for the Repos that stuck tile, from `sql/repo_cohorts.sql`),
  built by `python -m pipeline.build_gh_names` (`--cohorts` builds the cohort file
  alone). They share a build ID. Junk owners (test systems, bots, repo farms;
  `pipeline/excluded_owners.py`) are dropped from the search files, and their
  pushes are always subtracted from the totals.
- `gh_totals.parquet`: monthly totals across all repos.
- `reference_month.parquet`: the typical topic, monthly averages for 87
  everyday tech terms (the talk-vs-building tile and the talk-vs-typical chart),
  built by `python -m pipeline.build_reference` after any data rebuild (it
  records the HN and GitHub build IDs; stale hides the talk-vs-typical chart).
  It also writes `reference_cohort.parquet`: each reference term's new and kept
  repos per start year (the typical topic on the Repos that stuck tile).
- `category_topics.parquet`: the Categories tab's tiles and tables: 168 topics in 13 domains (`pipeline/categories.py`),
  each with its 12-month change, label, `quiet` flag (building only), best
  time range, and Past-year pattern flags for Home's findings (`year_thin`, and
  `talk_pattern` / `build_pattern`: high, low, or empty), built by
  `python -m pipeline.build_categories` after any data rebuild (records the HN
  and GitHub build IDs; stale empties the Categories tab).
  Rebuild order: build_gh_names → build_reference → build_categories.
- `search_log.jsonl`: one line per new search (UTC minute, search text, source,
  dates, automated toggle, view shown: normal, building_only, or invalid; before
  Nov 6 that field was `verdict`; from Nov 11, `who`: owner or visitor, set by the
  owner link in `app/owner.py`); no IP addresses or personal data
  (`app/searchlog.py`). On the server it must live on a persistent disk.
- `app/topic_overviews.json` (committed, not in `data/`): the reviewed topic
  overview for each category topic, drafted once by `python -m
  pipeline.build_overviews` (paid, about $1.35; needs `ANTHROPIC_API_KEY`).
- `hn_stories.parquet` (with a cleaned `title_lc`) and `hn_totals.parquet`:
  Hacker News stories and monthly totals, built by
  `python -m pipeline.hn_combine`. They share a build ID.

**Stack:** Python 3 (in `.venv`), DuckDB, pandas, Plotly, Streamlit, pytest.
Data sources: Google BigQuery (GH Archive) and the Hacker News Algolia API.
Claude Sonnet 5.5 (`claude-sonnet-5-5`) for the ✦ Suggest terms
assist (`core/assist.py`; chosen over Haiku on quality, Oct 14) and for typed
searches' topic overviews (`core/overview.py`; 20 calls a day, 10 an hour per
visitor, cached 7 days); AWS Lightsail with Docker and Caddy for hosting.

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
  search engine build steps 1–4 (`core/query.py`, `core/metrics.py`,
  `core/search.py`): matching, metrics and tiles, rough and concentration
  notes, what-matched lists, build-ID checks; about 0.7 s per search on the
  laptop (2.5–2.75 s at 2 threads; server size decided in Week 4). The
  comparison window is Jan 2015 – May 2026 (pre-2015 repo names lack owners).
  Done Oct 8: bare-bones Streamlit prototype (`app/streamlit_app.py`; tiles,
  buzz-vs-code chart, notes, what matched), Week 3 work pulled forward; first
  searches 0.5–0.8 s through the page, repeats about 0.02 s (cached). Oct 8:
  automated repos (median month > 300 pushes per contributor, 16% of pushes)
  are left out by default, with a toggle. Oct 12: verdict done (ranked against
  87 typical topics; shown only beyond 9 in 10), tiles explain their numbers,
  and a How this works panel; renamed to Buzz vs. Build. Next: the rest of the
  Week 3 app (Try chips, talk-vs-building chart, volume bars), then the
  3-person test.
- **Week 4–5 (Oct 26 – Nov 8).** Launched Nov 3 at https://buzzvsbuild.com (AWS
  Lightsail, Docker, Caddy; `docs/DEPLOY.md`). Nov 4: charts locked, time
  presets, CSV download, Our data tab. Nov 5: Browse by category (9 categories,
  12-month change vs the typical topic) and the editorial redesign. Next: the
  launch kit (README, demo video, case study), the 3-person user test, and
  speeding up new searches (about 14 s on the server).
- **Nov 6: taxonomy v2 built locally** (`docs/specs/2026-11-06-taxonomy-v2-design.md`,
  `docs/plans/2026-11-06-taxonomy-v2.md`): junk-repo cleansing (795k repos), 13
  domains and 168 topics (48 rated on building only, "Quiet"), and a
  building-only result view. Re-measure approved and deployed Nov 6
  (`dependabot` kept in; farm rule kept). Next: the launch kit, the 3-person
  user test, and speeding up new searches. The `deploy` branch is not pushed to
  GitHub yet; `data/pre-cleansing/` holds the old files until the live site
  checks out.
- **Nov 6: result page redesign built locally**
  (`docs/specs/2026-11-06-result-page-redesign-design.md`,
  `docs/plans/2026-11-06-result-page-redesign.md`): three new secondary charts
  (talk vs. typical, projects building it, who's building it), no verdict (tiles
  carry counts and Thin data flags), a topic overview card beside the chart, and
  the tagline "Hype is noise. Code is signal." Topics open on Past 5 years unless
  their data starts later. Deployed Nov 6. Next: the launch kit, the 3-person user
  test, and speeding up new searches.
- **Nov 10: Home, Categories, and topic page split**
  (`docs/specs/2026-11-10-home-categories-topic-design.md`,
  `docs/plans/2026-11-10-home-categories-topic.md`): tabs Home (tagline and one
  search bar, no charts), Categories (a tile per category, sortable tables, all
  topics), and Our data; results open on a hidden topic page (`/topic?q=...&range=5y`)
  with a compact header (back line, topic name, terms chip, range). The story and
  gap cards are retired. Next: the launch kit, the 3-person user test, and
  speeding up new searches.
- **Dec 3: colors follow Streamlit's Light/Dark menu** (CSS `light-dark()`, plus a
  small script in `app/style.py` so pop-ups match), the light page is #FFFFF9, and
  the chart legend reads "Hacker News stories" / "GitHub pushes". Line colors are now
  amber (talk) and indigo (building), set once in `app/style.py`; Our data has thin
  lines between sections.
- **Dec 11: Repos that stuck** (`docs/specs/2026-12-11-repos-that-stuck-design.md`,
  `docs/plans/2026-12-11-repos-that-stuck.md`): a tile beside the growth tiles with
  the share of each start year's new repos still active a year later, against the
  typical topic. Talk vs. building moved under the overview, the automated-repos
  switch moved inside the chart card, and the CSV download was pulled for now. The
  retention SQL is the worked example in `sql/`; the owner's SQL practice (trend
  runs, the label backtest) goes there next.
- **Dec 11: noise and signal backdrop** (`docs/specs/2026-12-11-noise-signal-backdrop-design.md`):
  an animated canvas behind the page (`app/backdrop.js`, inlined by `app/style.py`): a dotted
  amber sound wave left, an indigo sine wave right; full on Home, faded elsewhere, hidden on phones.
- **Dec 17: the instrument look** (`docs/specs/2026-12-17-instrument-look-design.md`,
  `docs/plans/2026-12-17-instrument-look.md`), so the site stops reading as AI-made: Archivo
  and IBM Plex Mono, a graph-paper page, square ruled panels, the tagline "Is anyone actually
  building it?", and the main chart shaded in the color of whichever side is ahead; light and
  dark. Deployed Dec 17. Next: redesign step 2 (report structure).
- **Dec 17: report structure (redesign step 2)** (`docs/specs/2026-12-17-report-structure-design.md`,
  `docs/plans/2026-12-17-report-structure.md`): the topic page reads as an analyst report. A
  contents rail on the left holds the topic overview; a Key takeaways box is written by fixed
  rules from the numbers (`core/takeaways.py`, no AI), naming a pattern ("9 in 10 everyday tech
  topics") only on solid data that holds for three end months; numbered exhibits have titles
  that state the finding and callouts on the main chart. Home shows up to three findings.
  Presets are now year over year (Past year is May 2025 – May 2026). `python -m
  pipeline.check_takeaways` checks every sentence on all 168 topics (0 problems). Built locally
  on branch report-structure; not deployed. Deploying needs the rebuilt category file on the
  server. Not chosen (Dec 18): branch report-structure is kept, unmerged.
- **Dec 18: direction-A alternative** (`docs/specs/2026-12-18-prototype-a-design.md`): branch
  `prototype-a` is plain direction A, deployable instead of the report: the same numbers and
  chart titles, but no rail, takeaways, exhibits or callouts; the chart sits beside the Overview
  and Most-discussed stories, and Home shows four findings with their Talk and Build changes.
  **Chosen Dec 18** over the report version and merged into `deploy`. Owner tweaks: four tiles
  in one row with one-line notes (full text on hover), quiet gray Thin data tags, even
  secondary cards, How this works only behind the "?", Home strip "Widest divergence · Last
  12 months", tagline "Is anyone building it?", square legend keys. Next: deploy (needs the
  rebuilt `data/category_topics.parquet` on the server; `docs/DEPLOY.md`).
- Update this section at the end of each week.
