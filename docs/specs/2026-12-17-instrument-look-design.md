# The instrument look (redesign step 1 of 2)

Dec 17, 2026 · @Nicholas Gow · Status: approved Dec 17

Mockup: `docs/specs/assets/2026-12-17-redesign-directions.html` (open it in a browser and
use tab **F · A + report**, light and dark). This step builds F's *look*. F's report
*structure* is step 2, designed separately.

## Why

The live site reads as "Claude made this." That undercuts the work behind it. The data pipeline, the cleansing, and the charts are
what set Buzz vs. Build apart, so the site should look like a precise measuring tool
built around that data, not a generic AI landing page.

The parts that give it away today:

| Today | Why it reads as Claude-made |
| --- | --- |
| Fraunces headlines + Inter text | The most common font pairing in Claude-built sites |
| Cream page (#FFFFF9), warm charcoal dark mode (#1A1917) | Claude's default "editorial" palette |
| Centered serif hero, grey line under it, rounded search pill | The default AI landing layout |
| "Hype is noise. Code is signal." and "Hacker News shows… GitHub shows…" | Two parallel sentences, a classic AI copy pattern |
| 14px rounded cards with thin borders and soft shadows | The default card style |
| ✦ Suggest terms | The stock "AI feature" sparkle |

## Goals

- Replace every item in the table above across Home, Categories, the topic page, Our
  data, and the pop-ups, in **light and dark** mode.
- Make the site look like a bench instrument: a faint graph-paper page, square ruled
  panels, wide headlines, and monospaced numbers and labels.
- Keep what works: the amber (talk) and indigo (building) pair, the noise and signal
  waves, every chart and number, the page structure, and the Light/Dark menu behavior.

## Non-goals (step 2 or later)

- Findings on Home, a Key takeaways box, a contents rail, numbered exhibits, callouts on
  charts, and chart titles that state the finding. These are step 2 and need new rules
  tested on real data.
- A segmented 1Y / 2Y / 5Y range control (the mockup shows one; the current dropdown stays,
  restyled).
- Any change to data, search, metrics, the AI assist, or the page structure.
- Replacing Streamlit's own header, ⋮ menu, or loading spinner (they can be recolored, not
  replaced).

## Anti-goals (a failure even if it works)

- Any old tell coming back: a serif display font, cream or warm-charcoal pages, rounded
  cards, a centered serif hero, ✦, or parallel two-sentence copy.
- Any text color under 4.5:1 contrast, or chart marks under 3:1, in either mode.
- Losing the colorblind-safe amber and indigo pair (Dec 3).
- A slower page: new fonts must stay self-hosted and few (two families).

## Approaches considered

**The direction.** Six mockups (Dec 17): A bench instrument, B oscilloscope, C Swiss
grid, D research report (a16z-style), E investor letter (Social Capital-style), and F,
which is A's look with a report's structure. The owner picked **F** and asked for both
light and dark. B was too themed and moved the waves off the page edges. C was the least
tied to noise and signal. D sat too close to a16z's own style. E's warm grey drifted back
toward cream. F builds on A, the owner's favorite, and adds the report structure that
makes analysis persuasive. The redesign is split into two steps:

1. **The look** (this document): mostly CSS and chart styling, no new logic.
2. **The report structure**: takeaways, Home findings, exhibits, and callouts, plus the
   rules that write the sentences. It gets its own design.

**How to build the look.**

| Option | Trade-off | Verdict |
| --- | --- | --- |
| Restyle through `app/style.py` (CSS) and the Plotly layouts | Works within Streamlit; Streamlit's header and ⋮ menu remain | **Chosen** |
| Streamlit's `[theme]` in `config.toml` | Any theme setting turns off automatic dark mode (checked Nov 5) | Rejected |
| A custom front end instead of Streamlit | Full control, but weeks of work and a rewrite of the app | Rejected |

## The design

### Fonts

- **Archivo** (variable, width and weight axes) for headlines, titles, and body text.
  Headlines use a wide cut (`font-variation-settings: "wdth" 112–122`) at weight 700–800;
  body text uses the normal width (`"wdth" 100`).
- **IBM Plex Mono** (400, 500, 600) for every number, label, chip, button, nav item, axis
  tick, and caption-sized note.
- Both are SIL Open Font License fonts, self-hosted in `app/static/fonts/` with their
  license files, like today. Fraunces and Inter are removed. `PLOT_FONT` becomes IBM Plex
  Mono, so the charts use it too.
