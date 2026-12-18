# The Report Structure (Redesign Step 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the topic page into a short analyst report (contents rail with the overview, Key takeaways, numbered exhibits with finding titles, callouts and source lines) and add rule-written findings to Home, with every sentence guarded so it never overstates.

**Architecture:** One new pure module, `core/takeaways.py`, turns a `SearchResult` plus the typical-topic `Reference` into a `Report` (takeaways, exhibit titles, callouts) and owns the per-side "9 in 10" test. The topic page renders the `Report`; `pipeline/build_categories.py` runs the same per-side test on each topic's Past-year range and stores the result, so Home picks its findings from `category_topics.parquet` without searching. Presets become year-over-year so every page shows the same numbers.

**Tech Stack:** Python 3, DuckDB, Streamlit 1.65, Plotly, pytest.

**Spec:** `docs/specs/2026-12-17-report-structure-design.md` (mockups: `docs/specs/assets/2026-12-17-redesign-directions.html` tab F; `docs/specs/assets/2026-12-17-overview-placement.html` option 5; `docs/specs/assets/2026-12-17-pattern-tests.html`).

## Global Constraints

- A pattern is named only when: no thin flag (`evidence_reasons(result)` empty, or for building-only, not `thin_repos`), beyond 9 in 10 of the typical topic, and stable (same start month, range ending 1 and 2 months earlier also beyond 9 in 10 in the same direction).
- "Beyond 9 in 10": high when at least 90% of usable typical terms are strictly below the value; low when at least 90% are strictly above. Fewer than `MIN_MARKET_TERMS` (20) usable terms → no pattern.
- Typical topic for every ranking: the 87 `REFERENCE_TERMS` minus the topic's own term (`parse_query(term) == result.query`); talk compared only on terms with ≥ `MIN_STORIES` stories in the start and end 3-month windows; shares above zero.
- Pattern wording always "9 in 10 everyday tech topics", never a higher number. Verb follows the sign: high & rose → "grew faster than"; high & fell → "held up better than"; low & fell → "fell further than"; low & rose → "grew less than".
- The talk-vs-building ratio is described, never ranked. Concentration is described, never ranked.
- Presets: an N-month preset starts `add_months(last, -N)`; "All (since 2015)" unchanged; slugs unchanged.
- Step 1's look stays: reuse `app/style.py` colors (`LIGHT`/`DARK`, `light-dark()`), Archivo + IBM Plex Mono, square ruled panels, labels in mono uppercase 11px .04em. Light and dark both.
- Takeaways use only the search result and the reference already loaded: no extra searches on the topic page.
- CLAUDE.md: no pushes, no BigQuery, ask before installs; `pytest` before every commit touching `core/`; one logical change per commit; never commit `data/`. Leave untracked files alone.
- Branch: cut `report-structure` from `deploy`.

## Review Focus

1. **Thin data on a page that would otherwise show a pattern** (Zig 5y: talk 10 → 122 stories a quarter): no percent for the thin side, no ratio, no pattern, neutral Exhibit 01 title, no callout on that side. Pinned by `test_thin_talk_reports_counts_not_percent` and `test_no_pattern_when_thin` (Task 3), `test_title_neutral_when_thin` and `test_no_callout_on_thin_side` (Task 4).
2. **A pattern extreme only at the last month** (DeepSeek-style spike in the start window): no pattern. Pinned by `test_pattern_needs_three_end_months` (Task 3).
3. **A share that fell but still beats 9 in 10** (typical shares fall every year): verb "held up better", never "grew faster". Pinned by `test_verb_follows_the_sign` (Task 3).
4. **Home finding vs. its topic page:** the linked Past-year page shows the same numbers and the same pattern sentence. Pinned by `test_home_finding_matches_topic_page` (Task 5), which runs both on one fixture topic.
5. **A long AI overview in the pinned rail** (or a narrow window): the rail never runs off-screen; under 900px the rail is gone and the overview shows as a standfirst. Checked in Task 8's screenshots at 1440×700, 1024px, and 375px.

---

### Task 1: Year-over-year presets

**Files:**
- Modify: `app/view.py` (`preset_range`, about line 137)
- Test: `tests/test_view.py` (lines ~293–300, 310, 584, 633–640), `tests/test_app.py` (~858, ~887), `tests/test_overview.py` (~77–80) and any other test pinning a Jun start

