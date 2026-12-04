# Data notes

Known issues in the source data and the decisions made because of them.
The About panel should summarize these for users.

## GitHub (GH Archive), checked Oct 6, 2026

**Decisions**

- The GitHub signal is **pushes only**. Pull requests are not used in charts
  or metrics.
- The GitHub data window ends **May 2026**. Months after that are in
  `data/gh_repo_month.parquet` but `search()` must exclude them.

**Why**

A daily count of all GH Archive events from April 2025 through August 2026
(about $0.22) found no missing days, but three problems:

1. **June 2025 step down (upstream).** Total events fell about 28% in one
   step (median 5.05M per day in May 2025 to 3.65M in June), across all event
   types, and stayed there. Most likely a change in what GitHub reports. Since
   every repo drops together, share-of-activity metrics should mostly cancel
   it out. Verify on the five taxonomies before launch.
2. **Pull request events collapse (upstream).** Median PR events per day:
   345K (May 2025), 211K (Nov 2025), 94K (May 2026), 7K (Jul 2026). The
   missing events cannot be recovered from GH Archive, so PR counts after
   about September 2025 are unusable. Mixing them with pushes would make
   every topic appear to decline.
3. **Index thins out from June 2026 (our pipeline).** The 2+ contributor
   filter counts contributors from pushes and PRs. With PR events gone, repos
   whose collaborators only appear through PRs stop qualifying, and new repos
   have little time to qualify. Repos with 2+ contributors in a month fell from
   about 410K (May 2026) to 90K (Aug 2026), while raw pushes upstream rose.

Through May 2026, new repos (180–250K per month) and repos with 2+
contributors in a month (350–450K) show only normal seasonal variation.

**Possible later fix:** rebuild the index (about $4.50) counting contributors
from pushes only, and extend the window once GH Archive's PR coverage is
understood. See the causes below first: extending past mid-2026 may not be
possible from GH Archive at all.

## Why GH Archive lost events (researched Dec 3, 2026)

