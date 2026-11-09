# Browse by Category and Editorial Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Nine categories of topics ranked by 12-month talk and building momentum, shown instantly on an editorial landing view (tagline, story card, gap cards, category chips and tables), with the whole site restyled in light and dark.

**Architecture:**
- `core/momentum.py` holds the pure math and labels.
- `pipeline/build_categories.py` runs every topic and the 87 reference topics through `search()` once, locally, and writes `data/category_topics.parquet`, stamped with build IDs.
- `core/browse.py` loads that file, or returns None if it's stale.
- The app gains `app/style.py` (CSS and fonts) and `app/landing.py` (the landing view, chips, and tables). `app/streamlit_app.py` wires them in.

**Tech Stack:** Python 3.12, Streamlit 1.65 (`st.pills`, `st.logo`, `st.html`, static serving), DuckDB 1.5, Plotly 7, pytest 9.

**Specs:** `docs/specs/2026-11-04-categories-design.md`, `docs/specs/2026-11-04-editorial-redesign-design.md` (the redesign's call 2 overrides the categories design's topic-click range).

## Global Constraints

- Momentum window: `end = LAST_MONTH` (May 2026), `then = add_months(end, -12)`. Momentum = `now_avg / then_avg - 1` on the 3-month average shares (`hn_avg`, `gh_avg`) of those two months; `None` when `then_avg == 0`.
- Typical cut-offs come from the 87 `REFERENCE_TERMS`, same window: 20th percentile, median, 80th percentile per side (`statistics.quantiles(values, n=10)` → `q[1]`, `median`, `q[7]`).
- A side is `rising` above its 80th percentile, `fading` below its 20th, `normal` otherwise.
- Evidence: a label needs `stories_12m >= 50` and `repos_12m >= 50` (last 12 months, Jun 2025 – May 2026); otherwise `Thin data`.
- Signal labels, exactly: `New this year`, `Thin data`, `Rising on both`, `Talk rising`, `Building rising`, `Fading on both`, `Talk fading`, `Building fading`, `Typical`.
- Display: momentum as `+224%` / `−42%` (true minus sign `−`); over 999% as `> +999%`; a `None` momentum as `New`.
- Category names, exactly and in order: `Agentic AI`, `AI Models`, `AI infrastructure`, `Cloud & DevOps`, `Data & databases`, `Cyber Security`, `Crypto & fintech`, `Robotics & hardware`, `Languages & runtimes`.
- Tagline, exactly: `Hype is loud.` / `Code is honest.` (two lines).
- Explainer, exactly: `Hacker News shows what the tech world is talking about. GitHub shows what it's actually building.` ("talking about" in orange, "building" in blue).
- Colors (light): page `#FAF9F6`, card `#FFFFFF`, ink `#1D1D1B`, muted `#6B6A66`, line `#E3E1DA`, talk `#EB6834`, build `#2A78D6`. Dark mode gets its own values chosen in Task 5 and checked for contrast (4.5:1 for body text).
- Fonts: Fraunces (headings, big numbers), Inter (everything else), self-hosted under `app/static/fonts/` with their OFL license files; never loaded from Google at runtime.
- The site keeps following the visitor's light or dark setting: no colors in `[theme]` of `config.toml`; dark styles live under `@media (prefers-color-scheme: dark)`.
- All user text reaching the page is escaped; category, topic, and story copy come only from our own constants and data file.
- Search log sources: `category` for a table row click, `featured` for the story card or a gap card.
- Run `python -m pytest -q` before every commit. Commits are short, imperative, one change each, and end with the `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` trailer. Nothing is pushed to GitHub without the user's yes.

## Review Focus

