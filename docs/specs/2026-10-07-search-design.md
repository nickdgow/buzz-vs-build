# Search engine design

Oct 7, 2026 · Week 2 · Approved in conversation section by section; this file
is the record.

`search(terms, start, end)` returns every number the Week 3 app needs for one
topic: Hacker News talk vs GitHub code, month by month, plus the stories and
repos behind them. It must answer in under 2 seconds and be explainable to a
first-time user.

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| How strictly do terms match? | Whole words; space, hyphen, underscore, or nothing between words are equal | Catches `onnxruntime` and `digitaltwin` (the taxonomy-check gap) without substring noise like `ros` in `across` |
| Same rule for both sources? | Yes, one parser and one pattern for HN titles and repo names | Fixes Stern flaw #4 (different rules per source) |
| Match the repo owner? | Yes, the full `owner/project` | Catches technology orgs (`ros-planning`, `zephyrproject-rtos`); a company-name search counts all its repos |
| Growth | Total % change in share | Easiest to explain; share removes each platform's overall growth |
| Signal-to-code | Talk index ÷ code index | 1.0 means same pace; agrees with the growth tiles and the chart |
| Concentration | Report the top repo's share of matched pushes | The Edge AI check showed one project (TVM) can be a whole topic |
| Speed | Prebuilt repo-name file; match names, then join | Same results as scanning every row (verified on 6 searches), faster |

## 1. Reading the search box (`core/query.py`)

`parse_query(text) -> Query`

- **Commas mean OR.** Each comma-separated piece is a term. Blank pieces and
  surrounding spaces are ignored.
- **A leading minus means exclude.** A story or repo matching any excluded
  term is dropped, even if it also matches an included term. A minus right
  after a space inside a piece (`ros -slam`, search-engine style) raises an
  error that says to use a comma, instead of silently becoming the phrase
  `ros slam`.
- **Apostrophes.** Straight `'` and curly `‘` `’` match each other. HN titles
  were about half curly until 2023 and about 1% curly from 2024 (see
  `docs/DATA_NOTES.md`), and phones type curly ones.
- **Lowercase.** All comparison is case-insensitive.
- **Flexible joins.** A term is split into words on runs of spaces, hyphens,
  and underscores. Between words, the pattern accepts one space, hyphen, or
  underscore, or nothing: `digital twin` matches `Digital Twin`,
  `digital-twin`, `digital_twin`, `digitaltwin`.
- **Whole words.** The character before and after a match must not be a
  letter or digit in any language (RE2 `\p{L}`, `\p{N}`), or must be the
  start or end of the text: `ros` matches `ros_tutorials` and
  `ros-planning/x`, but not `across`, `rosetta`, or `ros2`, and `caf` does
  not match `café`. Regex `\b` is not used because it treats `_` as part of
  a word and would miss `ros_tutorials`.
- **Escaping.** Every word is regex-escaped, so `c++` and `node.js` match
  those exact characters. User text can never act as pattern syntax.
- **Parameters only.** The finished patterns reach DuckDB as query
  parameters, never pasted into SQL. DuckDB's regex engine (RE2) runs in
  linear time, so no pattern can stall it.
- **Limits.** At most 20 terms; at most 60 characters per term.
- **Errors.** `ValueError` with a user-facing message when there is no
  included term (empty input, or only exclusions), or a limit is exceeded.

`Query` holds the cleaned include terms and exclude terms (for the app's
chips) and the two patterns: `include_pattern`, and `exclude_pattern` (None
when there are no exclusions).

## 2. Data flow and metrics (`core/search.py`)

`search(terms, start, end) -> SearchResult`, where `terms` is the raw search
box text and `start`/`end` are first-of-month dates.

**Inputs on disk** (paths configurable so tests can use small fixtures):
`gh_repo_month.parquet`, `gh_totals.parquet`, `gh_repo_names.parquet`,
`hn_stories.parquet`, `hn_totals.parquet`.

