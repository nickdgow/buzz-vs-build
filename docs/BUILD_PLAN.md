# Buzz vs. Build — Lean Build Plan v2

Oct 5, 2026 · @Nicholas Gow

## What changed and why

v2 gets you a working local demo by October 25, a public link by November 1, and a launch kit by November 8. That's about 56 hours at roughly 12 hours a week.

The 3-week version I suggested earlier doesn't hold up, for two reasons:

1. **The hours didn't add up.** Three weeks at 8–10 hours is 24–30 hours. The scope I kept (Phases 0–4 trimmed, plus hosting and a launch kit) is closer to 55–60 hours, even with an AI coding assistant.
2. **The free hosting was a false economy.** Streamlit Community Cloud allows roughly 690 MB–2.7 GB of memory and puts idle apps to sleep ([Streamlit docs](https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app)). GitHub also rejects files over 100 MB, so a 1–2 GB index doesn't fit cleanly. A visitor clicking a link and seeing a "wake this app up" screen is a bad first impression.

| Area | Original plan | v2 | Why |
| --- | --- | --- | --- |
| Timeline | MVP end of week 5, polish by week 7, ~96 hours | Local demo end of week 3, public end of week 4, launch kit week 5, ~56 hours | A screen-shared local demo plus the build story is enough before public launch |
| Weekly hours | 16 | ~12, flexes down in busy weeks | Other commitments come first |
| AI feature | None; avoids paid AI APIs | AI search assist added in week 4 | Makes the AI-native claim concrete, for pennies a month |
| Lead/lag metric | In the MVP | After launch | The weakest statistics in the app; a shaky headline in front of visitors is a liability |
| Hosting | $5–10/month VPS with Docker and Caddy | Same; my free-hosting suggestion is reversed | About $7/month buys an always-on, fast link |
| Monthly auto-refresh | Week 5 | After launch | Data through May 2026 is current enough for a demo (GitHub data after that is unreliable; see `docs/DATA_NOTES.md`) |
| Shareable URLs, methodology page | MVP | Short About panel in MVP; URL state after launch | Saves 3–4 hours |
| Search logging (no personal data) | Week 7 polish | Week 4, at launch | Starts collecting "what real users searched" from day one |

## Hour budget and milestones

Five weeks, about 56 hours. Week 3's local demo is the milestone that matters most.

| Week | Dates | Hours | Milestone |
| --- | --- | --- | --- |
| 1 | Oct 5–11 | 12 | GitHub index on your laptop; HN backfill running |
| 2 | Oct 12–18 | 12 | `search()` returns all chart data; tests pass |
| 3 | Oct 19–25 | 12 | Local Streamlit demo; 3 user tests done |
| 4 | Oct 26–Nov 1 | 12 | AI search assist; public URL live |
| 5 | Nov 2–8 | 8 | README, 2-minute video, case study post |

**Priority rule:** other commitments come first, then the project. In a busy week, the project drops to 4 hours or less and the dates slide.

**If a week runs long, cut in this order:**

1. Move the case study post to after launch (keep the README and video).
2. Slide the AI search assist to week 5 and launch without it.
3. Ship with fewer "Try" chips (three taxonomies instead of five).

**Never cut:** the cost guardrails, the search tests, the three-person user test, and the public link. These are what make the project credible.

## Week 1 (Oct 5–11): guardrails and the GitHub index

Make overspending impossible, then build the index once. Start the HN backfill early so it runs in the background.

**Guardrails (~3 hours, original Phase 0, unchanged)**