1. **The category file is missing or stale after a data rebuild:** the landing view falls back to the tagline, search row, and Try chips, and the page shows no error. Test in Task 6.
2. **A topic had no talk or building a year ago:** no division by zero; that cell reads `New` and the signal reads `New this year`. Test in Task 1.
3. **Clicking a featured topic while a Custom range is set:** the range switches to the topic's best preset, and the dropdown shows it. Test in Task 6.
4. **Typing a search while a category table is open:** the table hides and the result shows. Choosing a chip clears the search. Test in Task 7.
5. **A category row at 390 px wide:** the row stays one line per topic (no stacked columns), with no sideways scroll. Checked in Task 7's browser step and Task 9.

---

### Task 1: Momentum math and labels

**Files:**
- Create: `core/momentum.py`
- Test: `tests/test_momentum.py`

**Interfaces:**
- Produces:
  - `momentum(then: float, now: float) -> float | None`
  - `@dataclass(frozen=True) class Cuts: low: float; median: float; high: float`
  - `cuts(values: list[float]) -> Cuts`
  - `side_state(value: float | None, c: Cuts) -> str` returning `"rising" | "normal" | "fading" | "new"`
  - `percentile(value: float, typical: list[float]) -> float`, the share of typical values below `value`, from 0 to 1
  - `signal(talk_state: str, build_state: str, thin: bool) -> str`, one of the Global Constraints labels
  - `split(talk_pct: float, build_pct: float) -> float`, equal to `abs(talk_pct - build_pct)`; it ranks story and gap cards
  - `strength(talk_pct: float, build_pct: float) -> float`, equal to `max(abs(talk_pct - .5), abs(build_pct - .5))`; it sorts table rows

- [ ] **Step 1: Write the failing tests**

```python
def test_momentum_is_change_in_share_and_none_when_new():
    assert momentum(0.002, 0.003) == pytest.approx(0.5)
    assert momentum(0.0, 0.003) is None

def test_cuts_are_the_20th_median_and_80th_percentiles():
    c = cuts([float(v) for v in range(1, 11)])
    assert (c.low, c.median, c.high) == (pytest.approx(2.2), 5.5, pytest.approx(8.8))

def test_side_state_against_the_cuts():
    c = Cuts(-0.4, -0.2, 0.2)
    assert [side_state(v, c) for v in (0.5, 0.0, -0.6, None)] == ["rising", "normal", "fading", "new"]

def test_signal_labels():
    assert signal("new", "rising", False) == "New this year"
    assert signal("rising", "rising", True) == "Thin data"
    assert signal("rising", "rising", False) == "Rising on both"
    assert signal("rising", "fading", False) == "Talk rising"
    assert signal("fading", "rising", False) == "Building rising"
    assert signal("normal", "rising", False) == "Building rising"
    assert signal("fading", "fading", False) == "Fading on both"
    assert signal("fading", "normal", False) == "Talk fading"
    assert signal("normal", "fading", False) == "Building fading"
    assert signal("normal", "normal", False) == "Typical"

def test_percentile_split_and_strength():
    typical = [-0.5, -0.2, 0.0, 0.3]
    assert percentile(0.1, typical) == 0.75
    assert split(0.2, 1.0) == pytest.approx(0.8)
    assert strength(0.2, 1.0) == pytest.approx(0.5)
```

- [ ] **Step 2: Run `python -m pytest tests/test_momentum.py -q`.** Expected: FAIL (`No module named 'core.momentum'`).
- [ ] **Step 3: Implement the interfaces in `core/momentum.py`.** Each function gets a one-line docstring. Precedence in `signal`: `New this year` (either side `"new"`), then `Thin data`, then the combinations.
- [ ] **Step 4: Run the tests.** Expected: PASS.
- [ ] **Step 5: Commit:** `Add 12-month momentum math and signal labels`

### Task 2: Topic counts for a whole query

**Files:**
- Modify: `core/search.py` (next to `term_counts`)
- Test: `tests/test_search.py`

**Interfaces:**
- Produces: `topic_counts(con, text: str, start: date, end: date) -> tuple[int, int]`, the HN stories and distinct non-automated repos with pushes matching the whole query (includes minus excludes), over `start..end`