**Date range.** Jan 2013 – May 2026 inclusive, at least 6 months. Out of
bounds or too short raises `ValueError`. HN data runs to Sep 2026, but both
sides stop at May 2026 so every comparison covers the same months (see
`docs/DATA_NOTES.md`).

**Matching.**

- HN: a story matches if its lowercased title matches `include_pattern` and
  does not match `exclude_pattern`. Collapse runs of whitespace (including
  non-breaking spaces) in titles to one space before matching; about 2,250
  titles have double or non-breaking spaces that would otherwise miss
  multi-word terms.
- GitHub: match lowercased names in `gh_repo_names.parquet` (one row per
  distinct `repo_id, repo_name` pair), then sum pushes from
  `gh_repo_month.parquet` joining on **both** `repo_id` and `repo_name`.
  A repo counts only in the months when its name matched. Pushes only; PRs
  are never used.

**Monthly rows**, one per month in the range; a month with no matches is 0:

| Field | Meaning |
| --- | --- |
| `hn_stories`, `gh_pushes` | Raw matched volume (the small volume bars) |
| `hn_share`, `gh_share` | Matches ÷ that platform's total for the month (`hn_totals.stories`, `gh_totals.pushes`); 0 if the total is 0 or missing |
| `hn_avg`, `gh_avg` | Trailing 3-month average of share (this month and the 2 before). Uses months before `start` when they exist; Jan and Feb 2013 average over the months available |
| `hn_index`, `gh_index` | `avg ÷ avg at start × 100`; both lines start at exactly 100 |
| `signal_to_code` | `hn_index ÷ gh_index` |

**Headline tiles.**

- `hn_growth`, `gh_growth` = `avg at end ÷ avg at start − 1`. "Start" is the
  3-month average ending at the start month, not the first 3 months inside
  the range; this keeps the tiles, chart, and ratio in exact agreement.
- `signal_to_code_now` = the last month's `signal_to_code`, which equals
  `(1 + hn_growth) ÷ (1 + gh_growth)`.

