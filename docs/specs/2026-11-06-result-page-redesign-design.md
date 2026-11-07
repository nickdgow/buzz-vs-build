# Result page redesign: new secondary charts, no verdict, topic overview

Nov 6, 2026 · Post-launch UI pass · Approved by the user in conversation (Nov 6)
after five rounds of mockups. The approved page is
`docs/specs/assets/2026-11-06-result-page-proof-v5.html` (open it in a browser;
it has a light/dark switch). This file is the record; where the two differ on
wording, this file wins.

## Why

The two secondary charts on the live result page don't work: the quarterly
talk-vs-building bars are too wide, and quarters vanish when a ratio can't be
drawn on a log scale; the "How much matched" pair has uneven spacing and dates
that don't line up with the other chart. Separately, the verdict card says
"No verdict" or "Typical" for about 9 searches in 10 (Oct 12 calibration: 46%
held back, 45% typical, 9% a verdict), its 30-story cutoff is a rule of thumb,
and the yellow "rough" boxes scatter warnings around the page. The user's
principle: show the evidence clearly and let the reader decide.

## Goals, non-goals, anti-goals

- **Goals:** three secondary charts that add insight beyond the main chart and
  read well at any width; no verdict anywhere; plain counts behind every tile
  with small "Thin data" flags; a topic overview card beside the main chart;
  rows of cards that line up on a computer and stack cleanly on a phone.
- **Non-goals:** changing search, matching, the data files, the landing page,
  or the category tables (their signal labels stay); new data sources.
- **Anti-goals:** a chart with stretched or vanishing bars; two numbers on the
  page that measure the same thing differently; verdict language (a verdict
  card, the word "verdict", or verdict headlines such as "Talk is outpacing
  building") left on the result page or its help text; a warning shown as a
  yellow box. The talk-vs-typical chart's direction labels ("↑ Talk ahead",
  "↓ Building ahead") are chart labels, not a verdict, and stay (approved in the
  proof).

## The page, top to bottom (computer)

1. **Search row:** unchanged.
2. **Top row, two-thirds / one-third:** the "Buzz vs. code" chart card (as
   today, with the automated toggle and CSV download) beside the **topic
   overview card**. Both cards are the same height.
3. **Tiles row, thirds:** the three tiles (below). Same height.
4. **New charts row, thirds:** "Talk vs. building, against the typical topic",
   "How many projects are building it", "Who's building it". Same height.
   Building-only topics have no talk-vs-typical chart; the other two split the
   row in halves.
5. **What matched:** top Hacker News stories and top GitHub repos, as today.

Removed: the verdict card, the yellow note boxes, "Talk vs. building, compared
with the typical topic" (quarterly bars), and "How much matched".

**Phone (one column):** overview card first (its text capped at 3 lines with a
"More" control), then the chart, tiles, the new charts, What matched. Cards keep
their natural heights.

**Equal heights:** on a computer every card in a row is as tall as the tallest
one; widths scale with the window. Heights follow content (never a fixed pixel
height that could clip text).

## Topic overview card

- Placement and look are approved: the topic's name in the serif face, then 2 to
  4 sentences on what the technology is, then a small muted source line.
- **Content source (user decision, Nov 6: option 3, both):**
  - **Category topics (168):** descriptions drafted once with Claude (about $1.35
    in total, approved), checked by Claude against what the search actually
    matches, skimmed by the user (a review stop), and committed as a small text
    file in the repo (not in `data/`), so they deploy with the code. A search
    gets one when its parsed terms equal a category topic's terms. Source line:
    "Written for Buzz vs. Build."
  - **Typed searches:** one live Claude call per new topic, using the same model
    and client as ✦ Suggest terms (`core/assist.py`), grounded in the search's
    own matched story titles and repo names so the description is of what we
    matched (Rust the language, not the metal). 2 to 4 plain sentences, or a
    "can't tell" answer that falls back. Cached per parsed query, so repeats are
    free. Source line: "AI-written from the stories and repos this search
    matched." The model's text is shown as plain, escaped text.
  - **Limits:** its own cap of 20 calls a day overall, plus Suggest's
    per-visitor limit style (10 an hour), on top of the account's $5 a month
    Console cap (shared with Suggest). Worst case for both features together
    is about $9.60 a month, over the cap; when the cap or a limit is hit, or a
    call fails, the card falls back. The user can raise the Console cap.
  - **Fallback, "About this search":** the search terms, how many stories and
    repos matched in the range, and the dates. No invented text.
  - **Speed:** the description must never delay the chart. The card fills in
    after the rest of the result is drawn.

## Tiles

Each caption keeps today's wording and adds the counts behind the number:

- **Hacker News growth:** "… Based on {a} stories in the first 3 months and {b}
  in the last 3." (a, b = `hn_start_stories`, `hn_end_stories`)
- **GitHub growth:** "… Based on {a} repos in the first 3 months and {b} in the
  last 3." (`gh_start_repos`, `gh_end_repos`)
- **Talk vs. building:** caption unchanged.
- **"Thin data" flag:** a small pill beside the tile's label when that side's
  count is under 30 at the start or end (`MIN_STORIES`, `MIN_REPOS`). The
  talk-vs-building tile is flagged when either side is. The number itself stays
  at full strength.
- **One repo dominating** (top repo over half the matched pushes,
  `CONCENTRATION`): the GitHub growth tile gets a flag reading "One repo: 62%"
  (the actual share), and its caption names the repo.
- **Building-only topics:** GitHub growth (caption adds "Typical topic, same
  dates: {typical building growth}."), Active repos ("{start} → {end}", caption
  "Repos with pushes in the first 3 months and the last 3."), and Hacker News
  stories (value = matched stories in the range, flagged "Thin data", caption
  "Matched stories in this range: too few to compare with building, so this
  topic is rated on GitHub building.").

## The three new charts

All three: a bordered card with a bold title and a one- or two-sentence muted
caption; time charts use the main chart's dates, monthly points, year ticks,
the site fonts and colors, a fixed chart height of about 210 px, and the last
value labeled at the line's end; charts are locked like today's (no zoom, no
drag; hover shows values).

1. **Talk vs. building, against the typical topic.** Each month's
   talk-vs-building ratio divided by the typical topic's ratio for the same
   start and month (`typical_series`), on a log scale centered on 1×. The area
   between the line and 1× is shaded orange above and blue below; labels "↑ Talk
   ahead" and "↓ Building ahead" sit at the left. Months with no ratio are gaps.
   Caption: "Each month: above the line, talk is ahead of the typical tech topic
   over the same dates; below it, building is. Gaps are months with no matched
   stories."
2. **How many projects are building it.** For each month, the number of
   distinct matched repos with pushes in that month and the two before (the
   same measure as the tiles' start and end counts, so the first and last points
   equal them). Blue line with a light fill. Caption: "Repos with pushes in the
   past 3 months, month by month: {first} → {last}." The automated toggle
   applies. (The proof's "All of GitHub grew …" clause is dropped: the only
   GitHub-wide count, `gh_totals.active_repos`, is single-month and includes
   automated and excluded repos, so it measures a different thing. Builder
   check, Nov 6.)
3. **Who's building it.** The top 6 matched repos' shares of matched pushes in
   the range, then "Everyone else ({n} repos)" in grey. Each repo name sits on
   its own line above its bar (names never truncate) and links to GitHub.
   Caption: "Share of matched GitHub pushes, {start} – {end}. The top 6 of {n}
   repos hold {share}."

## Other notes from search

- The "rough" talk/code notes and the one-repo note are replaced by the tile
  flags and are no longer shown as text.
- The "No … matches" notes stay, as a plain muted line inside the chart card
  (or in place of the chart when none can be drawn), never a yellow box.

## Removing the verdict

- The page no longer calls `verdict()` or shows its text. `core/verdict.py`
  keeps what the charts and tiles use (`load_reference`, `typical_ratio`,
  `typical_series`, `typical_building_growth`, `evidence_reasons`); verdict-only
  code and its view text (`verdict_block`, `verdict_line`, `REASONS`, `CAVEAT`,
  `building_only_verdict`) go, with their tests.
- Help text: "How this works", the Our data page, the Custom range dialog ("A
  verdict needs at least 3 years"), and the category table note ("full chart and
  verdict") drop verdict wording; Our data explains the Thin data flag and the
  30 count.
- The reference file stays (the talk-vs-typical chart and tiles need it).
- Search log: the `verdict` field is replaced by `view` ("normal",
  "building_only", or "invalid"). Old log lines keep their old field.

## Constraints

- No new data files and no data rebuild; deploy is code only.
- A new search must not get noticeably slower: measure locally before and after
  (the repos-per-month count is the only new query work).
- User text reaches DuckDB only as parameters. Tests pass before every commit.

## Decided by Claude (vetoable)

1. The projects chart's "All of GitHub grew …" clause is dropped (it compared
   unlike counts).
2. Chart 1's "↑ Talk ahead / ↓ Building ahead" labels stay; they aren't a verdict.
3. Live overview descriptions get their own 20-a-day cap.
4. Category descriptions live in a committed file, so no data rebuild or copy is
   needed to deploy them.
5. Wikipedia was not used: it can't tell Rust the language from rust the metal.