- [x] Revoke the exposed Kaggle key; move secrets to a `.env` file listed in `.gitignore`
- [x] Create the repo with `pipeline/`, `core/`, `app/`, and `archive/` (original notebook); `core/` and `app/` appear with their first files, since Git doesn't track empty folders
- [x] Add `maximum_bytes_billed` to every query and budget alerts at $5 and $20
- [ ] Daily project quota: **blocked** until the account leaves the free tier (Google Cloud won't allow it yet); the per-query byte cap in `pipeline/bq_guard.py` is the backstop until then
- [x] Update the dry-run helper's price to $6.25 per TiB; confirm a deliberately oversized query gets refused

**GitHub index (~8 hours, original Phase 1 with fixes)**

- [x] Dry-run the index query with bot accounts filtered out (see Technical fixes); record the byte estimate
- [x] Run it into a table in your own dataset
- [x] Trim inside BigQuery before export: keep repos with 2+ human contributors in any month
- [x] Export as sharded Parquet to Cloud Storage, download, merge locally, then delete the cloud copies
- [x] Build `gh_totals.parquet` (monthly totals across all repos)
- [x] Taxonomy check against the notebook (Oct 7): 3 of 5 match; Edge AI reverses because repo-name matching narrows it to one project. See `docs/DATA_NOTES.md`

**HN backfill kickoff (~1 hour)**

- [x] Point `fetch_month` at 2006 through last month and let it run unattended, writing one file per month (finished Oct 6: 240 months, no failures)

**Done when:** both GitHub Parquet files are on your laptop, the five original taxonomies trend broadly like the notebook, and the HN backfill is running.

## Week 2 (Oct 12–18): finish HN data and build the search engine

One function, `search(terms, start, end)`, returns every number the charts need. Lead/lag waits until after launch.

**HN data (~2 hours)**

- [x] Combine monthly files into `hn_stories.parquet` and `hn_totals.parquet` (Oct 7: 4,788,280 stories)
- [x] Run the gap check (flag any month down more than 40% from its neighbors) and re-fetch flagged months (only pre-launch 2006–07 months flagged; nothing to re-fetch)
- [x] Retire the Kaggle CSV (never copied into this project; the Algolia backfill replaces it)

**Search engine (~10 hours, original Phase 3 minus lead/lag)**

- [x] Parse input: commas for OR, a leading minus to exclude, spaces/hyphens/underscores treated as equal (Oct 7, PR #1)
- [x] Escape user text and use word boundaries; pass terms to DuckDB as parameters, never pasted into SQL (Oct 7, PRs #1–2)
- [x] Return volume, share, 3-month rolling average, growth over the window, and the signal-to-code ratio (Oct 7, PR #3)
- [x] GitHub metrics use pushes only, start Jan 2015, and end at May 2026 (decided Oct 6 and Oct 7; see `docs/DATA_NOTES.md`)
- [x] Return the top 20 HN titles and top 20 repos behind each result (the "what matched" data) (Oct 7, PR #5)
- [x] Write the four pytest cases from the original plan; add a fifth: an excluded term really removes matches (`test_hn_excluded_term_removes_matches`; 219 tests as of Oct 12)

**Done when:** `search()` returns chart data for all five taxonomies in under 2 seconds from a notebook, and all tests pass.

**Status: done Oct 7, a week early.** Searches take 0.6–0.8 s on the laptop (2.5–2.75 s at 2 threads; server size is decided in Week 4).

## Week 3 (Oct 19–25): local Streamlit demo

By Sunday you can screen-share a working app.

**App (~10 hours, original Phase 4 trimmed)**

- [x] Search bar and month-range control (Oct 8, PR #6; the slider became a range button beside the search, Oct 13)
- [x] "Try" chips: Blockchain, Python, LLM — one verdict, one typical result, one guardrail (Oct 13)
- [x] Layout: the verdict and chart come first, and no element spans the whole page; rows split in halves or thirds (first tester's feedback, Oct 13)
- [x] Headline tiles: HN growth, GitHub growth, today's signal-to-code reading (Oct 8, PR #6; the third tile became "Talk vs. building" on Oct 12)
- [x] Buzz vs. code chart: both series indexed to 100 at the window start, on one axis (Plotly) (Oct 8, PR #6)
- [x] Talk vs. building over time (bars up or down from 1 = the typical topic, by quarter), plus small raw-volume bars (Oct 14)
- [x] "What matched" panel with linked HN titles and repos (Oct 8, PR #6)
- [x] Leave automated repos out by default, with a toggle (added Oct 8 after the prototype review; PR #7; `docs/specs/2026-10-08-automated-repos-design.md`)
- [x] Verdict: ranked against 87 typical topics, shown only beyond 9 in 10 (added Oct 8; done Oct 12, PR #8; `docs/specs/2026-10-09-verdict-design.md`)
- [x] Explain "change in share" on the tiles (start → end share) and in the About panel (added Oct 8; done Oct 12, PR #10)
- [x] Short About panel: data sources, what a match means, known blind spots ("How this works"; done Oct 12, PR #10)
- [x] Cache search results; query Parquet through DuckDB from disk instead of loading it all into memory (Oct 8, PR #6; cache keyed by build IDs)

**User test (~2 hours)**

- [ ] Three people who've never seen it type a topic and explain the result back to you; note where each got stuck and fix the top issue

**Done when:** the three testers explain results without help, and you can demo a search in under 60 seconds.

**Status (Oct 12):** the app is mostly built a week early, and renamed Buzz vs. Build (PR #9). Left: the three-person test (script ready Oct 13).

## Week 4 (Oct 26–Nov 1): AI search assist and public launch

Add one AI feature that clearly earns its place, then put the app online.

**AI search assist (~5 hours)**

- [x] A fuzzy topic ("small robots that see") goes to Claude, which returns include and exclude terms as JSON (Oct 14; structured output, `core/assist.py`). Uses Sonnet 5.5, not Haiku: a 10-topic side-by-side showed Haiku checking broad words like "robot" and "android" by default (~$0.008 per suggestion)
- [x] Suggest versioned and spelling variants automatically (`c++` → `c++20, c++17`; `node.js` → `nodejs`), since search treats digits and dots literally (decided Oct 7; about 1,700 HN titles say "c++" followed by a version number)
- [x] Show the suggested terms as editable chips before the search runs, so the user stays in control (checkboxes with our own per-term match counts, Oct 14)
- [x] Cache each expansion, rate-limit per visitor, and set a monthly spend cap in the Anthropic Console (app: 7-day cache, 10/visitor/hour, 300/day, Oct 14; $5 Console cap: user)
- [x] If the API fails, fall back silently to plain search (no key hides the button; any failure shows one muted line)
- [x] Term-history check before launch (Oct 15 integrity review; done Oct 15): first month each suggested term matches on each side, a warning or later start date when that's after the range start, an "in use since" year from the model to flag older meanings, one-sided-term labels, and an "AI-suggested terms" note by the verdict. See `docs/DATA_NOTES.md`

**Deploy (~6 hours, original Phase 5 minus automation)**

- [x] Rent a ~2 vCPU / 4 GB server (about $5–10 a month); check current prices at signup. Oct 30: prices have roughly doubled; AWS Lightsail chosen at $12 (2 GB) or $24 (4 GB), sized by a local 2 GB memory test (a search peaks at ~370 MB). Hetzner, the cheap option, was sold out. Steps in `docs/DEPLOY.md` (Nov 3: $12 plan, Ohio)
- [x] Package with Docker; put Caddy in front for automatic HTTPS (Nov 3; local Docker test passed)
- [x] Copy the Parquet files up manually; store the API key as a server environment variable (Nov 3)
- [x] Buy a custom domain (about $10–15 a year); it reads better than a hosting subdomain (Nov 3: buzzvsbuild.com, Porkbun, $11.81/year)

**Launched Nov 3 at https://buzzvsbuild.com**, two days after the Nov 1 target. The page loads in about 0.3 s. A new search takes about 14 s on the server (repeats and Try chips are instant); speeding it up is the next engineering task (`docs/DEPLOY.md`).

**Search logging (~1 hour)**

- [x] Log search text and timestamp only, with no IP addresses or personal data (Oct 15: plus non-personal context: source, dates, toggle, verdict; `data/search_log.jsonl`, `app/searchlog.py`)

**Done when:** the public URL loads in under 3 seconds on a phone, and the AI assist turns a vague topic into a sensible term list.

## Week 5 (Nov 2–8): launch kit

Package the story so a visitor gets the point in two minutes without clicking anything.

- [ ] **README (~2 hours):** architecture diagram, a 30-second search GIF, one-line setup
- [ ] **2-minute demo video (~2 hours):** problem, one live search, the AI assist, one trade-off you made
- [ ] **Case study post (~3 hours):** v1 at Stern, the $165-per-query wall, the redesign to about $0 per search, the user-test findings, when you chose AI and when you didn't, and what's next
- [ ] **Distribution (~1 hour):** share the link and post the case study once

**Done when:** you can walk someone from problem to live demo to trade-offs in 5 minutes.

## UI pass and feature ideas (added Nov 4, after launch)

Ideas from comp research (Google Trends, Exploding Topics, Glimpse, and others), ranked
for the audience: corporate strategists and investors tracking technology adoption.

- [x] Charts locked against stray clicks and drags; main chart fits phone width (Nov 3)
- [x] **Our data tab** (rank 1): sources, exclusions, how to read and cite the numbers (Nov 4)
- [x] **CSV download** (rank 3): each search's monthly numbers (Nov 4)
- [x] **Time presets** (rank 4): Past 1/2/3/5/10 years, All, Custom dialog; default Past 5 years; the LLM chip uses 3 years (Nov 4)
- [x] **Categories with top movers** (rank 2): nine categories, topics ranked by 12-month change against the typical topic, calculated ahead of time (Nov 5; `docs/specs/2026-11-04-categories-design.md`)
- [x] **Editorial redesign** (Nov 5): tagline, story and gap cards, off-white light mode and a dark mode, Fraunces and Inter, logo top left, results restyled (`docs/specs/2026-11-04-editorial-redesign-design.md`)
- [x] **Taxonomy v2 and data cleansing** (Nov 6): 13 domains, 168 topics (48 rated on GitHub building alone because HN barely covers them), about 795,000 junk repos from test systems and bots removed, and a building-only result view (`docs/specs/2026-11-06-taxonomy-v2-design.md`)
- [x] **Result page redesign** (Nov 6): three new secondary charts (talk vs. typical, projects building it, who's building it), no verdict card, counts and Thin data flags on the tiles, and a topic overview card (reviewed text for category topics, live AI text for typed searches) (`docs/specs/2026-11-06-result-page-redesign-design.md`)
- [x] **Home, Categories, and topic page split** (Nov 10): a chart-free Home tab (tagline and one search bar with Compare and ✦ Suggest terms), a Categories tab (a tile per category, then sortable tables, plus all 168 topics in one table), and results on a hidden topic page whose address carries the search, so links can be shared (`docs/specs/2026-11-10-home-categories-topic-design.md`)
- [x] **Owner-labeled search log** (Nov 11): a private link marks the owner's browsers, so the search log's new `who` field separates the owner's searches from visitors' (`app/owner.py`; setup in `docs/DEPLOY.md`)
- [x] **Light/dark fix, lighter page, clearer legend** (Dec 3): the site's colors now follow the Light/Dark choice in Streamlit's menu, not only the device (they used to clash: white chart labels on a light page); the light page is #FFFFF9 (was #FAF9F6); the chart legend reads "Hacker News stories" and "GitHub pushes". After prototyping eight palettes, the line colors became amber (#D37E01) and indigo (#6263E4), the most colorblind-safe pair (29.4 vs 23.1 for the old orange and blue); orange/green pairs failed or barely passed. The Our data page has thin lines between sections (`app/style.py`)
- [x] **Repos that stuck** (Dec 11): a tile with the share of each start year's new repos still active a year later, against the typical topic (Kubernetes 2023: 39% vs 24%; LangChain: 13%). Talk vs. building moved under the overview; the automated-repos switch moved inside the chart card; the **CSV download is pulled for now** (`view.csv_data` stays, to bring it back). Chosen after a backtest spike: trend runs and label track records didn't survive review (share falls for most topics when AI grows) (`docs/specs/2026-12-11-repos-that-stuck-design.md`)
- [x] **Noise and signal backdrop** (Dec 11): an animated backdrop that draws the tagline: a dotted amber sound wave (noise) on the left that ripples under the cursor, and an indigo sine wave (signal) on the right that glows under it. Full strength on Home; faded and still to the mouse on other pages; hidden on phones; a still frame for reduced motion. Chosen from 28 mockups (`docs/specs/2026-12-11-noise-signal-backdrop-design.md`)
- [x] **Redesign step 1: the instrument look** (approved Dec 17), so the site stops reading as AI-made: Archivo and IBM Plex Mono replace Fraunces and Inter; a cool graph-paper page, square ruled panels, and a cool near-black dark mode replace the cream page, rounded cards, and warm charcoal; tagline "Is anyone actually building it?"; no ✦; the main chart shades whichever side is ahead. Light and dark. Chosen from six directions (A–F) (`docs/specs/2026-12-17-instrument-look-design.md`)
- [x] **Redesign step 2: report structure** (design approved Dec 17; built Dec 17; not chosen Dec 18 — direction A ships instead, below; `docs/specs/2026-12-17-report-structure-design.md`): findings on Home, a Key takeaways box, a contents rail holding the topic overview, numbered exhibits with chart callouts, chart titles that state the finding, and year-over-year range presets. Sentences are written by rules tested on all 168 topics; a pattern ("9 in 10 everyday tech topics") is named only when the data isn't thin and the pattern holds for three end months
- [x] **Redesign step 2, as shipped: direction A** (chosen Dec 18; `docs/specs/2026-12-18-prototype-a-design.md`): the step-2 numbers, rules and Home findings in mockup A's simpler page: four tiles in one row, chart titles that state the finding, the chart beside the Overview and Most-discussed stories, even secondary cards, and a "Widest divergence · Last 12 months" strip on Home. No rail, takeaways box, exhibits or callouts
- [ ] **SQL practice for the case study:** the trend-run and label-backtest queries from the Dec 11 spike, rewritten by the owner in `sql/` (fill-in first, then from scratch)
- [ ] **Summary card** (rank 5, ~4 h; partly replaced by the topic overview card, Nov 6): an AI summary of what *our data* shows for the search, not a general description of the topic
- [ ] **Sub-term breakdown** (rank 6, ~5 h): which terms drive a topic (replaces the "topic map" idea)
- [ ] **Forecast** (rank 7): test first: forecast the last 12 months from earlier data and compare with "stays the same"; build only if it clearly wins (paid-tier candidate)
- Not now: top searches (rank 8: no log history yet; revisit Feb 2027) and a geography chart (rank 9: neither source has location data)

## Technical fixes folded in

Five issues in the original plan that would cost time or credibility if found late.

1. **Bots inflate GitHub activity.** Accounts like `dependabot[bot]` open huge numbers of PRs and count as contributors. Filter them in the index query (below).
2. **Trim before you export, not after.** The untrimmed repo-by-month table could be tens of GB to download. Run the contributor filter as a second query in BigQuery and export only what survives.
3. **Exports over 1 GB must be sharded.** BigQuery won't write one file that large, so use a wildcard path (for example `gh_repo_month-*.parquet`) and merge the pieces locally.
4. **Contributor counts don't add up across months.** The same person appears in many months, so summing monthly distinct contributors overcounts. Push and PR counts add correctly; compute any multi-month contributor totals directly in BigQuery.
5. **Don't load the Parquet files into memory.** The original says to load them once at startup. Instead, open DuckDB views over the files and let it read from disk, so a 1–2 GB index runs comfortably on a 4 GB server.

Updated index query (bot filter added):

```sql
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
```

The AI assist's output passes through the same escaping and parameterized queries as typed input, so a strange model response can't break a search.

## Post-launch backlog

Pick these up only after launch and only in quieter weeks, in this order.

1. **Lead/lag metric (~4 hours):** correlation at ±12-month offsets, shown only above a minimum volume and labeled as correlation, not cause. Compare each r with unrelated topic pairs before showing it: same-month r on the trend lines is spurious (see `docs/DATA_NOTES.md`, Oct 13). This replaces the r tile requested Oct 13.
2. **Monthly auto-refresh (~5 hours):** the GitHub Actions job from the original Phase 5, with a byte cap, sanity checks, and email on failure. **Blocked (Dec 3):** GH Archive has recorded only a few percent of events since about Aug 2026, so it needs a new data source first (`docs/DATA_NOTES.md`, "Why GH Archive lost events").
3. **Repo metadata upgrade (~12 hours):** the original Phase 6: descriptions, topic tags, language filter, related-term suggestions, and the 50-match precision check.
4. **Shareable URLs (~2 hours):** search terms and dates in the page URL.
5. **Insight write-ups (~2 hours each):** for example, revisit your 2024 Edge AI and Robotics calls with 2026 data.
6. **Ideas from the Oct 14 concept mockups (unscoped):** Compare (two topics side by side), Briefs (an exportable one-page market brief per topic), "Why did it move?" (an AI explanation of a spike from the stories behind it), and per-topic sub-term tables. Scope each one before building.
7. **Paid version (unscoped; idea Oct 30):** test demand before building anything: ask "would you pay, and how much?" in user tests and watch the search log. Then check whether the Hacker News (Algolia) and GH Archive terms allow commercial use. Building it means login, Stripe payments, terms and privacy pages, and fresh monthly data (needs item 2), about 25–40 hours. The site launches free: a paywall would block the visitors it's for. Working notes: `docs/PAID_TIER.md`.
8. **Match quality badge (~5–6 hours; scoped Nov 23):** a Strong / Partial / Weak badge on each result, rating whether the Hacker News matches and the GitHub matches describe the same thing (humanoid: commercial launches vs. student robot clubs). It combines the 50-and-50 evidence rule with two new fields on the existing topic overview call, so there's no extra AI call per search. Spike it on the 168 category topics first. Scope: `docs/specs/2026-11-23-match-quality-idea.md`.