- [ ] **Step 1: Write the failing test** `test_topic_counts_matches_the_whole_query`. It uses the existing sample fixtures in `tests/test_search.py`, and asserts that `topic_counts(con, "ros", JAN, JUN)` equals the stories and repos `search()` reports for the same range. Add one exclude case: `"ros, -tools"` drops `acme/ros_tools`.
- [ ] **Step 2: Run it.** Expected: FAIL (`cannot import name 'topic_counts'`).
- [ ] **Step 3: Implement it** with `parse_query(text)` and parameters only (`$inc`, `$exc`), mirroring `term_counts`'s SQL shape. The exclude filter applies only when `exclude_pattern` is not None.
- [ ] **Step 4: Run `python -m pytest -q`.** Expected: all PASS.
- [ ] **Step 5: Commit:** `Add topic_counts for a whole query`

### Task 3: Category list, data build, and loader

**Files:**
- Create: `pipeline/categories.py`, `pipeline/build_categories.py`, `core/browse.py`
- Test: `tests/test_browse.py`

**Interfaces:**
- Consumes: Task 1 (all), Task 2 `topic_counts`, `search`, `REFERENCE_TERMS`, `RANGE_PRESETS` and `preset_range` from `app/view.py`, `evidence_reasons` from `core/verdict.py`
- Produces:
  - `pipeline/categories.py`: `CATEGORIES: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]`, one `(category name, ((label, terms), ...))` pair per category, with the exact topics and terms from the categories design table
  - `core/browse.py`:
    - `CATEGORY_FILE = "category_topics.parquet"`
    - `@dataclass(frozen=True) class TopicRow`, with fields `category`, `label`, `terms`, `talk`, `build` (`float | None` momentum), `talk_pct`, `build_pct` (`float`), `stories_12m`, `repos_12m` (`int`), `signal` (`str`), `best_preset` (`str`), `talk_series`, `build_series` (`tuple[float, ...]`, 24 monthly 3-month-average shares)
    - `@dataclass(frozen=True) class Browse: rows: tuple[TopicRow, ...]; talk: Cuts; build: Cuts`
    - `load_browse(con, data_dir: Path) -> Browse | None`, returning None when the file is missing, unreadable, or from other builds, the same rule as `load_reference`
    - `browse_stamp(data_dir: Path) -> int | None`
    - `table(browse: Browse, category: str) -> list[TopicRow]`, sorted by `strength` descending, then `New this year` rows, then `Thin data` rows
    - `featured(browse: Browse) -> tuple[TopicRow | None, list[TopicRow]]`, the story row plus up to 3 gap rows
  - `pipeline/build_categories.py`: `build_categories(con, path: Path) -> int` (rows written) and `main()`

- [ ] **Step 1: Write the failing tests** in `tests/test_browse.py`:
  - `test_categories_are_the_approved_nine`, which checks names and order against the Global Constraints, and that every topic has 8 to 12 entries and a non-empty label and terms.
  - `test_build_then_load_round_trip`. It builds from the `tests/test_app.py` sample data with a two-topic `CATEGORIES` monkeypatch and `REFERENCE_TERMS` monkeypatched to `("ros",)`. Then `load_browse` returns rows with labels, signals, and 24-value series.
  - `test_stale_file_is_ignored`: rewriting `hn_stories.parquet` with a new build ID makes `load_browse` return None.
  - `test_table_sorts_by_strength_then_new_then_thin` and `test_featured_prefers_different_categories`, both built from hand-made `TopicRow`s.
