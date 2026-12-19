# The report structure (redesign step 2 of 2)

Dec 17, 2026 · @Nicholas Gow · Status: approved Dec 17

Mockups:
- `docs/specs/assets/2026-12-17-redesign-directions.html`, tab **F · A + report** (approved
  Dec 17): the overall report structure for Home and the topic page.
- `docs/specs/assets/2026-12-17-overview-placement.html`: five places for the topic
  overview. The owner chose **5 · In the rail** (Dec 17).

Step 1 (`docs/specs/2026-12-17-instrument-look-design.md`) built F's *look* and is live.
This step builds F's *structure*. It keeps every style from step 1 and reuses the colors,
fonts, and `bvb-` classes in `app/style.py`.

## Why

The site should read as analysis, not a dashboard. A consultancy-style report tells the
reader what the data shows (Key takeaways), then backs each claim with a numbered exhibit.
A strategist or investor can screenshot a takeaway and trust it. That is the
point: data turned into claims that hold up.

The hard part is trust. Every sentence is written by fixed rules from the numbers (no AI),
and **a sentence must never say more than the data shows**. The Dec 17 spike (below)
showed how easily a naive rule overstates.

## Goals

- **Topic page as a report:** a pinned contents rail on the left (which also holds the
  topic overview), a Key takeaways box near the top, numbered exhibits, chart titles that
  state the finding, callouts on the main chart, and a source line under each exhibit.
- **Home findings:** up to three findings written from real data under the search bar, each
  with its numbers, a sparkline, and a link to the topic.
- **Year-over-year ranges:** "Past year" means the same month a year earlier through the
  last month (May 2025 – May 2026), and every other preset likewise, so the Categories
  table, Home findings, and the topic page always show the same numbers.
- Light and dark, desktop and phone, like step 1.

## Non-goals

- New metrics or data sources. Every number already exists in `SearchResult`, the
  typical-topic reference, or `category_topics.parquet`.
- AI-written takeaways. The topic overview stays AI- or hand-written, as today, and is
  labeled as such; takeaways are rule-written only.
- A segmented 1Y/2Y/… range control (still the dropdown).
- Highlighting the rail item for the section on screen (a "scroll spy"). Left as a later
  nicety; the rail is a static list of links in this step.
- Fixing the Categories tile's "biggest gap" pick, which can choose a thin-data topic
  today (for example Zero-knowledge). Same problem as Home findings had; a follow-up.
- A concentration comparison ("more spread out than 9 in 10"). See "Rejected rules".

## Anti-goals (a failure even if it works)

- **Any sentence that overstates.** A pattern word on thin data, a "9 in 10" claim that
  flips when the range ends a month earlier, or a big percent change measured from a
  handful of stories.
- Takeaways that disagree with the tiles or charts beside them.
- A Home finding whose number differs from the topic page it links to.
- Losing anything from step 1: the look, light/dark, the colorblind-safe amber and indigo.
- A slower topic page. The takeaways may use only data the page already loads (the search
  result and the reference), with no extra searches.

## Decisions by the owner (Dec 17)

1. **Direction F** (Dec 17, with step 1), knowing it reopens the Nov 10 "no charts on
   Home" decision: Home gets findings with sparklines.
2. **Takeaway style B:** describe the numbers, and name a pattern only when it's extreme
   (beyond 9 in 10 everyday tech topics), "as long as the conclusion is never overstated."
   Weighed against A (describe only) after seeing that pattern sentences appear on about
   4 in 10 topic pages; B kept because Home needs the same ranking to pick its findings.
3. **Year-over-year presets** (over custom-range links): every preset measures a full N
   years of change, so Past-year numbers shift slightly site-wide.
4. **The topic overview goes in the contents rail** (option 5 of 5 mockups).
5. **The per-side test everywhere** (after the decision aid
   `docs/specs/assets/2026-12-17-pattern-tests.html`): a pattern ranks each line's own
   change (talk, building) against the typical topic's, on Home and the topic page alike.
   The gap between the lines is described in numbers but never ranked. Chosen over the
   gap test because it reads plainly and catches topics where both lines boom together
   (AI agents: talk +246%, building +317%, an ordinary gap).

## Approaches considered

**Where the rules live.**

