# Home, Categories, and the topic page: design

Nov 10, 2026 · Approved in chat after three mockup rounds (scratchpad files
`home-tab-options-v2.html` option A, `categories-and-result.html`, and the
"current grid" frame of `categories-grid-v2.html`).

## Why

The landing page did three jobs at once: pitch the site, browse categories, and
show charts. After a search, the full search row and all 13 category chips stayed
above the result as noise. The redesign gives each job its own page:

- **Home** asks: one headline, one search bar, no charts.
- **Categories** browses: a tile per category, then its table.
- **The topic page** answers: today's result page with a compact header. It is
  not in the tab bar, and its web address carries the search, so links can be
  shared and bookmarked (useful for investors and the demo).

## Goals and non-goals

- Goal: one clear call to action on the first screen (type into the box).
- Goal: no charts until someone searches or opens Categories.
- Goal: shareable result links, such as `buzzvsbuild.com/topic?q=vue&range=5y`.
- Non-goal: changing the result page below its header (chart, overview, tiles,
  secondary charts, what matched all stay as they are).
- Non-goal: speeding up new searches (still about 15 s on the server).
- Anti-goal: anything that makes a shared link open on different numbers than the
  sender saw.

## Navigation

Tabs at the top: **Home** (default, `/`), **Categories** (`/categories`), **Our
data** (`/our-data`, unchanged). The topic page (`/topic`) is hidden from the tab
bar; Home and Categories send people there.

## Home

- The serif tagline "Hype is noise. / Code is signal." and the line "Hacker News
  shows what the tech world is talking about. GitHub shows what it's actually
  building." (talk and building in their colors), centered.
- One bar: the search box, then **Compare**, then **✦ Suggest terms** directly to
  its right (Suggest only when an API key is set, as today). Pressing Enter or
  Compare opens the topic page. On phones the two buttons sit under the box.
- Under the bar: "Commas mean OR · a minus leaves a word out."
- The ✦ suggestion panel opens under the bar, as today; "Search with these terms"
  opens the topic page.
- At the bottom: "Or browse 168 topics in 13 categories →" (counts from the
  category file; "Browse categories →" without one), linking to Categories.
- No Try row, no eyebrow label, no time range, no story or gap cards.
- An old-style link with `?q=` on Home forwards to the topic page with the same
  search.

## Categories

**The grid** (no `cat` in the address): the title "Categories", a note (168 topics
in 13 categories; change in share over 12 months, Mar–May 2026 vs a year earlier;
lines are talk and building over two years), then one tile per category:

- the category name and its topic count;
- a sparkline of its biggest-gap topic, each line scaled to its own peak (today's
  sparkline drawing);
- "Biggest gap: {topic} {talk change} {building change}" in the talk and building
  colors.

The biggest-gap topic is the labeled, non-quiet topic with the largest
talk-vs-building gap (the same measure as today's story card); a category with
none shows no gap line. After the 13 tiles comes a 14th: **"Browse all 168 topics
→"**, "One table, sortable by talk, building, or stories."

**A category's table** (`?cat=<name>`): "← All categories", the category name, the
note with the typical topic's changes (as today), then today's table rows with a
small two-year sparkline added. **All topics** (`?cat=all`) is the same table over
every topic, with each topic's category shown under its name. Both tables have a
"Sort by" control: Biggest movers (today's order, the default), Talk, Building,
Stories. Clicking a row opens its topic page over the topic's best time range.

## The topic page

Header, replacing today's back button, search row, and category chips:

- A back line: "← Home" (from Home or a shared link), "← Categories ›
  {category}" (from a category's table), or "← Categories › All topics".
- The topic name in large serif: the category topic's label when the search
  matches one exactly, otherwise the first search term capitalized. A "?" beside
  it opens How this works.
- On the right: the search terms as a chip with ✎, which opens a pop-up holding
  the same bar as Home (filled in, with Compare and ✦ Suggest terms), and the
  time-range dropdown with its months underneath (Custom… keeps its dialog).
- Everything below is today's result page, unchanged.

**The address** carries the search: `q` (the terms), `range` (`1y`, `2y`, `3y`,
`5y`, `10y`, `all`) or, for a custom range, `start` and `end` (`YYYY-MM`), plus
`from` (`home`, `category`, `all`) and `cat` for the back line. Changing the terms
or the range updates the address. Opening an address applies it, so a shared link
shows the same search and dates as the sender's.

**Search log sources:** `typed` (Home or the pop-up), `assist` (✦ terms),
`category` (a category's table), `all_topics` (the all-topics table), `link` (an
address opened directly).

## Calls made for the builder (not discussed in the mockups)

1. **Time range for searches from Home:** a search that matches a category topic
   opens on that topic's best range (as a click from Categories would); any other
   search keeps the range the visitor last used this visit (Past 5 years at
   first).
2. **Sorting** applies to both tables, so they behave the same way.
3. **A topic address with no `q`** shows a short line pointing to Home and
   Categories.
4. **The story card and gap cards are retired**; the warm-up still pre-runs the
   Try chips and the featured topics.

## Left to the builder

Exact spacing and type sizes (follow the mockups), the CSS hooks, and how page
state is wired, provided the tests below pass and the address stays the source of
truth for the topic page.
