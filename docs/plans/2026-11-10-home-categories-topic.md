# Home, Categories, and topic page: implementation plan

> For agentic workers: executed natively (superpowers:executing-plans). Steps are
> RED → GREEN; run the named tests, then the whole suite, before each commit.

**Goal:** split the landing page into a chart-free Home tab, a Categories tab
(grid, then tables), and a hidden topic page whose address carries the search.

**Architecture:** three `st.Page` callables in `app/streamlit_app.py` (Home,
Categories, a hidden Topic page) plus Our data. Pure helpers live in
`core/browse.py` (tiles, sorting) and `app/view.py` (address ⇄ range, titles,
back lines); HTML builders in `app/landing.py`. Every way into a result (Home
bar, ✦ panel, table row, pop-up edit) sets one navigation request in session
state; the page body turns it into `st.switch_page(TOPIC, query_params=...)`.
The topic page applies its address to session state when the address changed
since it last wrote it, and writes the address back after the widgets run.

**Tech stack:** Streamlit 1.65 (`st.Page(visibility="hidden")`,
`st.switch_page(query_params=)`, `st.page_link(query_params=)`, `st.popover`,
`st.segmented_control`), pytest with `AppTest`.

**Spec:** `docs/specs/2026-11-10-home-categories-topic-design.md`

## Global constraints

- User text reaches DuckDB only as query parameters (unchanged search code).
- Everything shown through `st.html` is escaped; repo names in Markdown go
  through `view.escape_markdown`.
- No new packages. No BigQuery. No paid calls in tests (assist and overview are
  faked, as today).
- Phones: the layout works at 375 px; the two bar buttons sit under the box.

## Review focus

1. A shared address opens the same terms and dates (custom ranges included).
2. Browser reruns on the topic page (toggle, range change) don't re-log or reset
   the search.
3. A malformed address (`range=zz`, `start=2020-13`, `cat=Nope`, no `q`) never
   crashes; it falls back to the defaults or the grid.
4. The ✦ panel never makes a paid call nobody clicked for after a page switch.
5. No faded leftovers: Home, Categories, and the topic page never share a page.

---

### Task 1: Category tiles and sorting (`core/browse.py`)

- Produces: `category_tiles(browse) -> list[CategoryTile]` with
  `CategoryTile(category: str, topics: int, gap: TopicRow | None)` in file order;
  `gap` is the labeled, non-quiet row with the largest `gap_size(talk, build)`.
  `SORTS = ("Biggest movers", "Talk", "Building", "Stories")`;
  `sort_rows(rows, how) -> list[TopicRow]` (Biggest movers = `table()` order;
  Talk/Building = change high to low, quiet or missing last; Stories = 12-month
  stories high to low). `all_topics(browse)` = every row in Biggest movers order.
- Tests (`tests/test_browse.py`): `test_category_tiles_pick_the_biggest_gap_per_category`
  (quiet and Thin data rows never picked; counts right; category order kept),
  `test_category_with_no_labeled_rows_has_no_gap`, `test_sort_rows_orders`
  (each of the four), `test_all_topics_spans_categories`.
- Commit: "Add category tiles and table sorting".

### Task 2: Address and header helpers (`app/view.py`)

- Produces: `RANGE_SLUGS` (preset → `1y 2y 3y 5y 10y all`);
  `range_params(start, end) -> dict` (`{"range": slug}` when the dates equal a
  preset, else `{"start": "YYYY-MM", "end": "YYYY-MM"}`);
  `range_from_params(params, first, last) -> tuple[str, date, date]` (preset name,
  start, end; anything malformed or out of the data window → Past 5 years);
  `preset_for(start, end, first, last) -> str`;
  `topic_title(query_text, labels: dict[Query, str]) -> str`;
  `back_line(source: str | None, cat: str | None) -> list[tuple[str, str | None]]`
  (label, category or None per link).
- Tests (`tests/test_view.py`): round trips for every preset and a custom range;
  malformed inputs; titles (category label, first term, unparsable text);
  back lines for home, category, all, and none.
- Commit: "Add address, title, and back-line helpers".

### Task 3: Tile and table HTML (`app/landing.py`)

- Produces: `tagline_html()`, `category_tile_html(tile)`, `all_topics_tile_html(n)`,
  `table_head_html(category)`, `row_html(row, show_category=False)` (adds the
  two-year sparkline image; Quiet stays), `table_note_html(...)`. Remove
  `show_story`, `show_gap_cards`, `show_category_chips`; `view.story_sentence`
  goes too if nothing else uses it.
- Tests (`tests/test_view.py` or a new `tests/test_landing.py`): tile shows name,
  count, sparkline, biggest gap with escaped label; no-gap tile; row has the
  sparkline and Quiet; all-topics row shows its category; everything escaped.
- Commit: "Build the category tile and table HTML".

### Task 4: The three pages (`app/streamlit_app.py`, `app/style.py`)

- Navigation: Home (default), Categories (`categories`), Our data, Topic
  (`topic`, hidden).
- Home: tagline, bar (`home_terms` input, Compare, ✦ Suggest), helper line,
  ✦ panel, browse link; `?q=` forwards to Topic.
- Categories: grid (13 tiles + all-topics tile, whole tile clickable), table with
  "← All categories" and the Sort control, rows open Topic.
- Topic: address → state, back line, title + "?" pop-up, terms pop-up (`edit_terms`
  input, Compare, ✦ Suggest), range picker, ✦ panel, result; state → address.
- Style: Home hero and bar, tiles, table sparkline column, topic header; drop the
  story and gap card styles.
- Tests (`tests/test_app.py`): rewrite the landing, chip, back-button, and slot
  tests for the new pages; keep every result-page test passing through Home's
  input. New: Home has no charts, no time range, and no category chips;
  Compare and Enter open Topic with `q` and `from=home`; `?q=` on Home forwards;
  grid tile click shows its table; all-topics tile shows every topic; sort works;
  row click opens Topic with the best range and logs `category`; Topic header
  shows the back line and title; editing the terms re-searches and updates `q`;
  range change updates the address; a custom range round-trips; malformed
  addresses fall back; a no-`q` Topic shows the pointer line.
- Commit(s): "Split the site into Home, Categories, and a topic page", then style.

### Task 5: Check, document, deploy

- Run the app locally; headless-Chrome screenshots of Home, the grid, a table,
  and a topic page on a computer and a phone, in dark and light.
- Update `CLAUDE.md` (status, data map unchanged), `docs/BUILD_PLAN.md`, and the
  page names in `docs/DEPLOY.md` if any.
- Whole-branch self-review against this plan's Review focus.
- Deploy (code only), open the site to warm it, check the log for `Warmed`, and
  load `/topic?q=...` and `/categories` on the live site.
