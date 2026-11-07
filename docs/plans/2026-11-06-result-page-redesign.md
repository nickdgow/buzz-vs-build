# Result Page Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the result page's secondary charts and verdict with three new charts, counted tiles with Thin data flags, and a topic overview card, as approved in proof v5.

**Architecture:** `core/search.py` adds two GitHub facts (repos per month, repos in range). Pure functions in `app/view.py` turn a `SearchResult` into tile text, chart rows, and bar rows; `app/streamlit_app.py` draws them in the new layout. A new `core/overview.py` supplies the overview text: a committed file for category topics, one cached Claude call for typed searches, and a fallback card.

**Tech Stack:** Python 3.12, DuckDB 1.5, Streamlit 1.65, Plotly 7, anthropic SDK (as in `core/assist.py`), pytest 9.

**Spec:** `docs/specs/2026-11-06-result-page-redesign-design.md` (approved page: `docs/specs/assets/2026-11-06-result-page-proof-v5.html`).

## Global Constraints

- Layout (computer): search row; top row 2/3 chart card + 1/3 overview card; tiles row (thirds); new charts row (thirds, or halves for building-only topics); What matched. Cards in a row share the tallest card's height; no fixed pixel heights on cards.
- Phone (one column): overview first (text capped at 3 lines with a "More" control), then chart, tiles, new charts, What matched.
- Removed: the verdict card, yellow note boxes, the quarterly ratio bars ("Talk vs. building, compared with the typical topic"), and "How much matched".
- No verdict wording on the result page or its help text; chart 1's labels "↑ Talk ahead" and "↓ Building ahead" stay.
- Tile count sentences, exactly: "Based on {a} stories in the first 3 months and {b} in the last 3." and "Based on {a} repos in the first 3 months and {b} in the last 3." Flag text: "Thin data" (count under 30 at either end: `MIN_STORIES`, `MIN_REPOS`); one-repo flag: "One repo: {share:.0%}" when `top_repo_share > CONCENTRATION`.
- Chart captions, exactly: chart 1 "Each month: above the line, talk is ahead of the typical tech topic over the same dates; below it, building is. Gaps are months with no matched stories."; chart 2 "Repos with pushes in the past 3 months, month by month: {first} → {last}."; chart 3 "Share of matched GitHub pushes, {start} – {end}. The top {k} of {n} repos hold {share}."
- Colors: orange is talk, blue is building, grey (`#898781` lines; "Everyone else" bar) is reference. Time charts: same dates and year ticks as the main chart, about 210 px tall, last value labeled at the line end, locked (`show_figure`).
- Overview: category topics from a committed file (source line "Written for Buzz vs. Build."); typed searches from one Claude call (`core.assist.MODEL`), grounded in the result's top story titles and repo names (source line "AI-written from the stories and repos this search matched."); 2 to 4 sentences; cached per parsed query for 7 days; 20 live calls a day overall and 10 an hour per visitor; fallback "About this search" card. Model text is escaped plain text. The overview never delays the chart.
- Search log: field `verdict` becomes `view` with values "normal", "building_only", "invalid".
- Deploy is code only; no data rebuild. Run `python -m pytest -q` before every commit. Commits short and imperative with the `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` trailer. Paid calls: only Task 6's one-time drafting run (about $1.35, approved by the user Nov 6) and live overview calls; tests never call the API.

## Review Focus

1. **A very short custom range (1–3 months):** the new charts draw one to three points without errors; chart 1 may be empty and is then hidden. Test in Task 3.
2. **A search with no GitHub matches:** no main chart; the "No GitHub repos match…" note shows as a plain line; the new charts and "Who's building it" are hidden, not empty boxes. Test in Task 3.
3. **A missing or stale reference file:** chart 1 is hidden and the rest of the page draws. Test in Task 3.
4. **No API key, a failed call, or a hit limit:** the overview shows the "About this search" card and the page has no exception. Test in Task 5.
5. **Hostile text** in terms, story titles, or repo names: shown escaped in the overview and in "Who's building it"; never reaches DuckDB except as parameters. Tests in Tasks 2 and 5.

---

### Task 1: Repos per month and repos in range in search