GitHub's own reports show pull requests growing (43.2M merged a month in 2025,
up 23%; higher again in 2026), so the drops above are in the recording, not in
developer activity. GH Archive saves GitHub's public events feed by polling it.
The likely causes come from an outside analysis on GH Archive's issue tracker
(issue #326, Oct 30, 2026, by a CNCF DevStats engineer). The maintainer and
GitHub have not responded, but it matches every step we measured:

| When | Change | Effect |
| --- | --- | --- |
| May 24, 2025 | A GH Archive crawler change (its last commit) reportedly disabled its missed-events check | All event types down about 28%: our June 2025 step |
| Oct 7, 2025 | GitHub trimmed feed payloads to cut cost: most PR fields, plus push commit lists and counts ([changelog](https://github.blog/changelog/2025-08-08-upcoming-changes-to-github-events-api-payloads/)) | PR records lose detail; we don't read payloads, so no effect on us |
| Feb–Mar 2026 on | Non-push events reach the feed 30 s to 6 h late; the crawler reads only the newest page | PRs, issues, and stars collapse; pushes survive because they arrive at once |
| Aug 2026 on | Volume falls further; by late Oct 2026 hourly files hold only a few percent of normal, pushes included | Months after mid-2026 are unusable |

**What it means for us:** the site's data (pushes only, through May 2026) is
sound, and the June 2025 step hits every repo at once, so it mostly cancels in
shares. But a monthly refresh from GH Archive (backlog item 2) won't work
unless the crawler is fixed. Options to check before relying on any: the
alternative mirror mentioned in issue #326, or running our own collector.
Sources: [issue #326](https://github.com/igrigorik/gharchive.org/issues/326),
[CodePulse analysis](https://codepulsehq.com/research/github-archive-payload-cliff)
(a vendor, sampled hours).

**BigQuery copies are gone (found Dec 3, 2026).** The `gh_index` dataset is
empty: `repo_month_raw` (untrimmed), `repo_month`, and `totals` no longer exist.
The cause is unconfirmed; the likeliest is BigQuery's free sandbox deleting tables
after 60 days. The local Parquet files are the only copy of the index; any
question about the trimmed-out repos means re-reading GH Archive (about $2.50
for 2015 – May 2026).

## How much the 2+ contributor rule leaves out (measured Dec 3, 2026)

One query over GH Archive (412 GiB; inside the free 1 TiB monthly allowance,
worst case $2.52), using the index's own rules: pushes and PRs, bots excluded, a
repo kept when it has 2+ human contributors in at least one month (judged over
Jan 2015 – May 2026, so slightly different from the real index's 2013 – Aug 2026).

| Year | Pushes kept | Active repos kept (monthly avg) |
| --- | --- | --- |
| 2015 | 41% of 107M | 21% of 1.1M |
| 2018 | 36% of 256M | 18% of 2.5M |
| 2020 | 34% of 414M | 17% of 3.7M |
| 2022 | 32% of 551M | 14% of 5.0M |
| 2023 | 28% of 647M | 14% of 5.7M |
| 2024 | 25% of 816M | 14% of 6.3M |
| 2025 | 23% of 712M | 12% of 6.6M |
| 2026 (Jan–May) | 18% of 314M | 10% of 7.8M |

All years: 41, 38, 37, 36, 35, 34, 33, 32, 28, 25, 23, 18% of pushes kept (2015–2026).

**Reading it:**
- The site measures team-built code, a minority of GitHub pushes, and a
  shrinking one: solo repos went from 59% of pushes (2015) to 75% (2024). The
  fall speeds up after 2022 (32% → 28% → 25%), when AI coding tools spread; that
  timing fits but isn't proof of cause.
- Shares stay consistent because `gh_totals` uses the same kept repos. Without
  the rule, every topic's share would be diluted by fast-growing personal and
  practice projects, and topics popular in them would look inflated.
- 2025–26 numbers understate kept repos: PR events vanish from late 2025
  (repos whose second person only opened PRs stop qualifying), and recent
  repos have had fewer months to gain a second contributor. Treat 2015–2024 as
  the clean trend.


Every repo name in the index for 2013 and 2014 is the project alone
(`navigation2`), not `owner/project` (`ros-planning/navigation2`), because GH
Archive's older event format didn't record the owner. From Jan 2015 on, every
name has its owner.

Search matches the owner as well as the project, so owner-only matches start
abruptly in Jan 2015. In 2015–16 they're 56% of Robotics' matched pushes
(`ros-planning/*`, `ros2/*`), 54% for "google", and 94% for "microsoft".
Robotics' matched pushes went from 2,297 (Dec 2014) to 4,168 (Jan 2015), and
"microsoft" from 59 to 637: format changes, not real trends.

**Decision:** the comparison window starts **Jan 2015** (`FIRST_MONTH` in
`core/search.py`). Matching stays consistent and owner matching is kept.
2013–14 GitHub data remains in the files but is never shown or averaged.
Repairing old names from later names of the same repo ID was considered, but
repos that ended before 2015 would stay owner-less.

## Hacker News (Algolia API), combined Oct 7, 2026

`pipeline/hn_combine.py` turned 240 monthly CSVs (Oct 2006 – Sep 2026) into
`hn_stories.parquet` (4,788,280 stories, every ID unique) and
`hn_totals.parquet` (238 months).

- **Pre-launch months.** HN launched publicly in February 2007. Oct 2006 has
  45 test stories, Dec 2006 has 1, and Nov 2006 and Jan 2007 have none, so
  they are absent from `hn_totals` rather than stored as 0. `search()` should
  fill missing months with 0.
- **Gap check.** Only Dec 2006 and Feb 2007 are flagged (more than 40% below
  their neighbors' average), both because of the pre-launch months above.
  From launch on, no month is flagged; nothing was re-fetched.
- **Backfill log counts run slightly high.** The log counted lines, and a few
  titles contain line breaks. The Parquet row counts are the real numbers.
- **CSV format is stated, not guessed.** DuckDB's auto-detection decided from
  the first file that there was no escape character and then failed on
  doubled quotes in Sep 2014. `hn_combine` sets `quote` and `escape`
  explicitly.
- 9 stories have empty titles. They can never match a search, so they're
  left in.
- **Apostrophes changed in 2024.** Curly apostrophes (’) were 30–51% of
  apostrophe titles from 2013 to 2023, then about 1% from 2024 on, so the
  source apparently started straightening them. A straight-only match made
  "moore's law" look like it rose from 17 stories (2022) to 41 (2024); the
  real numbers are 54 → 41. `core/query.py` treats all apostrophes as equal
  (found by the Oct 7 code review).

## Taxonomy check against the Stern notebook, Oct 7, 2026

The Week 1 "done when" check: run the notebook's five GitHub regex lists
against `gh_repo_month.parquet` (Jan 2013 – Apr 2025) and compare with the
notebook's saved charts. Free; local DuckDB only.

The methods differ, so only the shape is comparable. The notebook matched
repo names **or** the full event payload (commit messages, PR text), counted
pushes and PRs, and kept bots. Our index matches repo names only, counts
pushes only, and drops bots and one-person repos.

| Taxonomy | GH growth 2020→24, ours | Notebook | Result |
| --- | --- | --- | --- |
| Simulation | +18.9% | +23.3% | Matches |
| Robotics | +23.2% | +14.1% | Matches direction |
| Embedded | +5.1% | +13.7% | Weaker |
| Polymer AM | +0.9% | +11.8% | Flat, not rising |
| Edge AI | −13.9% | +23.5% | Reversed |

**Why Edge AI reverses:** in our index it is almost entirely Apache TVM and
its forks (`apache/tvm`, `tqchen/tvm`, `masahi/tvm`, ...), so it tracks one
project's life cycle, which peaked in 2022. The notebook's payload match
caught any commit that mentioned these terms. The notebook's headline Edge AI
insight does not replicate with repo-name matching.

**Conclusion:** no pipeline bug. Repo-name matching is narrower, and a
narrow taxonomy can end up measuring a single project.

**Implications for search and taxonomies (Week 2–3):**

- Patterns like `onnx[-_ ]runtime` need the separator to be optional
  (`onnx[-_ ]?runtime`); as written, they miss `microsoft/onnxruntime`.
- Short tokens such as `tvm` let one project dominate a category. The "what
  matched" panel should make this visible, and curated "Try" chips should be
  checked for single-project dominance.
- Forks count as separate repos. Consider collapsing them later (needs fork
  metadata; see the post-launch repo metadata upgrade).

## Automated repos, Oct 8, 2026

Some repos are pushed by scripts, not people: package indexes
(`rust-lang/crates.io-index`), CI mirrors (`rust-lang-ci/rust`), generated
release repos (`ros2-gbp/*-release`), result dumps
(`Risk-DAO/simulation-results`), status pages, proxy and blocklist feeds,
mirrors, news bots. Our bot filter misses them because they push from
ordinary account names.

**Rule:** a repo is automated when its median month (months with pushes) has
more than 300 pushes per contributor (`pipeline/build_gh_names.py`). The median
repo-month has 3 pushes per contributor; 99.9% have under 348. Twenty famous
human projects have medians of 1–31. LLVM's 9-month history import in 2019
peaked at 940, but its median is 6, so it stays in.

**Size:** 4,368 of 19.8M repos (0.02%), carrying 16.3% of all pushes. The
automated share of pushes grew from 4.7% (2015) to about 20% (2021–22), so
leaving them in quietly shrinks every topic's GitHub share in later years.
Over the full window, cleaning the totals alone lifts growth for topics with
no automated matches (Simulation taxonomy +99% → +125%).

**Effect (GitHub growth, Jan 2020 – May 2026):** Rust +177% with them, −13%
without (5 automated repos, 61% of matched pushes); Robotics +53% → +34%
(9 repos, 10%); Simulation, Polymer AM, Kubernetes, Edge AI unchanged.

**Default:** search leaves them out of both matches and totals; the page says
what it left out, and a toggle includes them (spec:
`docs/specs/2026-10-08-automated-repos-design.md`). With the toggle on, all 16
benchmark results (8 searches × 2 ranges) were identical to before the
change. Search time is unchanged (0.6–0.8 s on the laptop).

**Known gaps:** repos with a median of 100–300 are a mix of machines and
people, and they stay in. Automation spread over many accounts may slip through.

## Verdict calibration, Oct 12, 2026

The verdict compares a topic with a market of 87 everyday tech terms
(`pipeline/build_reference.py`, `data/reference_month.parquet`). It ranks the
topic's effect, the median across start months of its talk-vs-building ratio
over the market's, against the market terms' own effects. A verdict appears
only beyond 9 in 10 (spec: `docs/specs/2026-10-09-verdict-design.md`).

**Why not count start months:** start months overlap heavily (Jan and Feb 2020
share 75 of 76 months), so a count repeats one observation. A rule of "ahead
in at least 80% of start months" gave a verdict to 33 of 49 typical terms. Of
those, 13 sat at exactly 0% or 100%.

**Calibration (Jan 2020 – May 2026, automated repos left out):** of the 87
market terms, 47 have enough evidence. Of those, 8 (17%) get a verdict: 4 talk
ahead, 4 building ahead. The other 39 read typical, and 40 are held back
(mostly thin HN talk). Since Oct 12, a topic that is itself a market term is left
out of its own comparison. Before that fix, 6 (13%) got a verdict.

**Verdicts for known topics (same range):**

| Topic | Verdict | Talk rank |
| --- | --- | --- |
| Linux | Talk outpacing building | 96% |
| Blockchain | Building outpacing talk | 2% |
| Docker | Typical (just under the line) | 89.6% |
| Embedded taxonomy | Typical | 80% |
| TypeScript | Typical | 71% |
| Rust | Typical | 65% |
| Python | Typical | 54% |
| Kubernetes | Typical | 27% |
| Simulation, Robotics, Polymer AM taxonomies | Not enough evidence (thin HN) | — |
| Edge AI taxonomy | Not enough evidence (thin HN; one repo has 56%) | — |
| LLM | Not enough evidence (no talk at the start of the range) | — |

**Known limit:** mature infrastructure is rarely in new repo names, so Linux
reads "talk outpacing building" from a naming effect, not hype. The page's
caveat says so. Each verdict takes under 5 ms; loading the market takes about
0.3 s, once per data build.

## Correlation check, Oct 13, 2026

An r tile was requested and deferred. Same-month correlation on the two lines
(3-month average shares, Jan 2020 – May 2026) is spurious: trending series
correlate whatever they measure.

| Pair | r on the lines | r on monthly changes |
| --- | --- | --- |
| Kubernetes talk vs its own building | +0.77 | −0.02 |
| Kubernetes talk vs Linux building (unrelated) | +0.84 | +0.08 |
| Python talk vs Docker building (unrelated) | +0.72 | +0.22 |
| Robotics talk vs Kubernetes building (unrelated) | −0.70 | −0.25 |

On monthly changes, all eight topics checked sit between −0.12 and +0.08, so
talk and building don't move together within a month. Any real link is likely
delayed, which is the post-launch lead/lag item; it should compare each r with
unrelated pairs, the way the verdict compares with typical topics.

## AI-suggested term sets: integrity risks, Oct 15, 2026

The ✦ Suggest terms assist lets the visitor tick terms, but a visitor who
accepts the AI's set inherits these problems. They were measured on the
Sonnet 5.5 set for "vector databases" (local data, no API calls):

| Term | First HN match | First GitHub match |
| --- | --- | --- |
| vector database | Oct 2020 | Mar 2023 |
| pgvector | Apr 2021 | Apr 2021 |
| qdrant | May 2021 | Oct 2020 |
| milvus | Jan 2020 | Jun 2019 |
| pinecone | Feb 2017 | Oct 2013 |

From Jan 2018, the generic terms alone give no answer, because they didn't
exist yet. All 8 terms give GitHub +484%, and most of that is new words
being coined, with the start held up by "pinecone" repos that predate the
product.

1. **Vocabulary drift (measured).** Product names coined mid-range turn
   "the word appeared" into growth.
2. **Older meanings of the same name (measured).** Earlier unrelated
   meanings ("pinecone", "atlas", "figure") inflate the start of a series.
3. **One-sided terms.** `c++` matches HN titles only (repo names can't
   contain "+"), and `cpp` mostly GitHub, so talk and building track
   different words.
4. **Hindsight bias.** The model knows which tools won, so recent periods
   get better term coverage than early ones.
5. **Mismatched comparison group.** The verdict's market is single,
   hand-written terms; an AI union of 8 terms is a different kind of query.
6. **No reproducibility.** The same topic can get different terms after the
   7-day cache. Not yet measured: 5 repeat calls would cost about $0.05.
7. **Tweaking until a verdict appears.** The 9-in-10 bar assumes one query
   chosen in advance.

**Built Oct 15 (the term-history check).** Each suggested term's first month of
steady use is found per side. Steady use means the first month whose 12 months
hold at least 6 matches; this skips stray early hits such as one 2008 "tinyml"
title. The model also gives an "in use since" year. Terms start unchecked when:

- they have no matches;
- our data shows them 2+ years before the model's year (an older meaning:
  "pinecone" repos from 2014 against ~2019, "tesla bot" repos from 2013 against
  ~2021);
- they were coined around or after the start month and only came into steady
  use after it.

An old word that only got popular later ("humanoids", ~1980) stays checked,
because more use of it is real growth in talk. A term too rare to show steady
use is judged by the model's year. A button moves the start month to when every
new term exists (vector databases: Jul 2023). One-sided terms are labeled, and
results built from AI terms say so beside the verdict. The paid re-check on 3
topics (~$0.03) confirmed the rules on real model output.

The earlier plan, kept for the record:
- A term-history check: the first month each term matches on each side, a
  warning or a later start date when that's after the range start, and an
  "in use since" year from the model to flag older meanings.
- One-sided-term labels.
- An "AI-suggested terms" note beside the verdict.

## Verdict minimum range, Oct 15, 2026

For each of the 87 market terms, the verdict at the shortest range allowed (ending
May 2026) was compared with the same range ending 3 months earlier:

| Minimum range | Terms judged | Get a verdict | Flip when dates move 3 months |
| --- | --- | --- | --- |
| 4 years (36-month span, 12 starts) | 42 | 19% | 24% |
| 3 years (24-month span, 12 starts) | 43 | 26% | 23% |
| 1.5 years (12-month span, 6 starts) | 46 | 24% | 30% |

3 years is as stable as 4, within noise for about 42 terms, and lets newer topics
in. 1.5 years flips more. The minimum is now 3 years. About 1 in 4 judged topics
flips at any length, nearly all between "typical" and "ahead" near the 9-in-10
line. A later fix could mark ranks of 85–90% as "close to the line".


## Category momentum, Nov 2026

`python -m pipeline.build_categories` writes `data/category_topics.parquet`: 82
topics in 9 categories (`pipeline/categories.py`), each with its 12-month
momentum (3-month average share ending May 2026 vs ending May 2025), evidence
counts, signal, and the longest time-range preset its data supports.

- **Typical baseline (the 87 reference topics, same months):** talk 20th
  percentile −43%, median −17%, 80th +19%; building −33%, −22%, −1%. The typical
  topic's share fell because AI took a bigger slice of both sites. So a side
  "outpaces" above the 80th percentile and "lags" below the 20th, and the labels
  say *outpacing* and *lagging*, not rising and falling: Malware's building +1%
  is in the top 20% this year (user decision, Nov 5).
- **Signal counts:** Building outpacing 22, Typical 18, Outpacing on both 17,
  Talk outpacing 10, Building lagging 6, Talk lagging 5, Thin data 4 (under 50
  stories or 50 repos in the year). No one label dominates.
- **Story and gap cards** rank by the size of the gap, |ln(1 + talk) − ln(1 +
  building)|, among labeled topics with at least 100 stories and 100 repos.
  Percentile ranking picked Fine-tuning (+29% / −47%) over vibe coding (−42% /
  +224%) because it caps every top-20% topic at the same value (user decision,
  Nov 5). Current picks: vibe coding; then Bun, Claude, ClickHouse.
- **Match checks on ambiguous names:** Cursor, Gemini, Swift, Rust, and Solana
  match on-topic. "Llama" now leaves out llama.cpp and LlamaIndex (llama.cpp
  forks were most of its repos; llama.cpp is its own topic). Bare "Spark"
  matched Nvidia DGX Spark, OpenAI Codex Spark, Meta Muse Spark, and Bitcoin
  Spark projects; Apache Spark alone had 30 stories a year, so Databricks
  replaced it (user decision, Nov 5).
- **Data quality noted:** Red Hat's test system creates about 300,000
  short-lived repos (`redhat-appstudio-*`, `rhtap-*`) that pass the
  two-contributor rule; they slightly inflate GitHub totals. Not fixed yet.
  (Fixed Nov 6: see the next section.)

## Data cleansing, Nov 2026

`pipeline/excluded_owners.py` lists owners whose repos are junk for our
purposes; `python -m pipeline.build_gh_names` drops their repos from the search
files and records their pushes per month in the `excluded` column of
`gh_automated_month.parquet`, which the GitHub totals always subtract (even with
Include automated on). Final rebuild Nov 6 (build `5e6bcdd1`), then the reference
and category files.

- **Who is excluded:** 19 hand-checked owners (Red Hat and Stacklok test
  systems, and bot accounts whose logins don't end in "[bot]", such as
  `renovate-bot`), plus a farm rule: an owner with at least 5,000 repos whose
  median repo has pushes in one month or less. The rule also caught
  `learn-co-students` (107,078 Flatiron bootcamp lab repos), `gitenberg`
  (20,813 Project Gutenberg book repos), `acciojob` (8,179 student repos), and
  two Atomist test accounts (user decision, Nov 6: keep the rule). Nautobot,
  Turbot, and `dependabot` stay: `dependabot` is GitHub's team building
  Dependabot (dependabot-core: 33 contributors, 110 months), and the bot itself
  pushes as `dependabot[bot]`, which the index already drops (user decision,
  Nov 6; it was on the first list).
- **Size:** 794,951 repos (4.0% of repo IDs) and 10.7M pushes (0.70% of all
  pushes, Jan 2013 – May 2026) removed. A few single repos went with them
  because they once lived under an excluded owner (for example
  `konflux-ci/ci-helper-app`, formerly `redhat-appstudio-qe/ci-helper-app`).
- **Why the farm rule matters:** the farms barely touch recent numbers (under
  0.2% of matched repos for React, Python, and Node.js since mid-2023), but the
  bootcamp account peaked in 2019–2021 and then stopped, so it distorted long
  ranges: in 2016–2019 it and the other farms were 38% of "rails" repos, 28% of
  "ruby", and 73% of "sinatra".
- **Before → after, repos with pushes in Jun 2023 – May 2026:**

  | Search | Before | After | Change |
  | --- | ---: | ---: | ---: |
  | `golang` | 21,845 | 2,112 | −90% |
  | `nodejs, node.js` | 38,822 | 8,269 | −79% |
  | `spring boot, springboot` | 13,538 | 5,529 | −59% |

- **Python, Jun 2021 – May 2026:** GitHub share growth −53.3% before, −24.0%
  after (HN −20.4%, unchanged). Junk repos had been inflating the GitHub
  totals in recent years, which made almost every topic's share look like it
  was falling.
- The old category file is stale after this rebuild; the app ignores it (build
  IDs) and shows the Try chips until `python -m pipeline.build_categories` runs.

## Taxonomy v2 re-measure, Nov 6, 2026

`python -m pipeline.build_categories` on the cleaned data: 168 topics in 13
domains (`pipeline/categories.py`, the spec's appendix). Approved by the user
Nov 6.

- **Every topic passes the data rules;** none is Thin data. 48 are quiet
  (building only), exactly the spec's (B) predictions.
- **Closest to the lines:** Data modeling (50 stories, the minimum); NATS, PLCs,
  MuJoCo, FreeRTOS (202–207 repos against the 200 bar for quiet topics). Watch
  them at the next refresh.
- **Typical topic (12-month change):** talk −17%, building −22%; outpacing above
  +19% talk or −1% building. Barely changed by the cleansing (building median
  −21.6% before, −21.7% after): junk was 0.7% of pushes.
- **Signals:** Typical 54, Building outpacing 49, Talk outpacing 22, Building
  lagging 19, Outpacing on both 16, Talk lagging 8.
- **Cards:** story Vibe coding (talk −42%, building +224%); gaps DeepSeek,
  ClickHouse, Zero-knowledge.
- **Building-only rule (final review, Nov 6):** a result is building-only when
  its talk is too thin for a verdict *and* it has under 50 stories in the range's
  last 12 months, with enough repos and no repo above half the pushes. The first
  version used only the 3-month verdict test (under 30 stories at the start or
  end), which caught Django (188 stories a year), GraphQL, Kotlin, and Vue.
- **Quiet chips' ranges:** 22 open on Past 5 years, 15 on Past 10, 7 on All, 2
  on Past 3 (MuJoCo, Autoware), and 2 on Past year (LeRobot and NVIDIA Isaac are
  new).
