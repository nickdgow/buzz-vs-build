# Buzz vs. Build

**Is anyone building it?** Buzz vs. Build compares how much Hacker News talks about a
technology with how much GitHub is building it, month by month since 2015. Type any
technology and see whether developer activity backs up the talk.

**Live site:** [buzzvsbuild.com](https://buzzvsbuild.com)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/topic-rust-dark.png">
  <img alt="The Rust topic page: four headline tiles, the talk-vs-building chart, an overview and the most-discussed stories" src="docs/images/topic-rust-light.png">
</picture>

## What it does

- **Search any technology.** Type a term, or several (commas mean OR, a minus leaves a
  word out), and get two lines: Hacker News stories and GitHub pushes, each as a share
  of all activity that month.
- **Compare against a baseline.** Every result sits beside 87 everyday tech topics
  over the same dates, so "talk grew 45%" comes with context.
- **Browse 168 topics in 13 categories,** ranked by 12-month change. The home page
  shows the topics where talk and building pull apart the most.
- **Look under the numbers:** whether new projects stick around a year later, which
  projects do the building, and which stories drove the talk.
- **Get help with search terms.** Suggest terms asks Claude for terms that fit a
  topic and counts each one in the data before you choose.

## How it works

```mermaid
flowchart LR
  HN["Hacker News<br/>Algolia API"] -->|monthly backfill| P[("Parquet files<br/>stories and a monthly<br/>GitHub index")]
  GH["GH Archive<br/>Google BigQuery"] -->|one capped export| P
  P --> S["Search engine<br/>DuckDB · core/"]
  S --> A["Web app<br/>Streamlit and Plotly · app/"]
  C["Claude API"] -->|term suggestions, overviews| A
  A --> U["buzzvsbuild.com<br/>Docker · Caddy · AWS Lightsail"]
```

1. **Pipeline (`pipeline/`).** Every Hacker News story since 2006 is loaded from the
   Algolia API, month by month, with retries that resume where a failed month stopped.
   GitHub activity comes from GH Archive in BigQuery through a single export that
   condenses billions of events into one row per repo per month.
2. **Search engine (`core/`).** One set of matching rules finds whole words in story
   titles and repo names, turns counts into monthly shares, and returns every chart's
   numbers. DuckDB reads the Parquet files straight from disk, so a search costs
   nothing to run.
3. **App (`app/`).** A Streamlit site with Plotly charts, a custom hover layer, and a
   light and dark design system.

## Design decisions

- **Build once, search for free.** The original analysis queried GH Archive for every
  question, at $50–165 each. Here one export (about $4.50) built a 1.8 GB index of 90
  million repo-months. Every BigQuery query is priced with a dry run first and has a
  hard spending cap.
- **Shares, not counts.** Hacker News and GitHub both grew for years, so raw counts
  mostly show that growth. Every line is the topic's share of all activity that month.
- **A baseline, not a verdict.** There's no "hype" or "real" label. Each number is
  shown beside the typical topic's, and a chart title names a pattern only when the
  data is solid and the pattern still holds if the range ends a month or two earlier.
- **Clean the data before counting.** Bot accounts, test systems and repo farms (about
  800,000 repos) are removed, solo projects don't count, and repos updated by scripts
  are left out by default.
- **AI assists, rules decide.** Claude suggests search terms and writes topic
  overviews, with caching and daily and per-visitor limits. The numbers, chart titles
  and findings come from fixed rules, never from AI.
- **Safe by default.** What a visitor types reaches the database only as a query
  parameter. Keys live in environment variables, and the search log keeps no personal
  data.

## Data

| | Talk | Building |
| --- | --- | --- |
| **Source** | Hacker News, via the Algolia HN Search API | GH Archive, via Google BigQuery |
| **What's counted** | Stories whose titles match | Pushes to repos whose names match |
| **Size** | About 4.8 million stories since 2006 | About 19 million repos with 2+ human contributors |
| **Months shown** | Jan 2015 – May 2026 | Jan 2015 – May 2026 |

GitHub data ends in May 2026 because GH Archive began missing most events after that;
the [Our data](https://buzzvsbuild.com/our-data) page explains why, and what the
numbers leave out. Data files aren't in this repo.

## Tech stack

Python · DuckDB · Parquet · pandas · Plotly · Streamlit · Google BigQuery ·
Claude API (Sonnet) · pytest (650+ tests) · Docker · Caddy · AWS Lightsail

## Repository map

| Folder | What's in it |
| --- | --- |
| `pipeline/` | Data builds: the Hacker News backfill, the GitHub export, the topic and category files |
| `core/` | The search engine: matching, metrics, the typical-topic baseline, AI helpers |
| `app/` | The Streamlit site: pages, charts, styles |
| `sql/` | A worked example of the repo-retention query |
| `tests/` | pytest tests for the engine, the pipeline and the pages |
| `docs/` | Build plan, data notes, deployment guide, and design specs |
| `archive/` | The original class notebook this project grew from (reference only) |

## Run it locally

    source .venv/bin/activate
    pip install -r requirements.txt
    set -a; source .env; set +a     # optional: loads ANTHROPIC_API_KEY for Suggest terms
    python -m streamlit run app/streamlit_app.py

The app needs the Parquet files in `data/`, built by the scripts in `pipeline/`
(rebuilding the GitHub side runs a paid BigQuery export). Without
`ANTHROPIC_API_KEY`, everything works except Suggest terms, which is hidden. Run the
tests with `pytest`.

## What's next

- A new GitHub data source, so the numbers can run past May 2026
- Faster first searches on the server
- Two topics side by side
- Whether talk leads building, or the other way around

## Background

Buzz vs. Build started as a class project at NYU Stern that asked BigQuery a new,
expensive question for every topic. [docs/STERN_VS_V2.md](docs/STERN_VS_V2.md)
explains how it was rebuilt as a product anyone can search for free.