**Files:** Modify `core/search.py` (`GhMatches`, `gh_matches`, `MonthRow`, `SearchResult`, `search`). Test `tests/test_search.py`.

**Interfaces:** Produces:
- `MonthRow.gh_repos: int = 0`: distinct matched repos with pushes in this month or the two before (trailing 3-month window), following the automated toggle.
- `SearchResult.gh_range_repos: int = 0`: distinct matched repos with pushes in start..end.
- The first month's `gh_repos` equals `gh_start_repos` and the last month's equals `gh_end_repos`.

- [ ] Failing tests:
  - `test_gh_repos_per_month_counts_the_trailing_three_months`: two repos, one pushing in Jan only and one in Mar only; for a Jan–Apr search, `[m.gh_repos for m in result.months] == [1, 1, 2, 1]`.
  - `test_gh_repos_first_and_last_match_the_tile_counts`: `months[0].gh_repos == gh_start_repos` and `months[-1].gh_repos == gh_end_repos`.
  - `test_gh_range_repos_counts_distinct_repos_with_pushes`.
  - `test_gh_repos_follow_the_automated_toggle`: an automated repo counts only with `include_automated=True`.
- [ ] Run them; expect FAIL (no field). Implement inside the existing `gh_matches` query: one more sub-select that joins each month start..end to `hits` rows in `[month − 2 months, month]` and counts distinct `repo_id`; months with none are 0 in Python. `range_repos` is `count(*) FILTER (WHERE pushes > 0)` over `per_repo`.
- [ ] Time five real searches (`rust`, `python`, `zero trust`, `kubernetes, k8s`, `zephyr, zephyrproject`, Past 5 years) before and after on the laptop; expect under 10% slower. Record the numbers in the commit message body.
- [ ] `python -m pytest -q`; expect PASS. Commit: `Count matched repos per month and in range`

### Task 2: Tiles with counts and flags, and chart rows (view functions)

**Files:** Modify `app/view.py`. Test `tests/test_view.py`.

**Interfaces:** Consumes Task 1's fields. Produces:
- `Tile` gains `flag: str | None = None`.
- `tiles(result, typical) -> tuple[Tile, Tile, Tile]` and `building_only_tiles(result, typical_growth: float | None)` with the count sentences and flags from Global Constraints. Building-only tiles: GitHub growth (caption adds "Typical topic, same dates: {format_growth(typical_growth)}."), Active repos (caption "Repos with pushes in the first 3 months and the last 3."), Hacker News stories (value = stories in range, flag "Thin data", caption "Matched stories in this range: too few to compare with building, so this topic is rated on GitHub building.").
- `vs_typical_rows(result, typical: dict[date, float]) -> pd.DataFrame | None`: columns `month`, `vs_typical` (`signal_to_code / typical`, None where either is missing or zero); None when no month has a value.
- `projects_rows(result) -> pd.DataFrame | None`: `month`, `repos` from `MonthRow.gh_repos`; None without a GitHub index.
- `WhoRow(name: str, url: str | None, share: float)` and `whos_building(result, top: int = 6) -> tuple[WhoRow, ...]`: top repos' shares of matched pushes in range, then `WhoRow(f"Everyone else ({n:,} repos)", None, rest)`; empty without matches.
- `whos_building_html(rows) -> str`: name on its own line above its bar, names escaped, links `https://github.com/{name}` escaped.
- Constants `PROJECTS_CAPTION`, `VS_TYPICAL_CAPTION`, `WHO_CAPTION` with the exact Global Constraints text.