- [ ] **Step 2: Run them.** Expected: FAIL (missing modules).
- [ ] **Step 3: Implement `pipeline/categories.py`** with the design's topics: labels as shown there, and terms as the backticked text, or the label lowercased when no terms are given.
- [ ] **Step 4: Implement `build_categories`.** Per topic:
  - One `search(terms, add_months(LAST_MONTH, -23), LAST_MONTH, con)` gives the series, `then = months[-13]`, and `now = months[-1]`.
  - `stories_12m = sum(hn_stories of months[-12:])`.
  - `repos_12m = topic_counts(...)[1]` over the last 12 months.
  - `best_preset` is the first preset, from longest to shortest of `"All (since 2015)"`, `"Past 10 years"`, `"Past 5 years"`, `"Past 3 years"`, `"Past 2 years (chart only)"`, and `"Past year (chart only)"`, whose `search` has both indexes and `evidence_reasons` free of `missing_index`, `thin_hn`, and `thin_repos`; it falls back to `"Past year (chart only)"`.

  The reference topics give the two `Cuts` and the percentile lists. The file stores the cut-offs in `KV_METADATA` alongside `hn_build_id` and `gh_build_id`, as `build_reference` does. Print progress per topic; expect about 10 minutes locally.
- [ ] **Step 5: Implement `core/browse.py`.** `featured` picks the story as the labeled row (not `New this year` or `Thin data`) with the largest `split`, ties going to more `stories_12m`. Gap cards are the next largest splits, skipping categories already shown, then filling from any category until there are 3.
- [ ] **Step 6: Run `python -m pytest -q`.** Expected: all PASS.
- [ ] **Step 7: Commit:** `Build and load the category momentum file`

### Task 4: Real build, threshold check, and match check (user review gate)

**Files:**
- Modify: `pipeline/categories.py` (term fixes only)
- Modify: `docs/DATA_NOTES.md` (append "Category momentum, Nov 2026")

- [ ] **Step 1: Run `python -m pipeline.build_categories`.** Expected: `data/category_topics.parquet: ~90 rows`, no errors.
- [ ] **Step 2: Print each category's table** (label, talk, build, signal, stories, repos, best preset) and count the signals. Expected: neither `Typical` nor any one `rising` label covers more than about 70% of labeled rows. If one does, report the counts before changing the 20/80 cut-offs.
- [ ] **Step 3: Check matches for the ambiguous names** (Cursor, Gemini, Llama, Swift, Spark, Rust, Solana). Print the top 10 HN titles and top 10 repos for each, using `search(...).top_stories` and `.top_repos` over the past year. Refine terms with minus words or narrower phrases where more than about a third of the matches are off-topic, then rebuild.
- [ ] **Step 4: Show the user every table and the chosen story and gap cards.** Wait for their OK before Task 6 uses the data.
- [ ] **Step 5: Record the findings in `docs/DATA_NOTES.md`:** the window, cut-offs, signal counts, and term fixes. Commit: `Tune category terms and record the momentum check`

### Task 5: Theme foundation (fonts, colors, brand, charts)

**Files:**
- Create: `app/style.py`, `app/static/logo.svg`, `app/static/fonts/` (Inter and Fraunces variable `.ttf` files plus `OFL-Inter.txt` and `OFL-Fraunces.txt`, from the `google/fonts` GitHub repo, `ofl/inter` and `ofl/fraunces`; ask the user before downloading)
- Modify: `.streamlit/config.toml`, `app/streamlit_app.py` (`main`, `show_figure`), `Dockerfile` (nothing extra if `app/` is already copied; confirm)
- Test: `tests/test_app.py`

**Interfaces:**
- Produces:
  - `app/style.py`: `CSS: str`, one `<style>` block with light variables on `:root`, dark ones under `@media (prefers-color-scheme: dark)`, and the class rules later tasks use (`.bvb-hero`, `.bvb-tagline`, `.bvb-card`, `.bvb-story`, `.bvb-row`, `.bvb-talk`, `.bvb-build`, `.bvb-muted`)
  - `inject() -> None`, which renders `CSS` through `st.html`
  - `PLOT_FONT = "Inter, sans-serif"`