- Downloading the font files needs the owner's OK at build time (CLAUDE.md rule 5).

### Colors

Same keys as today's `LIGHT` and `DARK` in `app/style.py`, new values, plus `rule` (strong
panel borders) and `grid` (graph-paper lines).

| Key | Light | Dark | Use |
| --- | --- | --- | --- |
| page | #EEF0EF | #111416 | Page background (cool, not cream or warm charcoal) |
| card | #FFFFFF | #171B1E | Panels |
| ink | #121417 | #E6EAEC | Text, strong rules, primary buttons |
| muted | #59606A | #9AA3AA | Secondary text |
| line | #DCE0E1 | #252B2F | Dividers inside panels |
| rule | #121417 | #3A4247 | Panel borders |
| grid | rgba(18,20,23,.045) | rgba(230,235,238,.035) | Graph-paper lines |
| talk | #D37E01 | #D37E01 | Talk line (unchanged) |
| build | #6263E4 | #7575E9 | Building line (unchanged) |
| talk_text | #9A5A00 | #D37E01 | Talk words |
| build_text | #4943C1 | #7D7EF3 | Building words (unchanged) |
| chip | #E4E7E8 | #1F2427 | Chips, bar tracks |

Light `card` stays white (#FFFFFF, the mockup used #F8F9F8): the amber talk line is only
2.95:1 on #F8F9F8, under the 3:1 needed for chart marks, and 3.1:1 on white. Light `talk_text` darkens from #A86302 to #9A5A00, because #A86302 falls just under 4.5:1
on the new page (about 4.1:1). `tests/test_style.py` must check every text color against
both `page` and `card` in both modes; if a value above fails, the builder adjusts that
shade minimally and notes it here.

Charts, sparklines, and the logo keep using LIGHT's line colors in both modes (an `<img>`
and Plotly can't read CSS), as today.

### The page

- **Graph paper:** the page background gets a 16px grid of `grid`-colored 1px lines
  (two `linear-gradient`s), behind everything, in both modes.
- **Square edges:** border-radius 0 on cards, inputs, buttons, pop-ups, expanders,
  tables, tooltips, and button groups. No box shadows.
- **Ruled panels:** cards have a 1px `rule` border; dividers inside them use `line`.
- **Labels:** small labels (tile names, table headers, the units line, legends) are IBM
  Plex Mono, uppercase, 11px, letter-spacing .04em. This keeps the instrument feel
  without the old Inter labels' wide .08em tracking.
- **Numbers:** tile values and table figures are IBM Plex Mono with tabular figures. Tile
  values are large (about 2.5rem, weight 500).
- **Links:** `build_text`, 1px underline, as today.
- **Buttons:** primary = `ink` fill with `page` text; secondary = transparent with a 1px
  `rule` border. IBM Plex Mono, uppercase, 12–13px.

### Navigation and logo

- The top nav (Home, Categories, Our data) drops its icons and becomes IBM Plex Mono,
  uppercase, 12px. The current page gets a 2px `ink` underline.
- New `app/static/logo.svg`: two small overlapping squares (amber, then indigo) and the
  wordmark "Buzz vs. Build" in Archivo, wide, weight 800. The name stays "Buzz vs.
  Build"; the mockup's "Buzz/Build" was only a mockup label.

### Home

Same contents as today, restyled, in a 720px column that is centered on the page while
its text is left-aligned:

1. A channel line: `CH1 · Talk · Hacker News stories` and `CH2 · Build · GitHub pushes`,
   each with a short line in its color (IBM Plex Mono, uppercase, 11.5px, `muted`).
2. The tagline **"Is anyone actually building it?"** (Archivo, `"wdth" 116`, weight 780,
   about `clamp(2.6rem, 6vw, 4.6rem)`, line-height .94, letter-spacing -.025em).
3. One plain sentence replacing the two parallel lines: "Type a technology. We measure how
   much Hacker News talks about it against how much GitHub builds it, every month since
   2015." (Archivo, 1.15rem, `muted`.)
4. The search bar: one square control with a 2px `ink` border. Inside: the text box,
   **Suggest terms** (no ✦; secondary), and the submit button relabeled from Compare to
   **Measure →** (primary). It behaves exactly as today.
5. The help line and the "Or browse 168 topics in 13 categories →" link, restyled.

The waves backdrop is unchanged in behavior. Its colors come from the new palette as
today (`_PALETTE` in `app/style.py`).

### Topic page

Same layout as today (the Dec 11 version), restyled:

- Header: the topic name in Archivo, wide, weight 800. The back line, terms chip, and
  range dropdown become IBM Plex Mono and square.
- Tiles: name as a mono label, value as a large mono number in the side's text color,
  the sentence under it in Archivo.
- **Main chart:** the area between the talk and building lines is shaded in the color of
  whichever side is ahead, at about 16% opacity (one value; Plotly can't tell which mode
  the page is in, and 16% reads on both pages). The 100 baseline becomes a solid 1px line
  in today's `NEUTRAL` grey, which reads in both modes. Axis, tick, and gridline colors
  stay with Streamlit's chart theme, which already follows Light/Dark; only the font
  changes, to IBM Plex Mono. In the building-only view (one line) there is no shading.
- Secondary charts and Repos that stuck: square bars (no rounded tops), mono labels, and
  the typical-topic tick in `ink`.
- Overview card: the title in Archivo instead of the serif.
- What matched: a square expander.

### Categories and Our data

- Category tiles become square ruled panels. The "Browse all" tile keeps a dashed border.
- Tables: rows lose their individual rounded boxes. One ruled panel holds the table, rows
  are separated by `line` hairlines, and the header is a mono label row. Hover highlights
  the row with `card`.
- Sort buttons (button group) become square.
- Our data: typography and colors only; the thin section lines stay.

### Copy changes

- Tagline and Home sentence as above. `landing.TAGLINE` and `tagline_html()` change.
- "✦ Suggest terms" becomes "Suggest terms", and "✦ Suggested for" becomes "Suggested
  for", wherever they appear (button, panel title, docstrings).
- "Compare" (the submit button) becomes "Measure →".
- "Hype is noise. Code is signal." is removed from `app/landing.py` and its tests
  (`tests/test_landing.py`, `tests/test_app.py`). CLAUDE.md's dated history keeps it.
- Tests that check button labels ("Compare", "✦ Suggest terms" in `tests/test_app.py`)
  change with the labels.

### Tests

- `tests/test_style.py`: update the approved colors; check every text color (ink, muted,
  talk_text, build_text) is at least 4.5:1 on `page` and `card` in both modes; keep the
  3:1 check for line colors; check the logo uses the line colors.
- `tests/test_landing.py`: the new tagline and Home sentence.
- A test that the CSS loads Archivo and IBM Plex Mono and no longer mentions Fraunces or
  Inter.
- Run all of `pytest` before committing.

### Checks before calling it done

- Run the app locally and screenshot Home, Categories, a category table, the Kubernetes
  topic page, a building-only topic, and Our data in **light and dark** (Streamlit's
  Settings menu), at desktop width and phone width (375px).
- Compare those screenshots with the F mockup.
- Confirm that no old tell remains (search the CSS and copy for Fraunces, Inter, ✦,
  `border-radius: 14px`, `#FFFFF9`, `#1A1917`, "noise").

## Decided by the owner

- Direction F (Dec 17), built in two steps, look first.
- Light and dark both (Dec 17). The dark version as mocked: cool near-black, faint grid.

## My calls (the owner can override)

- Tagline "Is anyone actually building it?" (recommended Dec 17; not objected to).
- Rename the submit button from Compare to "Measure →".
- Keep the wordmark "Buzz vs. Build" rather than the mockup's "Buzz/Build".
- Light talk text darkened to #9A5A00 for contrast.
- Mono uppercase labels at .04em tracking (instrument labels), not the old .08em.
- Ribbon shading ships in step 1 because it is chart styling, not new logic.
- Charts keep Streamlit's theme for axis and grid colors, so they follow Light/Dark without
  new code; the baseline uses `NEUTRAL`; the ribbon uses one opacity for both modes.
- The logo's wordmark follows the device's light/dark setting, as today's logo does (an
  image can't read Streamlit's menu choice). A visitor who picks a mode in the menu that
  differs from their device sees a wordmark in the other mode's ink. Known limit, unchanged.

## Left to the builder

- Exact CSS selectors (reuse the existing `bvb-` keys and classes).
- Exact font sizes within the ranges above, and spacing.
- Whether to use a static IBM Plex Mono file per weight or a variable build.
- How to draw the ribbon in Plotly (for example, one filled trace per stretch where the
  same side leads).

## After approval

Add "Redesign step 1: the instrument look" and "Redesign step 2: report structure" to the
UI pass list in `docs/BUILD_PLAN.md` (rule 6), then write the implementation plan.
