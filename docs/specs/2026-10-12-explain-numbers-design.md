# Explain the numbers design

Oct 12, 2026 · Week 3 (added Oct 8 after the prototype review) · Approved in
conversation; this file is the record.

The user's third note on the prototype: investors and managers need to see
how "change in share" is calculated to know what to do with it. This change
gives every number its "from what", replaces the internal term
"signal-to-code" with plain language, adds a collapsed "How this works"
panel, and makes two fixes to the verdict that came out of its review.

**Done when:** someone can read a tile and say in their own words what the
number means without asking. The Week 3 three-person test checks this.

## Tiles

| Tile | Value | Caption |
| --- | --- | --- |
| Hacker News growth | `+107%` (unchanged format) | Share of all HN stories: {start} → {end} (3-month average, {first month} – {last month}) |
| GitHub growth | `−13%` | Share of all GitHub pushes: {start} → {end} (3-month average, {first month} – {last month}) |
| **Talk vs. building** (was "Signal-to-code") | `2.38×` (unchanged format) | ratio ≥ 1: "Talk grew {r}× as fast as building"; ratio < 1: "Building grew {1/r}× as fast as talk". When the market is available, add " · Typical topic, same dates: {t}×" |

- `{start}` and `{end}` are the first and last months' `hn_avg` (or `gh_avg`),
  formatted by `format_share`.
- When either growth value is `None`, its caption still shows the shares,
  e.g. "0% → 0.12%".
- When the ratio is `None`, the third caption reads "Needs talk and building
  at the start of the range." The notes already explain why.
- Ratios in captions use two decimals ("2.38×", "1.67×").
- The typical value uses two decimals ("1.49×").

**`format_share(x)`** formats a fraction as a percent:
- 0 shows as `0%`.
- At least 10% shows a whole number (`15%`).
- From 1% up to 10% shows one decimal (`1.0%`, `1.5%`).
- Below 1% shows 2 significant digits, never scientific notation (`0.51%`,
  `0.087%`, `0.0041%`).

**Typical topic** (`core/verdict.py`, `typical_ratio(result, reference) -> float | None`):
- It's the median, across reference terms usable at `(result.start,
  result.end)`, of their ratio. This uses the same usability rule and the
  same toggle mode as the verdict, and leaves out the topic's own term.
- It's `None` when the reference is `None` or fewer than 20 terms are
  usable.
- For the default range it's 1.49 (47 terms, Oct 12).

## Chart caption

Under the chart: "Both lines start at 100. A line at 150 means that share is
50% higher than at the start."

## "How this works" panel

A Streamlit expander labeled "How this works", collapsed, directly under the
month slider and shown before any search. Its text is
`view.about_text(market_terms)`, where `market_terms` is
`len(REFERENCE_TERMS)` (87). Sections, in order:

1. **The question.** Is the buzz backed by building? *Talk* is Hacker News
   stories whose titles match your search. *Building* is pushes to GitHub
   repos whose names match (owner/project).
2. **What a match means.** Whole words, in HN titles and GitHub repo names
   only (not code or descriptions). Commas mean OR; a leading minus leaves a
   word out; spaces, hyphens, and underscores count as the same.
3. **Why shares, not counts.** Both sites grew a lot, so raw counts mostly
   show that growth. A share is the topic's stories (or pushes) divided by all
   stories (or pushes) that month, averaged over 3 months. Growth is how much
   that share changed from the first month to the last.
4. **Talk vs. building.** (1 + talk growth) ÷ (1 + building growth). It's
   often above 1, because GitHub keeps filling with repos whose names mention
   no technology, so compare it with the typical topic for the same dates
   (shown on the tile), not with 1.
5. **The verdict.** Your topic is compared with up to {market_terms} everyday
   tech topics (those with enough data for your dates), from every start month
   that leaves at least 3 years to the end. The tile looks at one start month;
   the verdict looks at all of them, so a tile can look unusual while the
   verdict reads typical. A talk-ahead or building-ahead verdict is shown only
   when your topic is more extreme than 9 in 10 of them.

   (Revised Oct 12 after the final review. The typical ratio is 1.49 from
   Jan 2020 but 0.93 from Jan 2015, so the panel no longer names a fixed
   value. A tile can differ from the verdict, e.g. Rust: 2.38× against a
   typical 1.49× while the verdict reads typical.)
6. **What's left out.** Bot accounts, and automated repos (scripts that push
   thousands of times a month) unless you switch them on.
7. **Blind spots.** Hacker News leans toward software and startups. Much
   industrial work happens off GitHub. Mature tools rarely appear in new repo
   names. Projects named without your term are missed. Data covers Jan 2015 –
   May 2026.
8. **Sources.** Hacker News (Algolia API) and GH Archive (via Google
   BigQuery).

Each section is a bold lead-in followed by plain sentences. The panel has no
user text, so it needs no escaping.

## Verdict fixes (from the verdict review)

- **No self-ranking.** A reference term is left out of the market, the
  typical value, and the ranking when `parse_query(term) == result.query`.
  The reviewer measured the effect: Linux reads 96% instead of 94%, and
  Blockchain with the toggle on crosses the line (0.917 instead of 0.898).
- **Accurate caveat.** `Verdict.market_terms` is renamed `compared`. It's the
  number of reference effects the topic was ranked against, after leaving out
  its own term. The caveat reads "Past activity compared with {compared}
  everyday tech topics; …". For non-verdict kinds `compared` is 0 and isn't
  shown.

## Testing

- `tests/test_view.py`:
  - `format_share` at each band and at 0.
  - Both growth captions, including a `None` growth.
  - The talk-vs-building caption in both directions, with and without the
    typical value, and with a `None` ratio.
  - The renamed label.
  - `about_text` contains each section's lead-in and the market size.
  - The caveat uses `compared`.
- `tests/test_verdict.py`:
  - A reference term equal to the topic's query is left out of the market,
    the ranks, and `typical_ratio`.
  - `compared` counts the effects ranked.
  - `typical_ratio` returns the median, or `None` without a reference or
    with fewer than 20 usable terms.
  - It follows the toggle.
- `tests/test_app.py`: the page shows a "How this works" expander before a
  search, and the chart caption after a search.
- Real data:
  - Rerun the verdicts for the 13 known topics (Linux should read about 96%).
  - Check the tiles for Rust, Kubernetes, and a niche taxonomy.
  - Try the page.

## Out of scope

Try chips, raw-volume bars, the signal-to-code-over-time chart (Week 3 list),
shareable URLs, and the deferred verdict minors not listed above.