- [ ] **Step 1: Write the failing tests:**
  - `test_page_carries_the_style_and_logo`: after the first run, `at.get("html")` contains `--bvb-page: #FAF9F6` and `prefers-color-scheme: dark`, and the logo is set (`at.get("logo")` or the app's call recorded through a monkeypatch).
  - `test_charts_use_inter_and_transparent_backgrounds`, which checks the chart spec's `layout.font.family` and `paper_bgcolor` of `"rgba(0,0,0,0)"`.
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Configure the fonts.** In `config.toml`, add `[server] enableStaticServing = true`, and under `[theme]` add `font = "Inter"`, `headingFont = "Fraunces"`, and `[[theme.fontFaces]]` entries with `url = "app/static/fonts/<file>.ttf"`. Add no color keys.
- [ ] **Step 4: Write `app/style.py`** with the Global Constraints' light colors, and choose dark colors: a warm charcoal page around `#1A1917`, cards a step lighter, ink around `#F2F0EA`. Check every text and background pair at 4.5:1 or better with a tiny contrast function in the test. Call `inject()` and `st.logo("app/static/logo.svg", size="large", link=None)` at the top of `main()`. `show_figure` sets `paper_bgcolor`/`plot_bgcolor` to transparent and `font.family=PLOT_FONT`.
- [ ] **Step 5: Run `python -m pytest -q`.** Expected: all PASS.
- [ ] **Step 6: Browser check.** Run the local app and screenshot desktop and 390 px, in light mode and in dark mode (Chrome DevTools Protocol `Emulation.setEmulatedMedia` with `prefers-color-scheme`). Fix anything unreadable. Commit: `Add the editorial theme: fonts, colors, brand, chart style`

### Task 6: Landing view (hero, story card, gap cards, fallback)

**Files:**
- Create: `app/landing.py`
- Modify: `app/view.py` (formatting helpers), `app/streamlit_app.py` (`search_page`, `choose`, warm-up)
- Test: `tests/test_view.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: Task 3 `Browse`, `TopicRow`, `featured`, `load_browse`, `browse_stamp`; Task 5 CSS classes
- Produces:
  - `app/view.py`:
    - `format_momentum(value: float | None) -> str`
    - `sparkline_svg(talk: tuple[float, ...], build: tuple[float, ...], width: int, height: int) -> str`, each line scaled to its own peak, with orange and blue polylines
    - `story_sentence(row: TopicRow) -> str`
  - `app/landing.py`:
    - `show_hero(browse: Browse | None) -> None`, the tagline, explainer, and story card (when `browse` is set)
    - `show_gap_cards(browse: Browse) -> None`
    - `choose_topic(row: TopicRow, source: str) -> None`, a callback that sets the terms, `SOURCE_KEY`, `PRESET_KEY = row.best_preset`, and the start and end from `preset_range`
  - `app/streamlit_app.py`: `cached_browse(folder, builds, stamp) -> Browse | None` (`st.cache_data`)

- [ ] **Step 1: Write the failing tests:**
  - `test_format_momentum` (`0.5 → "+50%"`, `-0.42 → "−42%"`, `12.0 → "> +999%"`, `None → "New"`)
  - `test_sparkline_svg_has_two_lines`
  - `test_story_sentence_for_building_ahead`
  - `test_landing_shows_tagline_story_and_gaps`, with a sample category file written by the Task 3 builder
  - `test_story_click_runs_its_search_with_its_best_preset`, which sets a Custom range first and asserts `range_preset` equals the row's `best_preset` and the log source is `featured`
  - `test_no_category_file_falls_back_to_try_chips`
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the helpers, `app/landing.py`, and the wiring.** The landing view shows only when the search box is empty. The story card and gap cards are `st.container(key=...)` blocks rendering HTML from our own data, each with an `st.button` that CSS stretches over the card (opacity 0, `position:absolute; inset:0`). The warm-up also runs the story and gap topics with their best presets.
- [ ] **Step 4: Run `python -m pytest -q`.** Expected: all PASS.
- [ ] **Step 5: Browser check** at desktop and 390 px, light and dark; the story card moves under the search row on a phone. Commit: `Add the editorial landing view with story and gap cards`

### Task 7: Category chips and tables

**Files:**
- Modify: `app/landing.py`, `app/streamlit_app.py`, `app/style.py`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: Task 3 `table`; Task 6 `choose_topic`, `format_momentum`
- Produces: `show_categories(browse: Browse) -> None`, the `st.pills` row (key `category`, `on_change` clears the search box) plus the selected category's table; `CATEGORY_KEY = "category"`

- [ ] **Step 1: Write the failing tests:**
  - `test_choosing_a_category_shows_its_table_in_strength_order`
  - `test_row_click_searches_and_logs_category`
  - `test_typing_a_search_hides_the_table`
  - `test_choosing_a_chip_clears_the_search`
  - `test_table_caption_names_the_window_and_typical`, which expects the caption `Change in share over 12 months (Mar–May 2026 vs a year earlier). Typical topic: talk −17%, building −22%.`, with the numbers taken from the file's cut-off medians
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement it.** Each row is a keyed container rendering one HTML grid line (Topic · Talk · Building · Signal · Stories). It uses the same stretched invisible button, with a CSS `:hover` outline (2px, ink color at 30% opacity, 10px radius). `Thin data` rows render muted, and the Stories column hides below 480 px. A footer line reads `Click a topic to see its full chart and verdict. About these numbers →`, linking to `our-data`.
- [ ] **Step 4: Run `python -m pytest -q`.** Expected: all PASS.
- [ ] **Step 5: Browser check** at 390 px: rows stay one line each with no sideways scroll, and the hover outline shows on desktop. Commit: `Add browse-by-category chips and ranked tables`

### Task 8: Results layout after a search

**Files:**
- Modify: `app/streamlit_app.py` (`search_page`, `show_result`, tiles), `app/style.py`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: Task 6 landing visibility rule

- [ ] **Step 1: Write the failing tests:**
  - `test_search_hides_the_hero`, where the tagline is absent once there are terms
  - `test_back_link_clears_the_search`, where an `st.button` with key `back_home` empties the box and brings the landing view back
  - Keep the existing order tests (chart left of verdict, toggle and CSV under the chart).
- [ ] **Step 2: Run them.** Expected: FAIL.
- [ ] **Step 3: Implement the slim header** (the brand stays in the top bar; the search row stays). Add the back button, and restyle the tiles, verdict, and lists with `.bvb-card` and Fraunces numbers. The page title stays "Buzz vs. Build" for the browser tab.
- [ ] **Step 4: Run `python -m pytest -q`.** Expected: all PASS.
- [ ] **Step 5: Commit:** `Collapse the hero after a search and restyle the results`

### Task 9: Our data section, docs, browser pass, deploy

**Files:**
- Modify: `app/view.py` (`our_data_text`), `docs/DEPLOY.md` (add `category_topics.parquet` to the rsync list and a rebuild note), `docs/BUILD_PLAN.md` (tick rank 2 and the redesign), `CLAUDE.md` (data files list: `category_topics.parquet`)
- Test: `tests/test_app.py` (extend `test_our_data_tab_explains_the_sources` with the phrase `12-month change`)

- [ ] **Step 1: Write the failing test** for the new phrase. Run it; expected: FAIL.
- [ ] **Step 2: Add a "Categories and 12-month change" section** to `our_data_text`: the window, the typical comparison, the 20/80 rule, Thin data, and New this year. Run `python -m pytest -q`; expected: all PASS.
- [ ] **Step 3: Full browser pass:** landing, a category, a row click, a search, and Our data, each at desktop and 390 px, in light and dark. Save screenshots in the scratchpad and show them to the user.
- [ ] **Step 4: Update the docs and commit:** `Document the category file and the redesign`
- [ ] **Step 5: Deploy.** `rsync` `category_topics.parquet` (and the existing files if rebuilt), `git archive HEAD | ssh ... tar -x`, `docker compose up -d --build app`, then open the site once and confirm `Warmed` in the log. Confirm https://buzzvsbuild.com and `/our-data` return 200.