**Interfaces:**
- Produces: `preset_range(preset, first, last)` returns `(max(first, add_months(last, -N)), last)` for N-month presets. Everything that calls it (`DEFAULT_START`, `best_preset`, range params) follows automatically.

- [ ] **Step 1: Update the preset test to the new starts**

```python
def test_preset_ranges_are_year_over_year():
    first, last = date(2015, 1, 1), date(2026, 5, 1)
    assert preset_range("Past year", first, last) == (date(2025, 5, 1), last)
    assert preset_range("Past 3 years", first, last) == (date(2023, 5, 1), last)
    assert preset_range("Past 5 years", first, last) == (date(2021, 5, 1), last)
    assert preset_range("All (since 2015)", first, last) == (first, last)
    assert preset_range("Past 10 years", date(2018, 1, 1), last) == (date(2018, 1, 1), last)
```

- [ ] **Step 2: Run it and see it fail** — `pytest tests/test_view.py -k preset -v` → FAIL (gets Jun starts).
- [ ] **Step 3: Change `preset_range`** to `add_months(last, -months)`; update its docstring ("the same month N months back through the last month: N months of change").
- [ ] **Step 4: Run the full suite** — `pytest -q`. Update every test that pinned a June start (Jun 2021 → May 2021, Jun 2025 → May 2025, `preset_for(date(2021, 6, 1)…)` → May). Expected: all pass.
- [ ] **Step 5: Commit** — `git commit -m "Make range presets year-over-year"`

---

### Task 2: Typical-topic rankings and the per-side test

**Files:**
- Modify: `core/verdict.py` (typical helpers), `core/momentum.py` (`beyond`)
- Test: `tests/test_verdict.py`, `tests/test_momentum.py`

**Interfaces:**
- Produces:
  - `core.momentum.beyond(value: float, others: list[float]) -> str | None`: `"high"`, `"low"`, or None per Global Constraints; None when `len(others) < MIN_MARKET_TERMS`.
  - `core.verdict.typical_changes(result: SearchResult, reference: Reference | None, end: date) -> tuple[list[float], list[float]]`: (talk changes, building changes) of usable typical terms from `result.start` to `end`, own term left out, the automated toggle followed (`gh_avg_all` when `include_automated`). Talk only from terms with ≥ `MIN_STORIES` in both windows.
  - `core.verdict.typical_keep_shares(result: SearchResult, reference: Reference | None, year: int) -> list[float]`: kept ÷ new for each typical term (own term out) with ≥ `MIN_NEW_REPOS` new repos that year.
  - Empty lists when `reference` is None.

- [ ] **Step 1: Write failing tests**

```python
def test_beyond_counts_strictly_and_needs_enough_terms():
    others = [float(i) for i in range(20)]           # 0..19
    assert beyond(19.5, others) == "high"            # all 20 below
    assert beyond(17.5, others) == "high"            # 18 of 20 below = 90%
    assert beyond(16.5, others) is None              # 17 of 20 = 85%
    assert beyond(1.5, others) == "low"              # 18 of 20 above
    assert beyond(17.0, others) is None              # ties never help: 17 below
    assert beyond(99.0, others[:19]) is None         # fewer than MIN_MARKET_TERMS

def test_typical_changes_leaves_out_own_term_and_thin_talk(): ...
    # Build a Reference by hand: three terms, one equal to the query, one with
    # 10 stories in the start window. Assert the own term is absent from both
    # lists, the thin-talk term is absent from talk but present in building.

def test_typical_keep_shares_needs_min_new_repos(): ...
    # cohorts {"a": {2023: (100, 40)}, "b": {2023: (20, 10)}} -> [0.4]
```

- [ ] **Step 2: Run and see them fail** — `pytest tests/test_momentum.py tests/test_verdict.py -v` → FAIL (names not defined).
- [ ] **Step 3: Implement** the three functions. Reuse `_other_terms` and `_window` from `core/verdict.py`; `beyond` counts `<` and `>` separately.
- [ ] **Step 4: Run** — `pytest -q` → all pass.
- [ ] **Step 5: Commit** — `git commit -m "Add the per-side typical-topic ranking"`

---

### Task 3: `core/takeaways.py`, the three takeaways