- [ ] Failing tests: `test_tile_captions_end_with_counts`, `test_thin_data_flag_under_30_at_either_end` (29 flags, 30 doesn't), `test_ratio_tile_flagged_when_either_side_is_thin`, `test_one_repo_flag_shows_the_share`, `test_building_only_tiles_show_typical_growth_and_flag_stories`, `test_vs_typical_rows_gap_where_no_ratio`, `test_projects_rows_none_without_github_index`, `test_whos_building_adds_everyone_else`, `test_whos_building_html_escapes_names` (a repo named `<script>/x` appears as `&lt;script&gt;/x`).
- [ ] Run; expect FAIL. Implement, and update the tile call sites in `app/streamlit_app.py` to the new signatures (`building_only_tiles` now takes `typical_building_growth(result, reference)`).
- [ ] `python -m pytest -q`; expect PASS. Commit: `Add counted tiles, Thin data flags, and new chart rows`

### Task 3: The new layout and charts on the page

**Files:** Modify `app/streamlit_app.py` (`show_result`, `show_chart`, new `show_vs_typical`, `show_projects`, `show_whos_building`; delete `show_ratio`, `show_volume`, `show_notes`' yellow boxes), `app/style.py` (equal heights, phone order, More control), `app/view.py` (delete `ratio_bars`, `volume_bars`, `quarter_ends`, their constants). Test `tests/test_app.py`.

**Interfaces:** Consumes Task 2. Produces: the top row lives in `st.container(key="bvb-toprow")`; the right column holds `st.empty()` slot `overview_slot` that Task 5 fills; new chart cards keyed `bvbcard-vs-typical`, `bvbcard-projects`, `bvbcard-who`.

- [ ] Failing tests (AppTest on the existing `sample_app` and `quiet_app` fixtures):
  - `test_result_has_three_new_charts_and_no_old_ones`: titles "Talk vs. building, against the typical topic", "How many projects are building it", "Who's building it" present; "How much matched" and "compared with the typical topic" absent.
  - `test_building_only_drops_the_vs_typical_chart`.
  - `test_no_yellow_boxes` (`at.warning` empty for a thin search) and `test_no_match_note_is_a_plain_line`.
  - Review Focus 1–3: `test_one_month_range_draws_without_error`, `test_no_github_matches_hides_new_charts`, `test_stale_reference_hides_vs_typical_chart`.
  - `test_tiles_show_flags` (a thin sample shows "Thin data" in the tile).
- [ ] Run; expect FAIL. Implement: chart 1 in Plotly on a log y axis centered on 1×, two filled traces (values above 1 in orange, below 1 in blue, each filled to a 1× line), the two direction labels top-left and bottom-left; chart 2 a blue line with light fill; chart 3 via `st.html(whos_building_html(...))`. Tiles keep `st.metric`; the flag goes in the label as `:orange-badge[Thin data]` if Streamlit 1.65 renders badges in metric labels, else as the caption's first line. CSS in `app/style.py`: within keyed rows, stretch columns and their bordered cards to full height on screens wider than 640 px; under 640 px put the top row's second column first.
- [ ] `python -m pytest -q`; expect PASS. Commit: `Show the new secondary charts in the redesigned layout`

### Task 4: Remove the verdict

**Files:** Modify `app/streamlit_app.py` (drop `show_verdict`, the `verdict()` call; log `view`), `app/searchlog.py` (`FIELDS`, `log_line(..., view: str, ...)`), `core/verdict.py` (delete `verdict`, `Verdict`, `_effect`, and constants only it uses; keep `load_reference`, `reference_stamp`, `typical_ratio`, `typical_series`, `typical_building_growth`, `evidence_reasons`), `app/view.py` (delete `verdict_block`, `verdict_line`, `VerdictBlock`, `REASONS`, `CAVEAT`, `building_only_verdict`, `BUILDING_ONLY_VERDICT`; reword `about_text`, `our_data_text`), `app/landing.py` (table note: "Click a topic to see its full chart."), the Custom dialog caption (drop "A verdict needs at least 3 years."). Tests: `tests/test_verdict.py`, `tests/test_view.py`, `tests/test_app.py`, `tests/test_searchlog.py`.

**Interfaces:** Produces `searchlog.log_line(terms, source, start, end, automated, view, now) -> dict` with key `view`.

- [ ] Failing tests: `test_no_verdict_wording_on_result_or_help` (the result page, How this works, and Our data contain no "verdict" and no "outpacing building"/"outpacing talk" headline), `test_our_data_explains_thin_data_flag` ("Thin data" and "30"), `test_search_log_records_view` ("normal", "building_only", "invalid").
- [ ] Run; expect FAIL. Implement; delete tests of removed code.
- [ ] `python -m pytest -q`; expect PASS. Commit: `Remove the verdict from the result page`

### Task 5: Topic overview (category file, live call, fallback)

**Files:** Create `core/overview.py`, `app/topic_overviews.json` (empty object `{}` for now). Modify `app/streamlit_app.py` (fill `overview_slot` last), `app/view.py` (overview card HTML), `app/style.py`. Test `tests/test_overview.py`, `tests/test_app.py`.

Load the `claude-api` skill before writing the call.

**Interfaces:** Produces:
- `Overview(title: str, text: str, source: str)`; `OVERVIEW_FILE = Path("app/topic_overviews.json")`, a JSON object `{label: {"terms": str, "text": str}}`.
- `category_overview(query: Query, file: Path = OVERVIEW_FILE) -> Overview | None`: the entry whose `parse_query(terms) == query`.
- `describe(terms: str, stories: list[str], repos: list[str], client, model: str = MODEL) -> str | None`: one structured-output call (pydantic `Reply(known: bool, description: str)`), same call pattern and error handling as `assist.suggest`; None on any failure, refusal, `max_tokens`, `known=False`, or fewer than 2 / more than 4 sentences. The prompt gives the terms and up to 10 story titles and 10 repo names, asks for 2 to 4 plain sentences on what the technology is, and to answer `known=False` if the matches don't show one clear technology.
- `about_this_search(terms: str, stories: int, repos: int, start: date, end: date) -> Overview`: the fallback, no invented text.
- In the app: `get_overview(result, terms) -> Overview`: category file first; else a cache hit (7 days, keyed by `result.query`); else, if `assist.available()` and within 20 calls a day overall and 10 an hour per visitor (own counters in a `cache_resource` store), one `describe` call under a spinner inside the slot; else the fallback.

- [ ] Failing tests (no network: a fake client object): `test_category_overview_matches_parsed_terms`, `test_describe_returns_text_from_a_fake_reply`, `test_describe_none_when_unknown_or_failed`, `test_describe_prompt_carries_matched_titles_and_repos`, Review Focus 4 `test_no_key_shows_about_this_search` (AppTest, no `ANTHROPIC_API_KEY`), Review Focus 5 `test_overview_text_is_escaped` (a fake reply with `<b>` shows escaped), `test_overview_limits_fall_back_after_20_a_day`.
- [ ] Run; expect FAIL. Implement. The card: title in the serif face, text, "More" control on phones, muted source line; the fallback card titled "About this search" lists the terms, stories and repos matched in range, and the dates.
- [ ] `python -m pytest -q`; expect PASS. Commit: `Add the topic overview card`

### Task 6: Category descriptions (paid one-time run, user review stop)

**Files:** Create `pipeline/build_overviews.py`. Write `app/topic_overviews.json`.

**Interfaces:** Consumes `describe` from Task 5 and `CATEGORIES`.

- [ ] Write `pipeline/build_overviews.py`: for each of the 168 topics, run `search(terms, Past 5 years)` locally, call `describe` with its top titles and repos, and write `{label: {"terms", "text"}}`; topics where `describe` returns None are listed, not written. Print the call count. (No unit test: a one-time script; its output is reviewed below.)
- [ ] Run it once (about 168 calls, about $1.35; approved). Then read every description against the topic's top matches and fix any that describe the wrong thing (hand-edit the JSON). Write a short list of edits.
- [ ] **User review stop:** show the user the 168 descriptions (a readable list) and the edit list; wait for OK or changes.
- [ ] `python -m pytest -q`; expect PASS. Commit: `Add reviewed descriptions for the category topics`

### Task 7: Docs, local look, review, deploy

- [ ] Update `CLAUDE.md` (no verdict; overview file; search log `view`), `docs/BUILD_PLAN.md` (tick the redesign), `docs/DEPLOY.md` (nothing new to copy; `ANTHROPIC_API_KEY` already set). Commit: `Document the result page redesign`
- [ ] Run the app locally and ask the user to look at it at full width and in a narrow window (Zero trust, Rust, Zephyr, and one typed search); fix what they flag, test-first.
- [ ] Final whole-branch review (a fresh reviewer), then fix Critical/Important findings test-first.
- [ ] Deploy, after the user's OK: `git archive HEAD | ssh … tar -x`, `docker compose up -d --build app`; open the site to warm it; confirm `Warmed` in the log; check Zero trust, Rust, Zephyr, and a typed search on the live site.