| Option | Trade-off | Verdict |
| --- | --- | --- |
| One rules module, `core/takeaways.py`, used live by the topic page and at data rebuild by `pipeline/build_categories.py` | Most new code, but each rule is written once and tested on its own | **Chosen** |
| Precompute every sentence into a data file | Fastest pages, but typed searches (anything outside the 168 topics) would get no takeaways | Rejected |
| Rules inside `app/view.py` with the other page text | Less structure, but that file is 1,000+ lines and rules that decide what's true should be tested apart from wording and layout | Rejected |

**The contents rail.**

| Option | Trade-off | Verdict |
| --- | --- | --- |
| A narrow first column on the topic page, made sticky with CSS on its `stColumn` | Tested Dec 17 in Streamlit 1.65: stays pinned while scrolling, anchor links jump to each section | **Chosen** |
| `st.sidebar` | Natively pinned, but adds a collapse arrow, sits outside the page grid, and conflicts with the top nav | Rejected |
| Sticky on the container *inside* the column | Tested: does not stick (the column is only as tall as its content) | Rejected |

**Where the overview goes.** Five mockups (Dec 17): appendix at the bottom, beside the
chart (today), a standfirst under the title, paired with the takeaways, and in the rail.
The owner chose the rail.

## Evidence: the Dec 17 spike

`search()` was run for all 168 category topics and the 87 typical-topic terms at four
ranges (Past year, 3, 5 years, All): 1,020 searches on local data. Scripts were throwaway
(`scratchpad/spike2/`); the findings that shaped the rules:

1. **Thin data is the normal case.** At 5 years, only 39 of 168 topics have no thin flag:
   70 are thin (mostly too few HN stories at one end), 44 are building-only, 15 have no
   data at the start. So the careful version of every sentence is the common one.
2. **"Beyond 9 in 10" alone overstates.** DeepSeek's building ranked above 97% of typical
   topics for May 2025 – May 2026, and at 0% with the range ending one month earlier,
   because its January 2025 spike sat in the starting window (that comparison moved the
   start month with the end; the final rule keeps the start fixed, under which DeepSeek's
   talk decline holds and qualifies). Of the category topics whose
   talk-vs-building ratio was extreme at the last month, about 4 in 10 (14 of 35, across
   the four ranges) were not extreme one or two months earlier. Hence the
   three-month stability check.
3. **The biggest gaps are mostly thin.** The top Home candidates by gap size (Arm 64-bit,
   Tauri, Zero trust, A2A, Stablecoins, WebSockets, Zero-knowledge) are all thin on the
   12-month range: talk changes of +263% or +429% resting on 13 stories.
4. **Lines cross often.** At 5 years, the median topic's talk and building lines cross
   about 8 times; only 15 never cross. So "who's ahead" needs rules about how long a lead
   lasts.
5. **Stickiness differences are real when they're extreme.** All 32 topics beyond 9 in 10
   on Repos that stuck were at least 2.7 standard errors from the typical topic.
6. **How often each pattern fires (category topics):** a per-side trend pattern is
   possible on 26 of 60 well-covered Past-year pages and 14 of 39 at 5 years (at the
   last month; the stability check removes some); the stickiness pattern on 32 (5 years);
   peak callouts on 34 (Past year) and 71 (5 years) pages.
7. **A mismatch on the live site:** Categories measures Vibe coding's building as +224%
   (May 2025 – May 2026); its topic page's Past year (Jun 2025 – May 2026) shows +119%.
   Fixed by the year-over-year presets.

## The design

### Shared terms

- **Typical topic:** the 87 everyday tech terms in `pipeline/build_reference.py`, minus
  the topic's own term, with the same usability rules as `typical_ratio()` in
  `core/verdict.py` (at least `MIN_STORIES` stories in the start and end windows, shares
  above zero; at least `MIN_MARKET_TERMS` usable terms, or no comparison is made).
- **Thin:** `evidence_reasons(result)` from `core/verdict.py`: `thin_hn` (fewer than
  `MIN_STORIES` stories in the start or end 3-month window), `thin_repos` (fewer than
  `MIN_REPOS` repos), `concentrated` (one repo has more than `CONCENTRATION` of pushes),
  `missing_index` (no matches at the start).
- **Beyond 9 in 10:** the value is above at least 90% of usable typical terms (high), or
  below at least 90% of them (low). Count "above" and "below" separately so ties never
  help a claim.