**Files:**
- Create: `core/takeaways.py`
- Modify: `app/view.py` (move `ahead_runs` and the `HN`/`GH` constants' values into `core/takeaways.py`; `view` re-imports them so nothing else changes)
- Test: `tests/test_takeaways.py`

**Interfaces:**
- Consumes: Task 2's `beyond`, `typical_changes`, `typical_keep_shares`; `core.verdict.evidence_reasons`, `typical_ratio`, `typical_building_growth`; `core.search.last_judged_year`, `MIN_NEW_REPOS`, `CONCENTRATION`.
- Produces:
  - `Piece = tuple[str, str | None]` (text, side: `None`, `"talk"`, or `"build"`); `Takeaway = tuple[Piece, ...]`. The page escapes each text and colors talk/build pieces.
  - `@dataclass(frozen=True) class SidePattern: side: str  # "talk" | "build"; direction: str  # "high" | "low"; change: float`
  - `side_patterns(result, reference, sides=("talk", "build")) -> tuple[SidePattern, ...]`: stable, non-thin patterns only (a side is skipped when its own thin flag is set; any of `missing_index`, `concentrated` blocks both).
  - `pattern_phrase(patterns: tuple[SidePattern, ...]) -> str`: lowercase clause(s), e.g. `"building grew faster than for 9 in 10 everyday tech topics"`; same direction on both sides → `"talk and building both grew faster than …"`; opposite → two clauses joined by `"; "`, building first. Used verbatim by Home (Task 5).
  - `trend_takeaway(result, reference, building: bool) -> Takeaway`
  - `stick_takeaway(result, reference, last_judged: int) -> Takeaway | None`
  - `who_takeaway(result) -> Takeaway | None`
  - `ahead_runs(talk, build)` (moved, unchanged behavior; `tests/test_view.py` keeps passing through the re-export).
- Exact copy: the spec's "Takeaway 01/02/03" sections. Numbers: whole percents; ratios to one decimal; counts with thousands separators.

- [ ] **Step 1: Write failing tests** (hand-built `SearchResult`s via `dataclasses.replace` on a base fixture like `tests/test_view.py`'s `BASE`; a hand-built `Reference` with 25+ terms so rankings are possible):

```python
def test_trend_describes_both_sides_and_the_typical_ratio():
    text = plain(trend_takeaway(k8s_like, ref, building=False))
    assert text.startswith("Since May 2021, talk's share of Hacker News fell 39% "
                           "and building's share of GitHub fell 22%")
    assert "so building did 1.3× better than talk (typical topic: talk did 1.5× better)." in text

def test_moved_together_within_ten_percent():        # ratio 1.05 -> "the two moved about together"
def test_held_about_steady_under_five_percent():     # +3% -> "held about steady (+3%)"
def test_thin_talk_reports_counts_not_percent():     # thin_hn -> "went from 10 to 122 stories a quarter, too few to measure its change"; no "×"
def test_missing_index_says_cannot_compare():
def test_no_pattern_when_thin():                     # extreme but thin_hn -> no "9 in 10"
def test_pattern_needs_three_end_months():           # extreme at end only -> no "9 in 10"
def test_verb_follows_the_sign():                    # build -5%, beyond high -> "held up better than for 9 in 10"
def test_both_sides_same_direction_one_sentence():   # "Talk and building both grew faster than for 9 in 10 everyday tech topics."
def test_never_more_than_nine_in_ten():              # value above every term -> still "9 in 10"
def test_building_only_trend_names_typical_growth(): # "(typical topic: −39%)" and "too thin to compare (108 stories in this range)"
def test_stick_pattern_needs_two_standard_errors():  # 90th pct but z < 2 -> no pattern
def test_stick_none_without_a_judged_year():
def test_who_one_repo_over_half():                   # "One repo, acme/x, holds 51% of matched pushes, so this trend may reflect one project."
def test_who_describes_without_ranking():            # no "9 in 10" ever
```

`plain(t)` joins the piece texts. Write the assertions with the spec's wording.

- [ ] **Step 2: Run and see them fail** — `pytest tests/test_takeaways.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement** the functions above. `side_patterns` computes the topic's change at `months[-1]`, `months[-2]`, `months[-3]` (each ÷ `months[0]` − 1, `hn_avg` / `gh_avg`) and ranks each against `typical_changes(result, reference, that month)`; a side is a pattern only if all three agree.
- [ ] **Step 4: Run** — `pytest -q` → all pass (including `tests/test_view.py`'s `ahead_runs` tests).
- [ ] **Step 5: Commit** — `git commit -m "Write the takeaways from the numbers"`

---

### Task 4: Exhibit titles, callouts, and the `Report`

**Files:**
- Modify: `core/takeaways.py`
- Test: `tests/test_takeaways.py`

**Interfaces:**
- Consumes: Task 3's functions.
- Produces:
  - `@dataclass(frozen=True) class Callout: month: date; side: str  # HN or GH; value: float; text: str`
  - `trend_title(result, building: bool) -> str`, `stick_title(result, reference, last_judged) -> str`, `who_title(result) -> str`
  - `callouts(result, building: bool) -> tuple[Callout, ...]` (at most 3)
  - `@dataclass(frozen=True) class Report: takeaways: tuple[Takeaway, ...]; trend_title: str; stick_title: str; who_title: str; callouts: tuple[Callout, ...]`
  - `report(result, reference, building: bool, last_judged: int) -> Report`
- Exact rules and copy: the spec's "Exhibit titles" (rules 1–7 in order; level < 10%; whole range; current lead ≥ 6 months, month = first month after the crossing; ≥ 4 crossings) and "Callouts on the main chart" (peak not in last 3 months, ≥ 125 and ≥ 1.25× last value, side not thin, peak window ≥ `MIN_STORIES` stories or ≥ `MIN_REPOS` repos; "Talk peak · Nov 2021 · 180"; lead change "Building ahead from Feb 2022" only with title rule 5). Exhibit 02/03 titles per the spec; neutral fallbacks "Repos that stuck, by start year" and "Who's building with it".

- [ ] **Step 1: Write failing tests**

```python
def test_title_building_only():          assert trend_title(zephyr_like, True) == "Building grew 15% since May 2021"
def test_title_neutral_when_thin():      assert trend_title(zig_like, False) == "Hacker News talk vs. GitHub building"
def test_title_level():                  # ends within 10%, both ~−34 -> "Talk and building end level, both down about 34%"
def test_title_whole_range():            # "Building has stayed ahead of talk the whole time"
def test_title_since_month():            # lead 50 months from the Feb 2022 crossing -> "... since Feb 2022"
def test_title_trading_the_lead():       # 9 crossings, last lead 3 months -> "Talk and building keep trading the lead"
def test_title_recent_move():            # 2 crossings, last lead 2 months -> "Talk moved ahead of building in Mar 2026"
def test_callout_needs_a_real_peak():    # peak 120 -> none; peak 180 in Nov 2021, last 60 -> "Talk peak · Nov 2021 · 180"
def test_no_callout_in_last_three_months():
def test_no_callout_on_thin_side():
def test_lead_change_callout_only_with_since_title():
def test_report_has_at_most_three_of_each():
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** using `ahead_runs` for leads and crossings.
- [ ] **Step 4: Run** — `pytest -q` → all pass.
- [ ] **Step 5: Commit** — `git commit -m "Add finding titles and chart callouts"`

---

### Task 5: Home findings data (category build + selection)

**Files:**
- Modify: `pipeline/build_categories.py`, `core/browse.py` (`TopicRow`, `load_browse`, new `home_findings`)
- Test: `tests/test_browse.py`
- Data (not committed): rebuild `data/category_topics.parquet`

**Interfaces:**
- Consumes: Task 3's `side_patterns`, `pattern_phrase`, `SidePattern`; `core.verdict.load_reference`, `evidence_reasons`.
- Produces:
  - `TopicRow` gains `year_thin: bool = False`, `talk_pattern: str | None = None`, `build_pattern: str | None = None` ("high"/"low").
  - New file columns `year_thin BOOLEAN, talk_pattern VARCHAR, build_pattern VARCHAR`; a file without them loads as None (stale), as today for unreadable files.
  - `@dataclass(frozen=True) class Finding: row: TopicRow; phrase: str` and `home_findings(browse: Browse, limit: int = 3) -> list[Finding]`: rows that are labeled (`signal not in UNLABELED`), not quiet, not `year_thin`, with at least one pattern; sorted by `gap_size(talk, build)` descending; one per category; at most `limit`.
- In `build_categories`: load the reference once with `load_reference(con, DATA_DIR)` (it must be current: rebuild order build_gh_names → build_reference → build_categories); for each topic run `search(terms, *preset_range("Past year", FIRST_MONTH, end), con)` and store `bool(evidence_reasons(r))` and `side_patterns(r, reference)`'s directions. This is the Past-year range the topic page shows, so Home and the page agree by construction.

- [ ] **Step 1: Write failing tests**

```python
def test_home_findings_skip_thin_unlabeled_quiet_and_no_pattern(): ...
def test_home_findings_one_per_category_biggest_gap_first(): ...
def test_home_findings_empty_when_none_qualify(): assert home_findings(browse_without_patterns) == []
def test_load_browse_rejects_file_without_new_columns(tmp_path, write_parquet): ...
def test_home_finding_matches_topic_page(): ...
    # One fixture topic through build_categories' Past-year step and through
    # report(): the Finding's phrase equals the topic page's pattern sentence
    # (lowercased, minus the final period), and the row's talk/build equal
    # the result's hn_growth/gh_growth.
```

- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement** the columns, `TopicRow` fields, `load_browse` SELECT, `home_findings`, and the build step.
- [ ] **Step 4: Run** — `pytest -q` → all pass.
- [ ] **Step 5: Rebuild the category file locally** — `python -m pipeline.build_categories` (free, local, a few minutes; tell the owner first per CLAUDE.md). Then check: `home_findings(load_browse(...))` gives Vibe coding, DeepSeek, ClickHouse with data through May 2026.
- [ ] **Step 6: Commit** (code only, not `data/`) — `git commit -m "Pick Home findings at category build"`

---

### Task 6: Topic page layout: rail, overview, exhibit order

**Files:**
- Modify: `app/streamlit_app.py` (`show_result`, `show_search_result`, `show_overview`, `show_new_charts`, `topic_page`), `app/view.py` (rail entries, exhibit labels, source lines), `app/style.py` (rail, exhibit label, standfirst CSS)
- Test: `tests/test_view.py`, `tests/test_app.py`, `tests/test_style.py`

**Interfaces:**
- Produces:
  - `view.Section` = `(anchor: str, number: str, label: str)`; `view.sections(result, building: bool) -> tuple[Section, ...]`: only drawn sections, numbered in page order: `("bvb-takeaways","00","Takeaways")`, `("bvb-ex-trend","01","Trend")`, `("bvb-ex-stick","02","Did it stick")`, `("bvb-ex-who","03","Who builds it")`, `("bvb-ex-typical","04","vs. Typical")` (not building-only), `("bvb-ex-projects", next, "Projects")`, `("bvb-method", next, "Method")`.
  - `view.rail_html(sections) -> str`, `view.exhibit_label_html(section) -> str` (`EXHIBIT 01 · TREND` with an `id` anchor), `view.source_line(result, exhibit: str) -> str` (spec's "Source lines" copy; "left out"/"included" by toggle; GitHub-only exhibits drop the HN part; Exhibit 04 adds "typical topic: 87 everyday tech terms").
  - `view.standfirst_html(card) -> str` (ABOUT tag, first sentence, CSS-only More, source).
- Layout: `st.columns` with the rail first; CSS pins the rail column (`position: sticky; top: 4rem; align-self: flex-start; flex: 0 0 200px` on the `stColumn` that `:has(.st-key-bvb-rail)`), hides it under 900px, and shows the standfirst only under 900px. Rail About box caps at about 8 lines with a CSS-only More. Tiles become one row of four (Talk vs. building joins; building-only: its three tiles + Repos that stuck). Order: header → tiles → takeaways slot → Exhibit 01 (full width) → 02 | 03 → 04 | 05 → Method (What matched + How this works link). The overview fills two slots (rail About, standfirst), still last.

- [ ] **Step 1: Write failing tests**: `sections()` for a normal and a building-only result (numbers close up); `source_line` variants; `rail_html` links to each anchor; `tests/test_style.py` asserts the sticky-rail rule and the 900px media query exist; `tests/test_app.py` (AppTest) asserts the topic page renders the rail container key `bvb-rail` and the exhibit labels in order.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.** Keep every existing chart and tile function; only move them. Remove the old top row (`bvb-toprow`) and its CSS.
- [ ] **Step 4: Run** — `pytest -q` → all pass.
- [ ] **Step 5: Check in the browser** (`.claude/launch.json` "buzz-vs-build"): rail pinned while scrolling, every rail link jumps to its exhibit, the overview appears in the rail after the chart.
- [ ] **Step 6: Commit** — `git commit -m "Lay out the topic page as a report"`

---

### Task 7: Report content on the page, and Home findings

**Files:**
- Modify: `app/streamlit_app.py` (takeaways box, exhibit titles, callouts in `show_chart`, Home panel in `home_page`), `app/view.py` (`takeaways_html`, `finding_html`), `app/landing.py` (findings panel), `app/style.py`
- Test: `tests/test_view.py`, `tests/test_landing.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: Task 4's `report()` and `Report`; Task 5's `home_findings`, `Finding`; Task 6's slots and anchors.
- Produces:
  - `view.takeaways_html(takeaways: tuple[Takeaway, ...]) -> str`: the ruled box, header "Key takeaways" / "Written from the numbers below", numbered 01–03 badges; talk/build pieces in `talk_text`/`build_text`; every piece `html.escape`d; "" when empty (box hidden).
  - Exhibit 01/02/03 titles come from `Report` (replace `view.chart_title` and the fixed Repos that stuck / Who's building titles).
  - Callouts: Plotly annotations with an arrow to the point; border and arrow in the side's line color; label text in the chart's theme font color (so it passes contrast in both modes); IBM Plex Mono.
  - `landing.findings_html(findings: list[Finding], typical_talk: float, typical_build: float, end: date) -> str`: header "Findings · May 2026 vs. May 2025" + "All 168 topics →"; rows "{Topic}: {phrase}" with `view.sparkline_svg`, "Talk −42% · Build +224%"; foot line per spec with `browse.talk.median` / `browse.build.median`. Each row opens the topic at "Past year" with source `"home_finding"` (same button-over-row mechanism as `landing.show_table`). No panel when `findings` is empty or `browse` is None.

- [ ] **Step 1: Write failing tests**: `takeaways_html` escapes `<script>` in a piece and colors sides; empty → ""; `findings_html` copy for a fixture of three findings and the header month text; AppTest: Home shows three finding rows with a fixture category file, none when it has no patterns; clicking a row opens `/topic` with `range=1y` and logs source `home_finding`; the topic page shows "KEY TAKEAWAYS" and the Report's trend title.
- [ ] **Step 2: Run and see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — `pytest -q` → all pass.
- [ ] **Step 5: Commit** — two commits: `"Show takeaways, finding titles and callouts"` and `"Add findings to Home"`.

---

### Task 8: Real-data check, screenshots, docs

**Files:**
- Create: `pipeline/check_takeaways.py` (local check script; not run by pytest because tests have no data)
- Modify: `CLAUDE.md` (Current status), `docs/BUILD_PLAN.md` (tick step 2), `docs/specs/2026-12-17-report-structure-design.md` (only if a value had to change)

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1: Write `pipeline/check_takeaways.py`**: for every category topic at Past year and Past 5 years, build the `Report` and fail (exit 1, printing topic and sentence) if any takeaway contains "9 in 10" while `evidence_reasons` is non-empty, any number in takeaway 01 differs from the tile's rounding of `hn_growth`/`gh_growth`, or any title/callout breaks a spec rule. Also print each page's title and takeaways for reading.
- [ ] **Step 2: Run it** — `python -m pipeline.check_takeaways` → "0 problems"; read the printout for Kubernetes, Docker, Zig, Zephyr, Redis, Tailscale, Vibe coding and compare with the spec's examples.
- [ ] **Step 3: Screenshots** (local app, light and dark via Streamlit's menu, at 1440px, 1024px, 375px): Home with findings; Kubernetes 5y; Vibe coding 1y; Docker 5y; Zephyr (building-only); Redis 5y; Tailscale 5y; one typed search outside the 168 (AI overview arriving in the rail). Click every rail link; scroll to confirm the rail stays pinned and its About box fits at 1440×700.
- [ ] **Step 4: Update docs**: CLAUDE.md "Current status" gets a Dec entry for step 2 (and notes presets are year-over-year); BUILD_PLAN ticks "Redesign step 2". Mention in CLAUDE.md's data notes that `category_topics.parquet` now carries `year_thin`, `talk_pattern`, `build_pattern`.
- [ ] **Step 5: Run** `pytest -q` → all pass. **Commit** — `git commit -m "Check takeaways on real data; note step 2 in the docs"`. Do not push or deploy; deploying needs the rebuilt category file copied to the server and the owner's go-ahead.
