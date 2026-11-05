# Editorial redesign

Nov 4, 2026 · Post-launch UI pass · Direction A ("Editorial") chosen in
conversation from six mockups (A–C, D–F); this file is the record. Builds on
`2026-11-04-categories-design.md`, which it restyles and depends on.

## Why

The site works but looks like a default Streamlit app. The audience
(strategists and investors who cover a tech domain) should feel pulled in the
moment they land: the big idea convincing on sight, the design itself
enticing enough to make them search and click. The idea is a lens: what people
*say* about a technology (Hacker News; maybe Google Trends later) against what
people *build* (GitHub), and especially whether a sub-approach inside a domain
is gaining or losing steam with builders compared with the chatter.

The method is **progressive disclosure**: show one striking thing first, then
reveal depth only as the visitor engages.

## Goals, non-goals, anti-goals

- **Goals:** an editorial landing view that proves the idea before asking
  anything; the name at top left; a large, attention-grabbing tagline; a warm
  off-white light mode; a matching dark mode; results that unfold in order of
  importance; the category browser in the same style.
- **Non-goals:** leaving Streamlit (a custom front end is a much bigger
  project, for after the idea proves itself); a third data source (but the
  layout must not hard-wire "talk" to Hacker News, so Google Trends could join);
  animation beyond small hover and focus effects; a page crawlers can read
  (separate landing-page work).
- **Anti-goals:** a page that looks good but is slower than today; a story card
  whose numbers disagree with what clicking it shows; text that fails contrast in
  either mode; anything that breaks at phone width (390 px) or scrolls sideways.

## Constraints

- Streamlit 1.65, restyled with injected CSS plus `.streamlit/config.toml`
  fonts. Its config has one theme (no separate light and dark themes), and
  setting colors there turns off automatic dark mode. So the app keeps
  Streamlit's built-in light and dark and adds its own CSS per mode.
- Visitors keep their device's light or dark setting (decided Nov 4: "keep the
  Streamlit default for usability").
- A new search takes about 14 s on the server; anything on the landing view
  must load from prebuilt data, instantly.

## The look

| Element | Decision |
| --- | --- |
| Headline type | Fraunces (editorial serif, open license), heavy weight, tight letter spacing |
| Body and UI type | Inter |
| Light mode | Warm off-white page `#FAF9F6`, white cards, near-black ink `#1D1D1B`, muted `#6B6A66`, hairlines `#E3E1DA` |
| Dark mode | Same layout on a deep warm charcoal; colors re-chosen for dark (not inverted) and checked for contrast |
| Talk and building | The existing orange `#EB6834` and blue `#2A78D6`, used for words as well as lines ("*talking about*", "*building*") |
| Brand | Two overlapping circles (orange and blue) plus "Buzz vs. Build" wordmark, top left of the top bar (`st.logo`) |
| Shapes | Rounded cards (12–16 px radius), thin borders, soft shadows only on raised cards |

## Landing view (before any search)

```
[●● Buzz vs. Build]  Search  Our data

  Hype is loud.                         ┌ THIS YEAR'S SHARPEST SPLIT ─────┐
  Code is honest.                       │ Vibe coding                     │
                                        │ (real 24-month chart)           │
  Hacker News shows what the tech       │ −42% talk   +224% building      │
  world is talking about. GitHub shows  │ The hype cooled while developers│
  what it's actually building.          │ kept building. See why →        │
                                        └─────────────────────────────────┘
  [🔍 Search any technology ......] [Past 5 years ▾]

  BROWSE  (Agentic AI) (AI Models) (AI infrastructure) (Cloud & DevOps) ...

  ┌ MCP ──────────────┐ ┌ Stablecoins ──────┐ ┌ Zig ───────────────┐
  │ −25% talk · +89%  │ │ −47% · +141%      │ │ +57% · −31%        │
  └───────────────────┘ └───────────────────┘ └────────────────────┘
```

- **Tagline:** large serif, two lines. Proposed copy "Hype is loud. Code is
  honest." (Claude's proposal; final copy is the user's call, see open items).
- **Explainer line:** one sentence, with *talking about* in orange and
  *building* in blue.
- **Search row:** the search box (large, white, rounded), ✦ Suggest terms when
  available, and the time-range dropdown beside it (not in the top bar:
  Streamlit can't easily put controls in its header).
- **Story card ("This year's sharpest split"):** the topic with the biggest gap
  between its talk and building momentum, relative to typical, among topics with
  enough data. Shows its real 24-month lines, both 12-month changes, and one
  plain sentence. Clicking it runs that topic's search.
- **Category chips:** the nine categories (names per the categories design).
  Choosing one replaces the gap cards with that category's ranked table (rows
  outlined on hover).
- **Gap cards:** the next three biggest gaps, preferring different categories
  from each other and from the story card. They replace today's Try chips and do
  the same job (one-click examples that load fast).
- The story card, gap cards, and tables all come from the categories build file
  (`data/category_topics.parquet`), so they load instantly and update with each
  data rebuild. If the file is missing or stale, the landing view falls back to
  the tagline, search row, and today's Try chips.

## After a search (progressive disclosure)

- The hero steps aside: the tagline and story card collapse into a slim header
  with the search row, and the result takes the page.
- Order, most important first: the verdict line and the buzz-vs-code chart
  (side by side on wide screens), then the three tiles, then the ratio and
  volume charts, then "What matched". The CSV button and the automated toggle
  stay under the chart.
- "How this works" and the method notes stay folded until opened.
- Clearing the search box (or a "← Back" link in the slim header) brings the
  landing view back.

## Restyling what exists

- **Tiles, cards, verdict:** white cards with hairline borders, Fraunces for big
  numbers, Inter for labels.
- **Plotly charts:** transparent backgrounds, Inter axis text in the muted
  color, hairline gridlines, the same orange and blue; colors switch with the
  mode. Charts stay locked (no zoom or drag).
- **Our data tab:** Fraunces headings, readable line length, same palette.
- **Phone:** one column; the story card moves under the search row; the
  tagline scales down but stays the largest element.

## Settled during review (Claude's calls, not discussed)

1. **Which topic is the story:** the largest difference between its talk and
   building percentiles among the 87 typical topics, among topics with a label
   (not Thin data or New); ties go to more stories.
2. **Clicking a story, gap card, or category row picks a range that fits the
   topic**, not the dropdown's current range. **This changes call 5 in the
   categories design.** Reason: vibe coding over the default 5 years starts
   from zero and shows absurd tiles, contradicting the card that was clicked.
   The build file stores, per topic, the longest preset whose first 3 months
   have enough matches on both sides; the dropdown shows that preset, and the
   visitor can change it.
3. **Dark mode method:** decided by a short spike in the build: CSS keyed to
   the device setting (`prefers-color-scheme`) versus Streamlit's reported theme
   (`st.context.theme`, unreliable on first load). Visitors who override the
   theme in Streamlit's menu may see a mismatch until a fix is chosen.
4. **Fonts are served with the app** (self-hosted files under the open font
   licenses) rather than loaded from Google, so visitors' browsers don't contact
   Google.
5. **The Try chips stay as a fallback** only (no categories file).

## Left to the builder

Exact CSS selectors, spacing scale, the card sentence wording rules, the slim
header's exact look, chart margins, and file layout (a small `app/style.py` for
CSS and an `app/landing.py` for the landing view are suggested).

## Open items for the user

- Final tagline copy.
