# Prototype A: the direction-A page, built to compare with the report version

Date: Dec 18, 2026. Status: owner asked for it Dec 18 ("set up a working version of our A
prototype as well, as if we were going to deploy that one instead … test both working
versions on the real data before I decide"). Owner picked "Redesign direction A".

## Why

On Dec 17 the owner chose direction F (A's look plus a report structure). Step 1 (A's look) is
live; step 2 (the report structure) is built on branch `report-structure`. Before deploying it,
the owner wants a working version of plain direction A to compare against on real data, then
deploy one. So this branch must be deployable as-is, not a throwaway.

## What A is (from `docs/specs/assets/2026-12-17-redesign-directions.html`, tab "A · Bench instrument")

A keeps the live instrument look and adds two content ideas from its mockup:
"Real numbers on Home" and "Chart titles state the finding". It has **no** report structure:
no contents rail, no Key takeaways box, no numbered exhibits, no chart callouts.

### Home (mockup A)
- Today's hero, unchanged (tagline, search bar, Measure, Compare two topics, Suggest terms).
- Below it, one ruled strip of **four** findings, each: topic name, then `Talk −42%` and
  `Build +224%` in the side colors (mono). Heading at left, link at right:
  `Findings · May 2026 vs. May 2025` … `168 topics · 13 categories →` (link → /categories?cat=all).
- Picks come from `core.browse.home_findings(browse, limit=4)`, the same guarded picks as the
  report version (not thin, beyond 9 in 10, stable, one per category), so a click always lands
  on a page that supports the numbers. Clicking a finding opens its topic on Past year
  (source `home_finding`), exactly as on the report branch.
- If there are no findings (stale/old category file), the strip is simply not drawn.

### Topic page (mockup A)
Top to bottom:
1. The compact header (back line, topic name, QUERY line, range picker), unchanged.
2. **Four tiles in one ruled row**: Talk (HN share change), Build (GitHub share change),
   Talk vs. building, Repos that stuck. Same tiles and numbers as the report branch (including its
   fixed no-clip tile CSS). Two by two between 641 and 1279px; stacked on phones.
3. **Main chart (2/3) | side column (1/3)**:
   - Chart card: title = the report's `trend_title` (a sentence that states the finding),
     the existing units caption, the shaded chart (no callouts), source line under it.
   - Side column: the **Overview** card (the existing written/AI overview, with More), then
     **Most-discussed stories**: the top 4 matched HN stories (month · points · title linking to
     the story), the same data as the "What matched" list.
   - Building-only pages: the chart and titles follow the existing building-only rules.
4. **Secondary charts, three across**: Repos that stuck (title = `stick_title`), Projects building
   it (existing title), Who's building it (title = `who_title`). Draw only the ones that have data;
   cards share the row equally (two cards = halves, one = full width), never a half-empty row.
5. **Talk vs. typical**, full width under them (kept from the live site; mockup A did not show it;
   hidden on building-only pages and when the reference is stale, as today).
6. The automated-repos switch inside the chart card, the "What matched" expander and How this
   works, as today.

### Phones (< 641px)
Same as live: one column; tiles stack; the side column drops under the chart.

## Reuse, don't fork
Everything that decides a number or a sentence comes from the report branch, unchanged:
year-over-year presets, `core/takeaways.report()` titles, `home_findings`, the category file with
`year_thin/talk_pattern/build_pattern`, and the review fixes. This branch changes only page
layout code (`app/streamlit_app.py`, `app/landing.py`, `app/view.py`, `app/style.py`) and their
tests. Code that only the report layout uses (rail, takeaways box, exhibit labels, callouts,
standfirst) may stay in the codebase but must not be drawn.

## Calls I made (owner can overrule)
- Four Home findings, not three (mockup A shows four); same guarded picks, heading
  "Findings", not mockup A's "Widest gaps" (the picks are not simply the widest gaps).
- No chart callouts (mockup A has none).
- Talk vs. typical kept, full width under the secondary row (mockup A dropped it).
- Projects chart keeps its plain title (no rule exists yet that states its finding safely).

## Not in scope
No new sentence rules, no data rebuilds, no deploy. Deploy follows only if the owner chooses A.
