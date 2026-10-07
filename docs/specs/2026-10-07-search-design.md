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

- `gh_repo_names.parquet`: `name_id`, `repo_id`, `repo_name`, `name_lc`
  (lowercased name). One row per distinct `(repo_id, repo_name)`.
- `gh_name_month.parquet`: `name_id`, `repo_id`, `month`, `pushes`. Carrying
  `repo_id` lets search group renamed repos without another join (measured:
  a join adds about 0.7 s at 2 threads).
- `gh_totals.parquet`, `hn_totals.parquet`.
- `hn_stories.parquet`: `title` is the display title, with HTML entities
  decoded (`&#8217;` becomes `’`) and soft hyphens (U+00AD) removed at build
  time. `title_lc` is that title, cleaned and lowercased.

`pipeline/build_gh_names.py` builds both GitHub files from
`gh_repo_month.parquet` (the BigQuery export). Search never reads
`gh_repo_month.parquet`, so the 1.8 GB file doesn't need to be on the server.

**Date range.** Jan 2015 – May 2026 inclusive, at least 6 months (changed
from Jan 2013 on Oct 7: GitHub repo names lack the owner before 2015; see
`docs/DATA_NOTES.md`). Out of
bounds or too short raises `ValueError`. HN data runs to Sep 2026, but both
sides stop at May 2026 so every comparison covers the same months (see
`docs/DATA_NOTES.md`).

**Matching.**

- HN: a story matches if its `title_lc` matches `include_pattern` and does
  not match `exclude_pattern`. `pipeline/hn_combine.py` builds `title_lc` once
  by lowercasing and collapsing runs of whitespace (including non-breaking
  spaces) to one space. About 2,250 titles have double or non-breaking spaces
  that would otherwise miss multi-word terms.
- GitHub: match `name_lc` in `gh_repo_names.parquet`, then sum pushes from
  `gh_name_month.parquet` for the matching `name_id`s. Each `name_id` is one
  `(repo_id, repo_name)` pair, so a repo counts only in the months when its
  name matched. Pushes only; PRs are never used.

**Monthly rows**, one per month in the range; a month with no matches is 0:

| Field | Meaning |
| --- | --- |
| `hn_stories`, `gh_pushes` | Raw matched volume (the small volume bars) |
| `hn_share`, `gh_share` | Matches ÷ that platform's total for the month (`hn_totals.stories`, `gh_totals.pushes`); 0 if the total is 0 or missing |
| `hn_avg`, `gh_avg` | Trailing 3-month average of share (this month and the 2 before). Uses months before `start` when they exist; Jan and Feb 2015 average over the months available |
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
always shows the counts next to the growth figure.

**Thin code counts (decided Oct 7).** The GitHub version counts distinct
repos, not pushes, because one repo can push thousands of times. If code
growth exists but either window has pushes from fewer than 30 distinct repos
(`MIN_REPOS`), the tile is still shown, with a note (skipped when code has
vanished by the end, since that note already says so): "Code growth is rough: it
rests on fewer than 30 GitHub repos at the start or end of the range. Try a
wider range or more terms." `SearchResult` returns `gh_start_repos` and
`gh_end_repos`. On real data from Jan 2020, `bun` (10 → 106 repos) is
labeled; Edge AI (35) and Simulation (64) are not.

**Concentration.** If the top repo has more than 50% of matched pushes in the
range (`CONCENTRATION`), add a note: "71% of matched GitHub pushes come from
one repo, owner/name. This trend may reflect one project, not the whole
field." On real data from Jan 2020, Edge AI (56%) and `bun` (60%) get this
note.

**What matched.**

- `top_stories`: up to 20 matched HN stories in the range by points
  (descending; ties by newest), with id, title, date, points, comments,
  story URL, and HN link (`https://news.ycombinator.com/item?id=<id>`).
- `top_repos`: up to 20 matched repos by pushes in the range (descending),
  grouped by `repo_id`, shown with the latest matching name in the range and
  a GitHub link (`https://github.com/<name>`). Repos tied in pushes are listed
  by name. At the 20th-place cutoff, ties are broken by repo ID, so names are
  looked up only for the repos shown (about 0.4 s cheaper at 2 threads).