- **Stable:** the same comparison, re-run with the range ending 1 and 2 months earlier
  (same start), is also beyond 9 in 10 in the same direction. Where those earlier
  comparisons can't be made, the pattern is not named.
- **Wording of a pattern:** always "9 in 10 everyday tech topics", never a higher number,
  even at the 100th percentile. A pattern is named only when the data is not thin,
  it's beyond 9 in 10, and it's stable.
- **Direction words follow the sign** (builder check, Dec 17). The typical topic's share
  falls each year, so a side can beat 9 in 10 topics while its own share still fell. The
  verb always matches what the side did: high and rose → "grew faster than"; high but
  fell → "held up better than"; low and fell → "fell further than"; low but rose → "grew
  less than".
- **Stable, precisely:** the start month stays fixed and only the end moves back (for
  Past year: May 2025 – Apr 2026 and May 2025 – Mar 2026), on the topic page and Home
  alike, so Home and the Past-year page it links to always reach the same verdict.
- **One comparison group everywhere:** every percentile in this design (topic page and
  Home) ranks against the typical topic as defined above: the topic's own term left out,
  talk compared only on terms with enough stories. The existing `talk_pct`, `build_pct`,
  and Categories labels are left as they are; Home's new columns use this group.

### `core/takeaways.py`

Pure functions, no Streamlit, no database. Inputs: a `SearchResult`, the `Reference`
(may be None), and the last judged cohort year. Output, for example:

```python
@dataclass(frozen=True)
class Report:
    takeaways: tuple[str, ...]          # 0–3 sentences, in order: trend, stick, who
    trend_title: str                     # Exhibit 01's title
    stick_title: str                     # Exhibit 02's title
    who_title: str                       # Exhibit 03's title
    callouts: tuple[Callout, ...]        # 0–3 marks on the main chart
```

Takeaways are plain strings with markers for the talk and building number colors (the
page renders them; every value is escaped). Builders may restructure the types.

#### Takeaway 01: the trend

*Two-line topics* (not building-only):

- `missing_index` → "No talk or no building at the start of this range, so the two can't
  be compared. Try a later start." (no other trend text).
- Otherwise each side, in "Since {start month}, {talk side} and {building side}":
  - side thin (`thin_hn` for talk, `thin_repos` for building) → "talk went from {a} to
    {b} stories a quarter, too few to measure its change" (start and end 3-month counts;
    repos for building). No percent.
  - change under 5% either way → "talk's share of Hacker News held about steady (+3%)".
  - otherwise → "talk's share of Hacker News fell 39%" / "building's share of GitHub
    rose 12%".
- If neither side is thin: the comparison. Ratio = talk index ÷ building index at the end
  (`signal_to_code_now`).
  - The lines end within 10% of each other (|talk − building| ÷ the larger < 0.10, the
    same test as Exhibit 01's "end level" title, so the two never disagree) → ", so the
    two moved about together." (Dec 18: this was 1/1.1 ≤ ratio ≤ 1.1, which left a sliver,
    ratios 1.1–1.11, where the title said "end level" and the takeaway "1.1× better".)
  - else → ", so building did 1.3× better than talk" (or talk than building), then the
    typical topic in the same words: "(typical topic: talk did 1.5× better)".
- Pattern (B), per side: when nothing is thin, each side whose own change is beyond 9 in
  10 and stable gets a sentence with the sign-following verb, for example "Building grew
  faster than for 9 in 10 everyday tech topics." When both sides qualify in the same
  direction, one sentence: "Talk and building both grew faster than for 9 in 10 everyday
  tech topics." Opposite directions: two sentences, building first. This is exactly the
  test and wording Home uses, so a Home finding is always repeated on its topic page.
- The talk-vs-building ratio is never ranked; it is only described.

*Building-only topics* (`view.building_only`):

- "Building's share of GitHub pushes grew 15% since Jun 2021 (typical topic: −39%).
  Hacker News talk is too thin to compare (108 stories in this range)."
- Pattern: building's change beyond 9 in 10 and stable, and not `thin_repos` → "Building
  grew faster than for 9 in 10 everyday tech topics." (sign-following verb, as above).

#### Takeaway 02: did it stick

- The newest judged start year with at least `MIN_NEW_REPOS` new repos (the year the
  Repos that stuck tile reports): "39% of the repos started in 2023 were still active a
  year later (typical topic: 24%)."
