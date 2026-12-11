# Repos that stuck: design (Dec 11, 2026)

Approved through four rounds of HTML mockups on Dec 11
(`page.html`, real numbers for Kubernetes, Rust, Ethereum, and LangChain).

## Why

Buzz vs. Build compares how much Hacker News talks about a topic with how much
GitHub builds it. Volume can't say whether builders *stay*. Retention can: of the
repos that started building on a topic in a given year, how many were still being
worked on a year later? Hype waves leave a lot of abandoned repos behind.

Evidence from the Dec 11 spike (all 168 category topics and 87 typical topics,
start years 2016–2023):

- Retention is a stable trait of a topic: a topic's gap from typical this year
  correlates 0.87 with next year's.
- It separates hype from lasting work. Kubernetes 2021 starts: 42% still active a year
  later (typical topic 29%). LangChain 2023: 12% (typical 23%). Ethereum's boom
  cohorts: 21% in 2018, against 41% for 2016.
- It doesn't forecast next year's building (r = 0.10), so the site presents it as a
  description of the topic, never as a prediction.
- Unlike the share lines, it can't be pushed down by another category booming: it
  compares a topic's repos with its own repos.

Second goal: SQL practice for the owner. The retention SQL ships as a
commented worked example in `sql/`. The owner's own practice queries (trend runs,
the label backtest) come after, in the same folder.

## Rejected in the same review

- **Building trend runs** ("building share has fallen 25 straight months"): share
  falls for most topics at once when one area (AI) grows. In May 2026, 80% of typical
  topics had falling building share. Raw counts are worse (the GH Archive gap). Not
  publishable.
- **Label track record** ("after Talk outpacing, building beat typical 6 in 10"):
  confusing on a topic page. It's case-study material.

## What a visitor sees

The topic page, top to bottom:

1. **Top row.** The main chart card (2/3 width) holds the "Include automated repos"
   switch in its bottom-left corner (moved from under the card), and the plain
   "No … matches" notes and the AI terms note above the switch. The right column
   holds two cards with the page's usual gap between them: the topic overview, which
   stretches, and below it the **Talk vs. building** tile (moved from the tile row).
   The tile's bottom lines up with the chart card's bottom.
2. **Tile row.** Hacker News growth, GitHub growth, and **Repos that stuck**.
3. The three secondary charts and What matched, unchanged.

The **Download data (CSV)** button is removed for now. Its code (`view.csv_data`)
stays, so it can come back.

Building-only (quiet) topics: the right column's tile is **Hacker News stories**
(the talk-side tile), and the tile row is GitHub growth, Active repos, and Repos that
stuck.

### The Repos that stuck tile

- Label "Repos that stuck". Legend in the top-right corner: a square in the building
  color with the topic's name, and a short line labeled "Typical topic".
- Big number: the newest judged start year's share, e.g. **36%**.
- Caption: "of new repos started in 2023 were still active a year later. Typical
  topic: 23%." Without a typical value, the second sentence is left out.
- A small column chart, one column per start year in the range. The year is the
  x-axis label under each column ('16 style when more than 7 years). No y-axis: only
  a baseline. A short line across each column marks the typical topic that year.
- Hovering (or tapping) a column shows only "36% still active a year later" and
  "Typical topic: 23%".
- Start years too recent to judge show no column; one "too early" label sits over
  them, and their hover says "Too early to judge". A year with fewer than 50 new
  repos shows "—" and "Too few new repos to judge".
- No judged year in the range (Past year, Past 2 years): the big number reads
  "Too early", the caption says a repo can only be judged a full year after it
  starts, and the chart and legend are hidden. Judged years that all have too few
  repos: the number reads "—" and the caption says so.
- One fixed scale (0 to 60%, higher only if a value needs it) for every topic, so
  column heights compare across searches.

## Definitions

- **Repo**: a repo in our GitHub index (2+ human contributors in some month; junk
  owners excluded), matched by name the same way as the search, automated repos
  always left out (the typical topic is measured the same way).
- **Start**: the repo's first month with pushes, from 2016 on. The index starts in
  2013, so a repo first seen in 2016 or later had no pushes for at least three years
  before: it's new.
- **Still active a year later**: any push in months 12 to 23 after the start, counting
  only months through May 2026.
- **Judged start years**: a year is judged when its December start has a full second
  year of data: Dec Y + 23 months ≤ May 2026, so 2016–2023 today. Later years are
  "too early".
- **Start years in a range**: each calendar year from the range's start year
  (2016 at the earliest) through the end year, leaving out a final year the data
  only partly covers (2026). Past 5 years (Jun 2021 – May 2026) shows 2021–2025.
- **Typical topic**: for each start year, the median share over the 87 reference
  terms (the topic's own term left out) with at least 50 new repos that year, given at
  least 20 such terms.
- The tile ignores the "Include automated repos" switch.

## How it's built

- **`data/gh_repo_cohorts.parquet`**: one row per repo first active from 2016 on:
  `repo_id`, `first_month`, `kept`. Built from `gh_name_month.parquet` by the SQL in
  `sql/repo_cohorts.sql`, stamped with the GitHub files' build ID and checked with them
  on every search. `build_names` writes it with the other three files;
  `python -m pipeline.build_gh_names --cohorts` builds it alone from the current files
  (about 10 s, 17 million repos).
- **Search**: `gh_matches` adds one CTE that joins the matched repos to the cohort
  file and counts new and kept repos per start year. That reuses the search's own name
  match, so it adds almost no time (a separate query would have doubled the first-search
  time: 2.1 s more at 2 threads on the laptop). `SearchResult.cohorts` carries them.
- **Typical topic**: `build_reference` also writes `data/reference_cohort.parquet`
  (term, cohort, new_repos, kept), stamped like `reference_month.parquet`.
  `load_reference` reads it when present; `typical_retention` gives the medians.
- **Page**: the tile is HTML and CSS (like Who's building with it), so it follows the
  Light/Dark choice, and its hover needs no script.

## Deploy order

Copy `gh_repo_cohorts.parquet`, `reference_month.parquet`, and
`reference_cohort.parquet` to the server before the new code: the old code ignores
them, and the new code refuses to search without the cohort file.