- `top_repo_share`: the top repo's pushes ÷ all matched pushes in the range
  (None when there are no matched pushes). Above 50%, see "Concentration".
- One combined query per source matches once and returns the monthly series,
  the top list, and the window counts together.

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
  months or outside Jan 2015 – May 2026 raise; an empty start returns None
  with a reason.
- What matched: top-20 ordering and ties; concentration value.

**Benchmark.** Run the five taxonomies plus a few typical searches on the
real data, once with default threads and once with DuckDB limited to 2
threads (to mimic the server). Target: under 2 seconds per search at 2
threads.

**Speed levers (measured Oct 7).** After step 2, a search took 9–11 s at 2
threads: the GitHub join on repo names over 90M rows took about 7.6 s, and HN
whitespace cleanup took 1.2 s. A spike on trial files measured each lever. All
of them returned identical results to today's code.

| Lever | Decision | Effect at 2 threads |
| --- | --- | --- |
| Integer `name_id` per name + `name_lc` stored | **Use** | GitHub 8 s → 1.6–1.9 s |
| `title_lc` built once in `hn_combine` | **Use** | HN 1.8 s → 0.34 s |
| Literal-substring pre-filter before the regex | Drop | Mixed: −0.4 s to +0.1 s |
| HN and GitHub on two cursors at once | Drop | No gain on 2 threads |

The result is about 0.5 s on the laptop (meets the build plan's "under 2 s"),
about 1.1 s at 4 threads, and about 2 s at 2 threads. Server size is decided
at deploy (Week 4). The app caches results, so repeat searches and "Try" chips
are instant. Removing soft hyphens (U+00AD, 183 titles) and unescaping HTML
entities (`&#8217;`, 412 titles) *changes* results, so it moves to step 4b as
its own change with its own test and its own before/after count.

**Build IDs and a check on every search.** `build_gh_names` stamps both GitHub
files with one new `build_id` in their Parquet metadata, and `hn_combine` does
the same for `hn_stories` and `hn_totals`. `open_data` and every `search()`
call check that each pair shares one ID. If not, they raise `RuntimeError`
naming the rebuild command. The views re-read the files on every query, so a
file replaced while the app runs (for example, mid-copy during a refresh) is
caught instead of silently miscounted. This replaces the step-2 file-date
check, which a `touch` or a copy could fool. A test swaps a file after opening
and expects the next search to fail. `gh_totals` isn't part of a pair: it
comes from the same BigQuery export, and a mismatch would only shift shares
slightly. That's accepted and recorded here. `search()` checks again after
its data queries, so a file replaced *during* a search also raises instead of
mixing builds in that result. That check was added after the 4a review and
costs about 2 ms.

**Carry-overs for Weeks 3–4 (from the 4a review):**

- The app should catch `duckdb.Error` as well as `ValueError` and
  `RuntimeError`, because a half-copied file raises a DuckDB error.
- The app should include the four build IDs in its result cache key, so a
  data refresh never serves stale cached results.
- On the server, upload data files under temporary names and then rename
  them, so a search never sees a half-written file.

**Build order** (one session each, about 10 hours total)

1. `core/query.py` and its tests.
2. `gh_repo_names.parquet`, matching, and the exclude, owner, rename, and
   sync-guard tests.
3. Monthly rows and headline tiles.
4. Two parts:
   - **4a:** speed levers, build IDs with the per-search check, and
     `pipeline/benchmark_search.py`. Results identical before and after.
   - **4b:** what matched, concentration, the GitHub thin-window rule, and the
     soft-hyphen and HTML-entity title cleanup.

**Done when:** `search()` returns chart data for all five taxonomies in under
2 seconds and all tests pass (`docs/BUILD_PLAN.md`, Week 2).

## Out of scope

Lead/lag, caching (Week 3, in Streamlit), the AI search assist (Week 4), fork
collapsing and repo descriptions (post-launch repo metadata upgrade), plural
or stem matching (users can add terms with commas; the AI assist suggests
them later).