- Pattern: share beyond 9 in 10 among typical terms with enough new repos that year, and
  at least 2 standard errors from the typical median (standard error = √(p(1−p)/n)) →
  "A bigger share stuck than for 9 in 10 everyday tech topics." (or "smaller"). No
  stability check: cohorts are yearly and don't move with the end month.
- No judged year → no takeaway 02 (the tile already says "Too early" or "Too few").

#### Takeaway 03: who builds it

- Top repo above `CONCENTRATION` → "One repo, {name}, holds 51% of matched pushes, so
  this trend may reflect one project."
- Otherwise → "The biggest repo holds 1.6% of matched pushes and the top six 7%, across
  10,636 repos." No pattern word.
- No matched repos → no takeaway 03.
- Every share here, and Exhibit 03's caption and bar labels, use one format
  (`core.takeaways.format_push_share`: whole percents from 10%, one decimal below, two
  significant digits under 1%), so the takeaway's numbers match the exhibit's word for word.

#### Exhibit titles (chart titles that state the finding)

Exhibit 01, the main chart, in order:

1. Building-only → "Building grew 15% since Jun 2021" (or "fell").
2. Any thin flag, or no index → neutral: "Hacker News talk vs. GitHub building".
3. Lines end within 10% of each other (|talk − building| ÷ the larger < 0.10) → "Talk and
   building end level, both down about 34%" ("up"; "both near where they started" when
   the average is within 5 of 100).
4. One side has led the whole range → "Building has stayed ahead of talk the whole time".
5. The current lead has lasted at least 6 months → "Building has stayed ahead of talk
   since Feb 2022" (the first month after the crossing).
6. The lines crossed 4 or more times → "Talk and building keep trading the lead". A
   crossing counts only once the lines are at least 10% apart (the "end level" test of
   rule 3): months within 10% of each other keep the earlier leader, so tiny crossings
   near 100 don't count (owner, Dec 18: "Ignore tiny crossings"; DeepSeek Past year had
   read "trading" though building did 3.4× better). The shading still follows every
   crossing.
7. Otherwise → "Talk moved ahead of building in Mar 2026".

"Ahead" means the higher index (grew more since the start month), the same meaning as the
step-1 shading. Leads and crossings come from `view.ahead_runs`.

Exhibit 02: the stick pattern's wording as a title when it fires ("A bigger share of its
repos stuck than for 9 in 10 everyday tech topics"); otherwise "Repos that stuck, by
start year". Exhibit 03: "One repo does most of the building" when concentrated;
otherwise "Who's building with it". Exhibits 04 and 05 keep today's titles.

#### Callouts on the main chart

At most three, each a small ruled label joined to its point (as in the F mockup):

- **Peak, per side:** the month with the highest index, shown as "Talk peak · Nov 2021 ·
  180", only when all hold: not in the last 3 months; at least 125 and at least 1.25× the
  side's last value; the side is not thin; the peak's 3-month window has at least
  `MIN_STORIES` stories (talk) or `MIN_REPOS` repos (building).
- **Lead change:** when Exhibit 01's title is rule 5 ("…since Feb 2022"), a mark where that
  lead began: "Building ahead from Feb 2022".
- Building-only: building peak only. No callouts when the chart isn't drawn.

Callouts are Plotly annotations; label colors use the side's text color in light and
dark (the builder picks a way, since Plotly can't read the mode; step 1 kept chart line
colors fixed for the same reason).

#### Source lines

One muted mono line under each exhibit, for example "Source: Hacker News (Algolia) ·
GitHub pushes (GH Archive) · automated repos left out · Buzz vs. Build analysis".
"left out" becomes "included" when the toggle is on. GitHub-only exhibits (02, 03, 05)
drop the Hacker News part; Exhibit 04 adds "typical topic: 87 everyday tech terms".

### The topic page

Order, top to bottom, in the report column:

1. **Header** as today: back line, topic name, ? (How this works), terms chip, range.
2. **Tiles row** ("meters"): Hacker News growth, GitHub growth, Talk vs. building, Repos
   that stuck, in one row of four. (Today's side tile joins the row; building-only topics
   keep their own three tiles plus Repos that stuck.)
3. **00 · Key takeaways:** a ruled box, header "Key takeaways · Written from the numbers
   below", numbered 01–03 in square mono badges. Hidden when there are no takeaways.
