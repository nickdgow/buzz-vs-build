# Stern notebook vs. v2: what changed and why

Oct 6, 2026 · Source material for the case study

The original analysis lives in `archive/stern_original.ipynb` (NYU Stern,
Dealing With Data final project, 2025). This note records how v2 differs
architecturally and why.

## The core difference

**Stern: ask the full dataset a new question every time.** Each keyword
taxonomy ran its own BigQuery query, scanning GitHub's full event history with
regular expressions over repo names *and* event payloads. The notebook warns
that this "costs over $50 per API hit" (cell 80), and a single exploratory
query reached about $165. Five taxonomies meant five expensive scans, and every
new keyword meant paying again.

**v2: build a compact index once, then search it locally for free.** One
query (about $4.29, Oct 6, 2026) condenses 13 years of GitHub activity into one
row per repo per month. A second query ($0.22) keeps only repos with 2+ human
contributors. Every search after that runs locally through DuckDB in seconds
for about $0.

The shift is from a variable cost per question to a one-time fixed cost.
Making extra questions free is what turns a one-off analysis into a product
anyone can use.

## Flaws in the original, and the v2 fix

| # | Stern notebook | Why it's a problem | v2 |
|---|---|---|---|
| 1 | Cost grows with each question: regex over the `payload` column for every taxonomy | $50–165 per query; exploration is unaffordable | One $4.51 build, then free local searches |
| 2 | GitHub side uses raw event counts; signal-to-code = HN posts ÷ GitHub events | GitHub grew many times over since 2013, so nearly everything looks like growth | `gh_totals` gives a denominator, so both sides are share of activity |
| 3 | Bot accounts counted as developers | Dependabot and similar bots open millions of PRs, inflating "code momentum" | Bots filtered out; only repos with 2+ human contributors in some month are kept |
| 4 | Different matching rules: plain substring for HN (`k in title.lower()`), word-boundary regex for GitHub | Same taxonomy, different matching, so the comparison is apples to oranges | One parser and one set of matching rules for both sources, covered by tests |
| 5 | Full HN CSV loaded into pandas memory | Works in Colab; doesn't fit a 4 GB server | DuckDB reads Parquet from disk |
| 6 | Five copy-pasted cell blocks, one per taxonomy | Bugs slip in: three taxonomies reuse the column name `hn_emb_pct` (cells 56–64) | One `search(terms, start, end)` function with tests |
| 7 | Kaggle key inline; service-account key file | Easy to leak, and the Kaggle key was exposed | Keys in `.env` only; keyless Google login (`gcloud`) |
| 8 | Dry runs showed cost but nothing enforced a limit | One typo could run a $165 query | Byte cap enforced twice (our guard and BigQuery's `maximum_bytes_billed`), plus an explicit approval step |
| 9 | Five fixed questions, hard-coded | A new topic needs new code and new spend | Any visitor types any topic; answer in about 2 seconds |

## What carried over

- Dry-running before every query (now enforced by `pipeline/bq_guard.py`)
- Caching results to Parquet
- Fetching Hacker News one month at a time from the Algolia API (`fetch_month`)
- The five taxonomies, now the app's "Try" chips and the sanity check for the
  new data

## The trade-off we chose

Stern matched GitHub activity on repo names **and** event payloads (commit
messages, PR titles). v2 matches on **repo names only**, because scanning
payloads is what made each query cost $50–165. v2 will miss some activity,
such as ROS work inside a repo named `acme-firmware`.

That is a deliberate trade of some coverage for a roughly 1,000× cheaper,
instant product. The post-launch "repo metadata upgrade" (descriptions and
topic tags) recovers much of it.

A related decision: monthly totals (`gh_totals`) are computed over the same
trimmed set of repos as the matches, so a topic's share uses one consistent
filter on both sides of the division.