**Empty start.** If either source's average at the start is 0, its index and
growth are None and `signal_to_code` is None, with a reason string ("No
GitHub matches at the start of the range"), so the app can suggest a later
start. Volume and share are still returned. If that source has no matches
anywhere in the selected months, the note says so instead ("No GitHub repos
match this search in the selected months"), because a later start wouldn't
help. If GitHub's average is 0 at the end, signal-to-code is None with a
note that talk and code can't be compared.

**Counts behind the tiles.** `SearchResult` also returns the matches in the
two 3-month windows the growth figures rest on: `hn_start_stories`,
`hn_end_stories`, `gh_start_pushes`, `gh_end_pushes`. The start window
includes the up-to-2 months before `start`, which aren't in the monthly rows,
so the app can't rebuild these counts itself. Added Oct 7 after review: on
real data, "+355%" Simulation talk growth rested on 3 → 17 stories.

**Thin talk counts (decided Oct 7).** If talk growth exists but either window
has fewer than 30 HN stories (`MIN_STORIES`), the tile is still shown, with a
note: "Talk growth is rough: it rests on fewer than 30 Hacker News stories at
the start or end of the range. Try a wider range or more terms." The app
always shows the counts next to the growth figure. Thin GitHub windows are
judged in step 4 with concentration (distinct repos), because one repo can
push thousands of times.

**What matched.**

- `top_stories`: up to 20 matched HN stories in the range by points
  (descending; ties by newest), with id, title, date, points, comments,
  story URL, and HN link (`https://news.ycombinator.com/item?id=<id>`).
- `top_repos`: up to 20 matched repos by pushes in the range (descending;
  ties by name), grouped by `repo_id`, shown with the latest matching name
  and a GitHub link.
- `top_repo_share`: the top repo's pushes ÷ all matched pushes in the range
  (None when there are no matched pushes). The app warns above 50%.

**Result object.** `SearchResult` is a plain Python dataclass: the parsed
`Query`, `start`, `end`, the monthly rows, the tiles, the reasons, and the
what-matched lists. No pandas in `core/`; Streamlit brings it in Week 3.

## 3. Files, tests, and build order

**New files**

- `pipeline/build_gh_names.py`: writes `data/gh_repo_names.parquet` (distinct
  `repo_id, repo_name`) from `gh_repo_month.parquet`. Local and free. Rebuild
  it whenever the index is rebuilt.
- `core/__init__.py`, `core/query.py`, `core/search.py`
- `tests/test_query.py`, `tests/test_search.py` (tiny fixture Parquet files
  written in `tmp_path`; never the real data)
- `pipeline/benchmark_search.py`: timing script, not a test

**Tests** (each named for the mistake it catches)

- Parsing: commas OR; leading minus excludes; space, hyphen, underscore, and
  nothing are equal; whole words only (`ros` vs `across`, `rosetta`, `ros2`);
  underscore counts as a boundary; `c++` and `node.js` match literally;
  empty and exclude-only input raise; term limits raise.
- Matching: an excluded term removes matches from both sources; owner names
  match; a renamed repo counts only in its matching months; **sync guard**:
  name-file search equals a straightforward all-rows search on the same
  fixture.
- Metrics: growth, index, and signal-to-code against hand-calculated values;
  months with no matches are 0; nothing after May 2026; ranges under 6
  months or outside Jan 2013 – May 2026 raise; an empty start returns None
  with a reason.
- What matched: top-20 ordering and ties; concentration value.

**Benchmark.** Run the five taxonomies plus a few typical searches on the
real data, once with default threads and once with DuckDB limited to 2
threads (to mimic the server). Target: under 2 seconds per search at 2
threads.

Measured after step 2 (Oct 7, 2 threads, `ros, slam, gazebo`): 9–11 s per
search. GitHub took 9.0 s (name match 1.4 s, join on repo names over 90M rows
about 7.6 s), and HN took 1.8 s (whitespace cleanup 1.2 s). A join on IDs alone
measured 2.2 s, so step 4 needs several levers. Benchmark each one separately;
none of them may change results, and the sync guard proves that:

- An integer ID per `(repo_id, repo_name)` pair in both files, so the join
  compares numbers instead of text.
- Lowercased names stored in the name file, so `lower()` doesn't run on every
  search.
- A cleaned, lowercased HN title column built once in `pipeline/hn_combine.py`:
  whitespace collapsed, soft hyphens (U+00AD, 183 titles) removed, and HTML
  entities (`&#8217;`, 412 titles) unescaped.
- HN and GitHub queries run at the same time on two cursors.

**Data freshness check per query (required in step 4).** `open_data` checks
file dates only when it opens the data, but the views re-read the files on
every query. Once the app keeps a connection open (Week 3), a data refresh
could pair a new index with an old name file and silently undercount pushes.
Step 4 replaces the date check with a fingerprint of `gh_repo_month` (for
example its size and row count) stored in the name file's Parquet metadata,
and checks it on every GitHub query. Add a test that swaps
`gh_repo_month.parquet` after opening and expects an error.

**Build order** (one session each, about 10 hours total)

1. `core/query.py` and its tests.
2. `gh_repo_names.parquet`, matching, and the exclude, owner, rename, and
   sync-guard tests.
3. Monthly rows and headline tiles.
4. What matched, concentration, the benchmark and speed levers, and the
   per-query data freshness check. This may split into two sessions.

**Done when:** `search()` returns chart data for all five taxonomies in under
2 seconds and all tests pass (`docs/BUILD_PLAN.md`, Week 2).

## Out of scope

Lead/lag, caching (Week 3, in Streamlit), the AI search assist (Week 4), fork
collapsing and repo descriptions (post-launch repo metadata upgrade), plural
or stem matching (users can add terms with commas; the AI assist suggests
them later).