4. **01 · Trend (Exhibit 01):** the main chart, full width, with its title, units line,
   callouts, source line, notes, and the automated-repos toggle (as today).
5. **02 · Did it stick (Exhibit 02)** and **03 · Who builds it (Exhibit 03)**, side by
   side: today's Repos that stuck columns and Who's building bars.
6. **04 · Against the typical topic (Exhibit 04)** and **05 · Projects (Exhibit 05)**, side
   by side: today's charts. Building-only topics have no Exhibit 04, and numbering closes
   up (Projects becomes 04). The exhibits after the trend pair two to a row in drawn order,
   so when one is missing (a Past-year page has no Did it stick) the next moves up beside
   its neighbor; only a leftover last exhibit sits alone at half width.
7. **Method:** What matched (as today's expander) and a link to How this works.

Each exhibit has a small mono label above it ("EXHIBIT 01 · TREND") with a ruled line, as
in the F mockup, and an anchor for the rail.

**The contents rail** (left column, about 200px, pinned with `position: sticky` on the
column):

- Links: 00 Takeaways, 01 Trend, 02 Did it stick, 03 Who builds it, 04 vs. Typical,
  05 Projects, 06 Method. Only sections that are drawn appear; numbers follow the page.
- Below the links, a ruled **About** box: the topic overview's title, text, and source
  line ("Written for Buzz vs. Build." or "AI-written from the stories and repos this
  search matched."), as the overview card has today. The AI overview still loads last,
  so it never delays the chart; the box shows a placeholder line until then.
- If the rail would be taller than the window (a long overview), the About text is capped
  at about 8 lines with a More control, so the pinned rail never hides its own bottom.
- **Under 900px wide (phones, narrow tablets):** no rail. The overview moves under the
  topic name as a one-line standfirst ("ABOUT" tag, first sentence, More to open the
  rest), as in option 3 of the overview mockup.

### Home findings

Under the search bar and its help line, a ruled panel like F's:

- Header: "Findings · May 2026 vs. May 2025" on the left, "All 168 topics →" on the right
  (opens Categories, All topics).
- Up to three rows: a number badge, one finding sentence, a sparkline (the existing
  `view.sparkline_svg`, 24 months), and the numbers "Talk −42% · Build +224%". A row links
  to the topic page at Past year, whose numbers now match exactly.
- Below the rows, one muted line: "Typical topic, same months: talk −17%, building −22%.
  A finding is shown only when it beats 9 in 10 everyday tech topics for three months
  running and rests on enough data."

**Which topics:** from `category_topics.parquet`, topics that:

1. are labeled (not "New this year" or "Thin data") and not quiet;
2. have no thin flag on the 12-month range (the same `evidence_reasons` the topic page
   would show for Past year);
3. have at least one side beyond 9 in 10, and stable (same start month, ending 1 and 2
   months earlier; see Shared terms).

Rank by `gap_size` (largest first), take one per category, show the top three. Fewer
qualify → fewer rows; none → no panel (Home as today).

**The sentence** names only the side(s) that are beyond 9 in 10:

- building high → "{Topic}: building grew faster than for 9 in 10 everyday tech topics"
  ("held up better" if its share fell)
- building low → "{Topic}: building fell further than for 9 in 10 everyday tech topics"
  ("grew less" if its share rose)
- talk high or low → the same with "talk"
- both sides → joined: "{Topic}: talk and building both grew faster than for 9 in 10
  everyday tech topics", or two clauses joined by "; " when they go opposite ways.
- The same sentence appears as a takeaway on the linked Past-year topic page.

With data through May 2026 this picks **Vibe coding** (building +224%, grew faster than
for 9 in 10), **DeepSeek** (talk −50%, fell further than for 9 in 10), and **ClickHouse**
(building +80%, grew faster than for 9 in 10). Arm 64-bit, Tauri, Zero trust, A2A,
Stablecoins, and WebSockets have bigger gaps but drop out on thin data; Cursor and
Claude lose to a bigger gap in the same category.

**The data:** `pipeline/build_categories.py` adds to each row what Home needs and the
page can't afford to compute at load: the 12-month range's thin flags (or its start and
end story and repo counts and top-repo share), and each side's percentile with the year
ending 1 and 2 months earlier. Home reads them; it runs no searches. Rebuild with
`python -m pipeline.build_categories` (local, free, a few minutes).

### Year-over-year presets

`view.preset_range`: an N-month preset starts `N` months before the last month, not
`N − 1`, so "Past year" is May 2025 – May 2026 (13 monthly points, 12 months of change),
"Past 5 years" May 2021 – May 2026, and so on. "All (since 2015)" is unchanged. Address
slugs (`1y` … `all`) are unchanged. Consequences to carry through: `DEFAULT_START`, the
Try chips, each category topic's `best_preset` (rebuild the category file), the Categories
table and topic page now agreeing, and tests that pin preset dates. Old links keep working
(the slugs mean the new ranges).

### Copy

- Rail labels and exhibit labels: IBM Plex Mono, uppercase, 11px, as step 1's labels.
- Takeaways and findings: Archivo, body size; numbers in the side's text color.
- Every number in a sentence matches the tile or chart it comes from (same rounding as the
  tiles: whole percents; ratios to one decimal in sentences, two on the tile).

## Rejected rules (and why)

- **Ranking the gap** (talk ÷ building against the typical topic's): the owner chose the
  per-side test (decision 5). The gap test missed topics where both lines boom together
  and would have disagreed with Home.
- **Concentration as a pattern** ("more spread out than 9 in 10"): the typical topic's
  top-repo shares aren't in the reference file and vary with the range; computing them
  needs new searches. The sentence describes, and the one-repo warning stays.
- **Peaks of any height:** a 3-month high only 10% above the start is noise; the 1.25×
  rule keeps callouts to real peaks (Kubernetes 5-year has none).
- **"Talk fades" on a falling share:** the typical topic's share also falls each year
  (talk −17%, building −22% over the last 12 months), so a falling share is not fading
  unless it's beyond 9 in 10.
- **Percentile alone, without stability:** see DeepSeek above.

## Tests

- `tests/test_takeaways.py`: each rule on small hand-built `SearchResult`s, including the
  hard cases from the spike (thin talk, thin building, building-only, missing index, one
  repo over half, lines crossing often, a pattern that is extreme only at the last month,
  a percentile of exactly 1.0 still reading "9 in 10").
- Home findings: selection (thin excluded, unstable excluded, one per category, at most
  three, none → no panel) and sentence wording.
- Presets: Past year is 13 months; slugs unchanged; category numbers equal the Past-year
  topic page's for a sample topic.
- A check over all 168 topics at 1 and 5 years that no takeaway names a pattern on thin
  data and that every number in a takeaway equals its tile (can be a slow test, marked).
- Run all of `pytest` before committing.

## Checks before calling it done

- Run the app locally and screenshot, in light and dark, at desktop and 375px: Home with
  findings; topic pages for Kubernetes (5y), Vibe coding (1y), SQLite (5y, a trend
  pattern: talk grew faster than for 9 in 10), Zephyr (building-only), Redis (crossing
  often), Tailscale (thin and one repo), and a typed search outside the 168 (AI overview
  in the rail). Docker 5y no longer names a pattern: stability drops it (Mar 2026 sits at
  89.5%), which is the guard working.
- Click every rail link; scroll to confirm the rail stays pinned and the About box fits.
- Compare with mockup F and option 5 of the overview mockup.

## Calls I made (the owner can override)

- Presets apply year-over-year to every preset, not just Past year.
- On phones, the overview becomes the standfirst under the title (the rail is hidden).
- Three takeaways at most: trend, stick, who. Peaks go on the chart, not in the list.
- Concentration is described, never ranked (see Rejected rules).
- Lead rules: a lead counts after 6 months; "level" is within 10%; "trading" is 4+
  crossings made while the lines were at least 10% apart.
- The rail About box caps at about 8 lines with More.
- Home findings are titled "Findings · May 2026 vs. May 2025" rather than F's "This
  month's findings", because they change only when the data is rebuilt.
- No scroll-spy highlight in this step.

## Left to the builder

- Exact types and function split in `core/takeaways.py`; how the page renders color
  markers.
- How the category build computes the 12-month thin flags and earlier-month percentiles.
- Callout label placement (offsets that avoid the lines and the end labels).
- CSS selectors and spacing (reuse step 1's `bvb-` classes).

## After approval

Mark "Redesign step 2" as designed in `docs/BUILD_PLAN.md`, then write the implementation
plan in `docs/plans/2026-12-17-report-structure.md`.
