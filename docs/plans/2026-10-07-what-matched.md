# What Matched, Concentration, and Title Cleanup Implementation Plan (step 4b)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `search()` also returns the top 20 HN stories and top 20 repos behind a result, the top repo's share of pushes, and distinct-repo counts. It adds notes for concentrated (>50%) and thin (<30 repos) code growth. HN titles display and match without HTML entities or soft hyphens.

**Architecture:**
- `gh_name_month.parquet` gains `repo_id`.
- New `hn_matches` and `gh_matches` each run one combined query that matches once, then return the monthly series, the top list, and (for GitHub) the window repo counts. The old `hn_monthly_matches` and `gh_monthly_matches` become thin wrappers, so existing tests keep their contracts.
- `pipeline/hn_combine.py` decodes about 650 titles in plain Python (`html.unescape`, soft hyphens removed) and merges them back by ID. No new packages.
- `search()` assembles the new fields and notes.

**Tech Stack:** Python 3.12 (`.venv`), DuckDB 1.5 (`AS MATERIALIZED` CTEs, ordered `list()` aggregates, `arg_max … FILTER`), pytest. Standard library `html`.

**Spec:** `docs/specs/2026-10-07-search-design.md`, section 2 ("Inputs on disk", "Thin code counts", "Concentration", "What matched") and build order step 4b.

## Global Constraints

- **GitHub numbers must not change.** Monthly pushes, shares, indexes, growth and window push counts must stay identical to the pre-4b baseline, and the sync-guard test stays.
- **HN numbers may change only through title cleanup.** Task 7 reports each search whose story counts changed.
- Constants in `core/search.py`: `TOP_N = 20`, `MIN_REPOS = 30`, `CONCENTRATION = 0.5`. Notes are exact sentences, given in Task 6.
- User text reaches DuckDB only as parameters. `TOP_N` is a module constant, so it may be written into SQL text.
- No new packages: `html` is in the standard library, and DuckDB Python UDFs need numpy, which isn't installed.
- Tests use tiny Parquet files in `tmp_path`, never `data/`. Run `python -m pytest -q` before every commit that touches `core/`.
- Run commands from the repo root after `source .venv/bin/activate`. Commit messages are short and imperative, and end with the `Co-Authored-By` trailer.
- Only rebuild `data/` through `python -m pipeline.hn_combine` and `python -m pipeline.build_gh_names`.

## Review Focus

Inputs or conditions the spec implies but doesn't spell out, most likely first. Each has a test or check in the task named.

1. **A repo renamed during the range** appears once in the top list, under its latest matching name, with pushes summed across both names. → Task 5, `test_top_repos_group_renames_and_show_the_latest_matching_name`
2. **Lookback months** (before `start`) feed the start-window repo count but never the top lists or `range_pushes`. → Task 4, `test_top_stories_rank_by_points_then_newest_within_the_range`; Task 5, both tests
3. **A month with zero pushes** (a PR-only month in the index) doesn't count a repo as present in a window. → Task 5, `test_repo_counts_cover_the_windows_behind_the_averages`
4. **Exactly 50% from one repo** is not flagged (the rule is "more than"). **Exactly 30 repos** is not rough (the rule is "fewer than"). → Task 6 boundary tests
5. **Titles that contain `&` but no entity** (`AT&T`) are unchanged by cleanup. → Task 3, `test_display_title`

---

### Task 1: Capture the pre-4b baseline (no code changes)

**Files:**
- Create (scratchpad only): `<scratchpad>/baseline_4b.json`

**Interfaces:**
- Consumes: `<scratchpad>/baseline.py` (from step 4a; unchanged), and today's code and data.
- Produces: `baseline_4b.json`, which Task 7 compares against.

- [ ] **Step 1: Save the baseline**

Run: `PYTHONPATH=. python <scratchpad>/baseline.py save <scratchpad>/baseline_4b.json`
Expected: `saved 33 results`. `git status --short` shows nothing.

---

### Task 2: `repo_id` in `gh_name_month`

**Files:**
- Modify: `pipeline/build_gh_names.py`
- Modify: `tests/test_build_gh_names.py`

**Interfaces:**
- Produces: `gh_name_month.parquet` columns `name_id, repo_id, month, pushes`. `build_names` keeps its signature.

- [ ] **Step 1: Write the failing test**

In `tests/test_build_gh_names.py`, in `test_name_ids_link_pushes_back_to_their_repo_and_name`, change the query's first selected column from `n.repo_id` to `m.repo_id`:

```python
        "SELECT m.repo_id, n.repo_name, m.month, m.pushes FROM read_parquet(?) m "
```

- [ ] **Step 2: Run it to verify it fails**

Run: `python -m pytest tests/test_build_gh_names.py -q`
Expected: 1 failed (a binder error saying `m.repo_id` isn't found), 2 passed.

- [ ] **Step 3: Write the implementation**

In `pipeline/build_gh_names.py`:

(a) Change the docstring bullet to:
`- gh_name_month.parquet: pushes per name_id per month, with repo_id so search can group renamed repos without another join.`

(b) In the second `COPY`, change `SELECT n.name_id, g.month, g.pushes` to `SELECT n.name_id, n.repo_id, g.month, g.pushes`.

- [ ] **Step 4: Run it, then the suite, and commit**

Run: `python -m pytest tests/test_build_gh_names.py -q`, expecting 3 passed.
Then run `python -m pytest -q`, expecting 100 passed.

```bash
git add pipeline/build_gh_names.py tests/test_build_gh_names.py
git commit -m "Carry repo_id in the GitHub pushes file"
```

---

### Task 3: Display titles without HTML entities or soft hyphens

**Files:**
- Modify: `pipeline/hn_combine.py`
- Modify: `tests/test_hn_combine.py`

**Interfaces:**
- Produces:
  - `display_title(raw: str) -> str`.
  - `hn_stories.title` is now the display title; `title_lc` is derived from it.

- [ ] **Step 1: Write the failing tests**

In `tests/test_hn_combine.py`, change the import to `from pipeline.hn_combine import combine, display_title, flag_gaps` and append:

```python
@pytest.mark.parametrize("raw, shown", [
    ("wasn&#8217;t", "wasn’t"),
    ("&lt;canvas&gt; &amp; you", "<canvas> & you"),
    ("eye­tracking", "eyetracking"),
    ("AT&T earnings", "AT&T earnings"),
    ("plain title", "plain title"),
])
def test_display_title(raw, shown):
    assert display_title(raw) == shown


def test_combine_stores_display_titles_and_matches_on_them(tmp_path):
    months = tmp_path / "hn_months"
    months.mkdir()
    write_month(months, "hn_2007-01.csv", [
        (1, "Eye­Tracking wasn&#8217;t easy", "pg", "2007-01-01 00:00:00", "", 1, 0),
        (2, "Plain", "pg", "2007-01-02 00:00:00", "", 1, 0)])
    stories = tmp_path / "stories.parquet"
    combine(months, stories, tmp_path / "totals.parquet")
    assert duckdb.execute("SELECT title, title_lc FROM read_parquet(?) ORDER BY id",
                          [str(stories)]).fetchall() == [
        ("EyeTracking wasn’t easy", "eyetracking wasn’t easy"), ("Plain", "plain")]
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_hn_combine.py -q`
Expected: collection ERROR `ImportError: cannot import name 'display_title'`. Add a stub to `pipeline/hn_combine.py`:

```python
def display_title(raw: str) -> str:
    return raw
```

Run again. Expected:
- 4 failed: the 3 changing `test_display_title` cases, and the combine test.
- 11 passed: 9 existing, plus the `AT&T` and `plain title` cases.

- [ ] **Step 3: Write the implementation**

In `pipeline/hn_combine.py`:

(a) Add `import html` before `import uuid`.

(b) Replace the quote/escape comment and `STORIES_SQL` (keep `CLEAN_TITLE` above them) with:

```python
# Quote and escape are stated, not auto-detected: Python's csv module escapes
# a quote inside a title by doubling it, and DuckDB's guess missed that.
CSV_SOURCE = """read_csv($glob, header = true, all_varchar = true,
                         quote = '"', escape = '"', strict_mode = true)"""

# Titles that may hold HTML entities (&#8217;) or soft hyphens (U+00AD):
# about 650 of 4.8M. They're fixed in Python (display_title) and joined back.
NEEDS_CLEANUP_SQL = f"""
SELECT CAST("Object ID" AS BIGINT) AS id, Title AS title
FROM {CSV_SOURCE}
WHERE contains(Title, '&') OR contains(Title, chr(173))
"""

STORIES_SQL = f"""
SELECT *, {CLEAN_TITLE} AS title_lc FROM (
  SELECT
    CAST(r."Object ID" AS BIGINT)                       AS id,
    coalesce(f.title, r.Title)                          AS title,
    r.Author                                            AS author,
    CAST(r."Created At" AS TIMESTAMP)                   AS created_at,
    r.URL                                               AS url,
    CAST(r.Points AS INTEGER)                           AS points,
    CAST(r."Number of Comments" AS INTEGER)             AS num_comments,
    CAST(date_trunc('month', CAST(r."Created At" AS TIMESTAMP)) AS DATE) AS month
  FROM {CSV_SOURCE} r
  LEFT JOIN title_fixes f ON f.id = CAST(r."Object ID" AS BIGINT)
)
ORDER BY created_at
"""
```

(c) Replace the `display_title` stub with:

```python
def display_title(raw: str) -> str:
    """A title as readers should see it: HTML entities decoded (&#8217; becomes ’)
    and invisible soft hyphens (U+00AD) removed, so words also match search."""
    return html.unescape(raw).replace("­", "")
```

(d) In `combine`, after `glob = ...`, insert before the first `COPY`:

```python
    fixes = [(story_id, display_title(title)) for story_id, title
             in con.execute(NEEDS_CLEANUP_SQL, {"glob": glob}).fetchall()]
    con.execute("CREATE TEMP TABLE title_fixes (id BIGINT, title VARCHAR)")
    if fixes:
        con.executemany("INSERT INTO title_fixes VALUES (?, ?)", fixes)
```

- [ ] **Step 4: Run them, then the suite, and commit**

Run: `python -m pytest tests/test_hn_combine.py -q`, expecting 15 passed.
Then run `python -m pytest -q`, expecting 106 passed.

```bash
git add pipeline/hn_combine.py tests/test_hn_combine.py
git commit -m "Decode HTML entities and drop soft hyphens in HN titles"
```

---

### Task 4: `hn_matches`: monthly series plus top stories in one query

**Files:**
- Modify: `core/search.py`
- Modify: `tests/test_search.py`

**Interfaces:**
- Consumes: `match_condition`, `HN_TEXT`.
- Produces:
  - `TOP_N = 20`.
  - `@dataclass(frozen=True) StoryMatch(id: int, title: str, created_at: datetime, points: int, num_comments: int, url: str, hn_url: str)`.
  - `@dataclass(frozen=True) HnMatches(monthly: dict[date, int], top_stories: tuple[StoryMatch, ...])`.
  - `hn_matches(con, query, lookback: date, start: date, end: date) -> HnMatches`. `monthly` covers `lookback..end`; `top_stories` covers `start..end`, ordered by points descending, then newest, then ID.
  - `hn_monthly_matches(con, query, start, end)` keeps its contract as a wrapper.
  - The test fixture `make_data` accepts story tuples `(title, month)` or `(title, month, points)`, and gives each story a distinct `created_at` (later in the list means newer).

- [ ] **Step 1: Write the failing tests**

In `tests/test_search.py`:

(a) Change `from datetime import date, datetime` to `from datetime import date, datetime, timedelta`.

(b) In `make_data`, replace the `hn_stories` row comprehension with:

```python
            (i, s[0], "pg", datetime(s[1].year, s[1].month, 1) + timedelta(seconds=i), "",
             s[2] if len(s) > 2 else 1, 0, s[1])
            for i, s in enumerate(stories)],
```

(c) Add `hn_matches` to the `core.search` import list.

(d) Append:

```python
def test_top_stories_rank_by_points_then_newest_within_the_range(make_data):
    con = make_data(stories=[("ros old", JAN, 100), ("ros a", MAR, 5), ("ros b", APR, 9),
                             ("ros c", MAY, 9), ("ros d", AUG, 1), ("python", MAY, 500)])
    hn = hn_matches(con, parse_query("ros"), JAN, MAR, AUG)
    assert [s.title for s in hn.top_stories] == ["ros c", "ros b", "ros a", "ros d"]
    assert hn.top_stories[0].points == 9
    assert hn.top_stories[0].hn_url == f"https://news.ycombinator.com/item?id={hn.top_stories[0].id}"
    assert hn.monthly == {JAN: 1, MAR: 1, APR: 1, MAY: 1, AUG: 1}   # lookback counts monthly


def test_top_stories_are_capped_at_20(make_data):
    con = make_data(stories=[("ros", MAR, p) for p in range(25)])
    assert len(hn_matches(con, parse_query("ros"), MAR, MAR, AUG).top_stories) == 20
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: collection ERROR `ImportError: cannot import name 'hn_matches'`. Add a stub to the end of `core/search.py`:

```python
def hn_matches(con, query, lookback, start, end):
    raise NotImplementedError
```

Run again. Expected: 2 failed (`NotImplementedError`), 33 passed.

- [ ] **Step 3: Write the implementation**

In `core/search.py`:

(a) Change `from datetime import date` to `from datetime import date, datetime`.

(b) Below `MIN_STORIES = 30`, add:

```python
# Length of the what-matched lists (spec section 2, "What matched").
TOP_N = 20
```

(c) Replace the stub and the existing `hn_monthly_matches` with:

```python
@dataclass(frozen=True)
class StoryMatch:
    """One matched HN story for the what-matched list."""

    id: int
    title: str
    created_at: datetime
    points: int
    num_comments: int
    url: str
    hn_url: str


@dataclass(frozen=True)
class HnMatches:
    """Matched stories per month (lookback..end) and the top stories (start..end)."""

    monthly: dict[date, int]
    top_stories: tuple[StoryMatch, ...]


def hn_matches(con: duckdb.DuckDBPyConnection, query: Query,
               lookback: date, start: date, end: date) -> HnMatches:
    """Match HN titles once; return the monthly series and the top stories by points.

    Top stories are ordered by points, then newest, then ID, and come only from
    start..end; the lookback months only feed the monthly series.
    """
    condition, params = match_condition(HN_TEXT, query)
    monthly, top = con.execute(f"""
        WITH hits AS MATERIALIZED (
            SELECT id, title, created_at, points, num_comments, url, month FROM hn_stories
            WHERE month BETWEEN $lookback AND $end AND {condition})
        SELECT
            (SELECT list({{'month': month, 'n': n}})
               FROM (SELECT month, count(*) AS n FROM hits GROUP BY month)),
            (SELECT list({{'id': id, 'title': title, 'created_at': created_at, 'points': points,
                          'num_comments': num_comments, 'url': url}}
                         ORDER BY points DESC, created_at DESC, id)
               FROM (SELECT * FROM hits WHERE month >= $start
                     ORDER BY points DESC, created_at DESC, id LIMIT {TOP_N}))
    """, {**params, "lookback": lookback, "start": start, "end": end}).fetchone()
    return HnMatches(
        monthly={row["month"]: row["n"] for row in monthly or []},
        top_stories=tuple(
            StoryMatch(**story, hn_url=f"https://news.ycombinator.com/item?id={story['id']}")
            for story in top or []))


def hn_monthly_matches(con: duckdb.DuckDBPyConnection, query: Query,
                       start: date, end: date) -> dict[date, int]:
    """Matched HN stories per month, start to end inclusive; months with none are absent."""
    return hn_matches(con, query, start, start, end).monthly
```

- [ ] **Step 4: Run them, then the suite, and commit**

Run: `python -m pytest tests/test_search.py -q`, expecting 35 passed.
Then run `python -m pytest -q`, expecting 108 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Return top HN stories from one combined query"
```

---

### Task 5: `gh_matches`: monthly series, top repos, and repo counts in one query

**Files:**
- Modify: `core/search.py`
- Modify: `tests/test_search.py`

**Interfaces:**
- Consumes: `match_condition`, `GH_TEXT`, `TOP_N`, `add_months`; `gh_name_month.repo_id` (Task 2).
- Produces:
  - `@dataclass(frozen=True) RepoMatch(name: str, pushes: int, url: str)`.
  - `@dataclass(frozen=True) GhMatches(monthly: dict[date, int], top_repos: tuple[RepoMatch, ...], range_pushes: int, start_repos: int, end_repos: int)`.
  - `gh_matches(con, query, lookback, start, end) -> GhMatches`:
    - `monthly` covers `lookback..end`.
    - `top_repos` and `range_pushes` cover `start..end`.
    - `start_repos` counts distinct repos with pushes > 0 in `lookback..start`.
    - `end_repos` counts distinct repos with pushes > 0 in the last 3 months.
  - `gh_monthly_matches` keeps its contract as a wrapper.

- [ ] **Step 1: Write the failing tests**

In `tests/test_search.py`, add `gh_matches` to the `core.search` import list and append:

```python
def test_top_repos_group_renames_and_show_the_latest_matching_name(make_data):
    con = make_data(repo_months=[
        (1, "acme/ros-old", MAR, 5), (1, "acme/ros-new", APR, 5),   # one repo, renamed
        (2, "x/ros", MAR, 7),
        (3, "y/ros", JAN, 50),                                     # lookback only
        (4, "z/website", MAR, 99)])                                 # no match
    gh = gh_matches(con, parse_query("ros"), JAN, MAR, AUG)
    assert [(r.name, r.pushes) for r in gh.top_repos] == [("acme/ros-new", 10), ("x/ros", 7)]
    assert gh.top_repos[0].url == "https://github.com/acme/ros-new"
    assert gh.range_pushes == 17
    assert gh.monthly == {JAN: 50, MAR: 12, APR: 5}


def test_repo_counts_cover_the_windows_behind_the_averages(make_data):
    con = make_data(repo_months=[
        (1, "a/ros", JAN, 1), (2, "b/ros", MAR, 1), (2, "b/ros", AUG, 1),
        (3, "c/ros", JUL, 1), (4, "d/ros", MAY, 1),
        (5, "e/ros", FEB, 0)])                                      # a PR-only month
    gh = gh_matches(con, parse_query("ros"), JAN, MAR, AUG)
    assert (gh.start_repos, gh.end_repos) == (2, 2)   # Jan–Mar: a, b; Jun–Aug: b, c
```

- [ ] **Step 2: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: collection ERROR `ImportError: cannot import name 'gh_matches'`. Add a stub to the end of `core/search.py`:

```python
def gh_matches(con, query, lookback, start, end):
    raise NotImplementedError
```

Run again. Expected: 2 failed, 35 passed.

- [ ] **Step 3: Write the implementation**

In `core/search.py`, replace the stub and the existing `gh_monthly_matches` with:

```python
@dataclass(frozen=True)
class RepoMatch:
    """One matched GitHub repo for the what-matched list, under its latest matching name."""

    name: str
    pushes: int
    url: str


@dataclass(frozen=True)
class GhMatches:
    """Matched pushes per month (lookback..end), plus repo facts for the tiles and lists."""

    monthly: dict[date, int]
    top_repos: tuple[RepoMatch, ...]
    range_pushes: int
    start_repos: int
    end_repos: int


def gh_matches(con: duckdb.DuckDBPyConnection, query: Query,
               lookback: date, start: date, end: date) -> GhMatches:
    """Match lowercase names once; return the monthly series, top repos, and repo counts.

    Pushes are read from gh_name_month by integer name_id (a semi join, the fast
    path). Each name_id is one (repo_id, repo_name) pair, so a repo counts only
    in the months it had a matching name. The file also carries repo_id, so
    renamed repos group as one without another join. Top repos and
    range_pushes cover start..end. start_repos and end_repos count distinct
    repos with pushes in the 3-month windows behind the start and end averages.
    Names are looked up only for the repos shown; ties at the TOP_N cutoff
    fall back to repo ID.
    """
    condition, params = match_condition(GH_TEXT, query)
    monthly, top, range_pushes, start_repos, end_repos = con.execute(f"""
        WITH matched AS MATERIALIZED (SELECT name_id FROM gh_repo_names WHERE {condition}),
        hits AS MATERIALIZED (
            SELECT g.name_id, g.repo_id, g.month, g.pushes FROM gh_name_month g
            SEMI JOIN matched m ON g.name_id = m.name_id
            WHERE g.month BETWEEN $lookback AND $end),
        per_repo AS MATERIALIZED (
            SELECT repo_id,
                   arg_max(name_id, month) FILTER (WHERE month >= $start) AS name_id,
                   coalesce(sum(pushes) FILTER (WHERE month >= $start), 0) AS pushes,
                   bool_or(pushes > 0 AND month <= $start) AS in_start,
                   bool_or(pushes > 0 AND month >= $end_window) AS in_end
            FROM hits GROUP BY repo_id),
        top AS MATERIALIZED (
            SELECT * FROM per_repo WHERE pushes > 0 ORDER BY pushes DESC, repo_id LIMIT {TOP_N})
        SELECT
            (SELECT list({{'month': month, 'pushes': pushes}})
               FROM (SELECT month, sum(pushes) AS pushes FROM hits GROUP BY month)),
            (SELECT list({{'name': n.repo_name, 'pushes': t.pushes}}
                         ORDER BY t.pushes DESC, n.repo_name)
               FROM top t JOIN gh_repo_names n ON n.name_id = t.name_id),
            (SELECT coalesce(sum(pushes), 0) FROM per_repo),
            (SELECT count(*) FILTER (WHERE in_start) FROM per_repo),
            (SELECT count(*) FILTER (WHERE in_end) FROM per_repo)
    """, {**params, "lookback": lookback, "start": start, "end": end,
          "end_window": add_months(end, -2)}).fetchone()
    return GhMatches(
        monthly={row["month"]: int(row["pushes"]) for row in monthly or []},
        top_repos=tuple(RepoMatch(name=r["name"], pushes=int(r["pushes"]),
                                  url=f"https://github.com/{r['name']}") for r in top or []),
        range_pushes=int(range_pushes),
        start_repos=start_repos,
        end_repos=end_repos)


def gh_monthly_matches(con: duckdb.DuckDBPyConnection, query: Query,
                       start: date, end: date) -> dict[date, int]:
    """Matched GitHub pushes per month, start to end inclusive; months with none are absent."""
    return gh_matches(con, query, start, start, end).monthly
```

- [ ] **Step 4: Run them, then the suite, and commit**

Run: `python -m pytest tests/test_search.py -q`, expecting 37 passed. The sync guard must still pass.
Then run `python -m pytest -q`, expecting 110 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Return top repos and window repo counts from one combined query"
```

---

### Task 6: `search()` returns the lists, share, repo counts, and new notes

**Files:**
- Modify: `core/search.py`
- Modify: `tests/test_search.py`

**Interfaces:**
- Consumes: `hn_matches`, `gh_matches`, `StoryMatch`, `RepoMatch` (Tasks 4–5).
- Produces:
  - `MIN_REPOS = 30` and `CONCENTRATION = 0.5`.
  - New `SearchResult` fields, appended after `gh_end_pushes`: `gh_start_repos: int`, `gh_end_repos: int`, `top_stories: tuple[StoryMatch, ...]`, `top_repos: tuple[RepoMatch, ...]`, `top_repo_share: float | None`.
  - Notes, in this order after the existing ones:
    - **Rough code:** `"Code growth is rough: it rests on fewer than 30 GitHub repos at the start or end of the range. Try a wider range or more terms."`, when `gh_index` exists, its last value isn't 0, and `min(gh_start_repos, gh_end_repos) < 30`. When code has vanished by the end, the existing "No GitHub matches at the end" note already covers it, so the rough note would only duplicate it.
    - **Concentration:** `f"{share:.0%} of matched GitHub pushes come from one repo, {name}. This trend may reflect one project, not the whole field."`, when the share is above 0.5.

- [ ] **Step 1: Spread test pushes over 40 repos (behavior-neutral)**

Today's `ros_pushes` makes one repo, so every existing search test would trip the new code notes. Spread it over 40 repos, and scale the GitHub totals and expected pushes by the same factor; shares are unchanged. Run this from the repo root:

```bash
python - <<'EOF'
import pathlib, re
f = pathlib.Path("tests/test_search.py"); s = f.read_text()
old_helper = '''def ros_pushes(counts: dict) -> list:
    """One matching repo with the given pushes per month."""
    return [(1, "acme/ros", m, n) for m, n in counts.items()]'''
new_helper = '''REPOS = 40   # enough repos that the code rules (thin, concentrated) don't fire by accident


def ros_pushes(counts: dict, repos: int = REPOS) -> list:
    """`repos` matching repos, each with the given pushes per month."""
    return [(i, f"acme/ros-{i}", m, n) for i in range(1, repos + 1) for m, n in counts.items()]'''
assert s.count(old_helper) == 1; s = s.replace(old_helper, new_helper)
n1 = s.count("gh_totals=flat_totals(ALL_2020, 1000)")
s = s.replace("gh_totals=flat_totals(ALL_2020, 1000)", "gh_totals=flat_totals(ALL_2020, 1000 * REPOS)")
n2 = s.count("gh_totals=flat_totals(d[1:], 1000)")
s = s.replace("gh_totals=flat_totals(d[1:], 1000)", "gh_totals=flat_totals(d[1:], 1000 * REPOS)")
for old, new in [("(mar.hn_stories, mar.gh_pushes) == (30, 10)", "(mar.hn_stories, mar.gh_pushes) == (30, 10 * REPOS)"),
                 ("(2, 5), (0, 0), (0, 0), (0, 0), (0, 0), (2, 5)]", "(2, 5 * REPOS), (0, 0), (0, 0), (0, 0), (0, 0), (2, 5 * REPOS)]"),
                 ("(r.gh_start_pushes, r.gh_end_pushes) == (30, 45)", "(r.gh_start_pushes, r.gh_end_pushes) == (30 * REPOS, 45 * REPOS)")]:
    assert s.count(old) == 1, old; s = s.replace(old, new)
f.write_text(s); print("gh totals replaced:", n1, n2)
EOF
```

The `ALL_2020` count depends on how many tests use it; `d[1:]` should be 2. Then run `python -m pytest -q` and expect 110 passed.

- [ ] **Step 2: Write the failing tests**

In `tests/test_search.py`:

(a) Point the mid-search swap test at the new function. In `test_files_swapped_during_a_search_are_refused`, replace `real_gh = core.search.gh_monthly_matches` with `real_gh = core.search.gh_matches`, and `monkeypatch.setattr(core.search, "gh_monthly_matches", gh_then_swap)` with `monkeypatch.setattr(core.search, "gh_matches", gh_then_swap)`.

(b) Append:

```python
ROUGH_CODE = ("Code growth is rough: it rests on fewer than 30 GitHub repos at the start or "
              "end of the range. Try a wider range or more terms.")


def repos_with_pushes(n_repos: int, pushes: int, first_id: int = 1) -> list:
    return [(i, f"acme/ros-{i}", m, pushes) for i in range(first_id, first_id + n_repos)
            for m in ALL_2020]


def search_with_repos(make_data, repo_months):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}), repo_months=repo_months,
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 100_000))
    return search("ros", MAR, AUG, con)


def test_one_repo_over_half_of_pushes_gets_a_concentration_note(make_data):
    r = search_with_repos(make_data, repos_with_pushes(40, 1) +
                          [(99, "acme/ros-big", m, 100) for m in ALL_2020])
    assert r.top_repo_share == pytest.approx(100 / 140)
    assert ("71% of matched GitHub pushes come from one repo, acme/ros-big. "
            "This trend may reflect one project, not the whole field.") in r.notes


def test_exactly_half_from_one_repo_is_not_flagged(make_data):
    r = search_with_repos(make_data, repos_with_pushes(40, 1) +
                          [(99, "acme/ros-big", m, 40) for m in ALL_2020])
    assert r.top_repo_share == pytest.approx(0.5)
    assert not any("come from one repo" in n for n in r.notes)


def test_few_repos_label_code_growth_rough(make_data):
    r = search_with_repos(make_data, repos_with_pushes(5, 10))
    assert (r.gh_start_repos, r.gh_end_repos) == (5, 5)
    assert ROUGH_CODE in r.notes


def test_thirty_repos_in_each_window_is_not_rough(make_data):
    r = search_with_repos(make_data, repos_with_pushes(30, 10))
    assert (r.gh_start_repos, r.gh_end_repos) == (30, 30)
    assert ROUGH_CODE not in r.notes


def test_search_returns_the_what_matched_lists(make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}) + [("ros launch", JUN, 50)],
                    repo_months=repos_with_pushes(40, 1) + [(99, "acme/ros-big", m, 3) for m in ALL_2020],
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 100_000))
    r = search("ros", MAR, AUG, con)
    assert (len(r.top_stories), len(r.top_repos)) == (20, 20)
    assert r.top_stories[0].title == "ros launch"
    assert (r.top_repos[0].name, r.top_repos[0].url) == ("acme/ros-big", "https://github.com/acme/ros-big")
```

- [ ] **Step 3: Run them to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected: 5 failed (the new tests, with `AttributeError` on `top_repo_share`, `gh_start_repos` or `top_stories`), 37 passed. The updated swap test still passes, because `search()` reaches `gh_matches` through the `gh_monthly_matches` wrapper; after Step 4 it calls `gh_matches` directly.

- [ ] **Step 4: Write the implementation**

In `core/search.py`:

(a) Below `TOP_N = 20`, add:

```python
# Code growth resting on fewer distinct repos than this in its start or end
# window is labeled rough; a top repo with more than this share of matched
# pushes gets a concentration note (decided Oct 7; spec section 2).
MIN_REPOS = 30
CONCENTRATION = 0.5
```

(b) Append these fields to `SearchResult`, after `gh_end_pushes: int`:

```python
    gh_start_repos: int
    gh_end_repos: int
    # What matched (spec section 2): top stories and repos in start..end.
    top_stories: tuple[StoryMatch, ...]
    top_repos: tuple[RepoMatch, ...]
    top_repo_share: float | None
```

(c) In `search()`, replace

```python
    hn_matches = hn_monthly_matches(con, query, lookback, end)
    gh_matches = gh_monthly_matches(con, query, lookback, end)
```

with

```python
    hn = hn_matches(con, query, lookback, start, end)
    gh = gh_matches(con, query, lookback, start, end)
    hn_monthly, gh_monthly = hn.monthly, gh.monthly
```

Then, within `search()` only, rename every remaining use of the local names `hn_matches` and `gh_matches` (the `.get(...)` calls and the `shares(...)` arguments) to `hn_monthly` and `gh_monthly`.

(d) In `search()`, after the rough-talk note block, add:

```python
    # Skipped when code vanished by the end: that note already says it.
    if gh_index is not None and gh_index[-1] != 0 and min(gh.start_repos, gh.end_repos) < MIN_REPOS:
        notes.append(f"Code growth is rough: it rests on fewer than {MIN_REPOS} GitHub repos "
                     "at the start or end of the range. Try a wider range or more terms.")
    top_share = gh.top_repos[0].pushes / gh.range_pushes if gh.top_repos else None
    if top_share is not None and top_share > CONCENTRATION:
        notes.append(f"{top_share:.0%} of matched GitHub pushes come from one repo, "
                     f"{gh.top_repos[0].name}. This trend may reflect one project, "
                     "not the whole field.")
```

(e) In the `SearchResult(...)` call, after `gh_end_pushes=...`, add:

```python
        gh_start_repos=gh.start_repos,
        gh_end_repos=gh.end_repos,
        top_stories=hn.top_stories,
        top_repos=gh.top_repos,
        top_repo_share=top_share,
```

(f) Update the module docstring's second paragraph to:

```python
Build steps 2–4: matching (HN titles; GitHub repo names in each month),
monthly metrics with headline tiles and notes, the what-matched lists, and
build-ID checks on every search.
```

- [ ] **Step 5: Run them to verify they pass**

Run: `python -m pytest tests/test_search.py -q`
Expected: 42 passed.

- [ ] **Step 6: Mutation check**

Replace each whole line, run `python -m pytest tests/test_search.py -q`, confirm a failure, then restore. Check `shasum` before and after.

1. `top_share > CONCENTRATION` → `top_share >= CONCENTRATION`. Expected failure: `test_exactly_half_from_one_repo_is_not_flagged`.
2. `min(gh.start_repos, gh.end_repos) < MIN_REPOS` → `<=`. Expected failure: `test_thirty_repos_in_each_window_is_not_rough`.
4. Drop `gh_index[-1] != 0 and` from the rough-code condition. Expected failure: `test_code_vanishing_at_the_end_gives_no_signal_with_a_note`, whose notes would gain a duplicate rough-code note.
3. In `gh_matches`, `bool_or(pushes > 0 AND month <= $start) AS in_start,` → `bool_or(month <= $start) AS in_start,`. Expected failure: `test_repo_counts_cover_the_windows_behind_the_averages`.

- [ ] **Step 7: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: 115 passed.

```bash
git add core/search.py tests/test_search.py
git commit -m "Add what-matched lists, concentration, and rough code notes to search()"
```

---

### Task 7: Rebuild real data, compare, benchmark, docs

**Files:**
- Create (scratchpad only): `<scratchpad>/compare_4b.py`
- Rebuilt (gitignored): `data/hn_stories.parquet`, `data/hn_totals.parquet`, `data/gh_repo_names.parquet`, `data/gh_name_month.parquet`
- Modify: `CLAUDE.md`

**Interfaces:**
- Consumes: everything above, plus `baseline_4b.json` (Task 1).

- [ ] **Step 1: Rebuild**

Run `python -m pipeline.hn_combine`. Expected: `4,788,280 stories across 238 months`, and the same flagged months.
Run `python -m pipeline.build_gh_names`. Expected: 21,942,538 and 90,228,165 rows.

- [ ] **Step 2: Compare against the baseline**

Write `<scratchpad>/compare_4b.py`:

```python
"""Compare step-4b results with the pre-4b baseline.

GitHub numbers must be identical. HN numbers may change only through title
cleanup (reported). Notes from before must still appear (new notes are expected).
"""
import json
import sys
from dataclasses import asdict
from datetime import date

from core.search import open_data, search

with open(sys.argv[1]) as fh:
    before = json.load(fh)
con = open_data()
gh_fields = ("gh_pushes", "gh_share", "gh_avg", "gh_index")
gh_diff, hn_changes, lost_notes, new_notes = [], [], [], []
for key, b in before.items():
    terms, start, end = key.split(" | ")
    a = json.loads(json.dumps(asdict(search(terms, date.fromisoformat(start),
                                            date.fromisoformat(end), con)), default=str))
    same_gh = all(rb[f] == ra[f] for rb, ra in zip(b["months"], a["months"]) for f in gh_fields)
    same_gh &= all(b[f] == a[f] for f in ("gh_growth", "gh_start_pushes", "gh_end_pushes"))
    if not same_gh:
        gh_diff.append(key)
    hb, ha = (sum(r["hn_stories"] for r in x["months"]) for x in (b, a))
    if hb != ha:
        hn_changes.append(f"{key}: {hb} -> {ha} stories")
    if set(b["notes"]) - set(a["notes"]):
        lost_notes.append(f"{key}: {sorted(set(b['notes']) - set(a['notes']))}")
    for n in sorted(set(a["notes"]) - set(b["notes"])):
        new_notes.append(f"{key}: {n}")
print(f"compared {len(before)}; GitHub differences: {gh_diff or 'none'}")
print("HN story-count changes (title cleanup):", *hn_changes or ["none"], sep="\n  ")
print("Lost notes:", *lost_notes or ["none"], sep="\n  ")
print("New notes:", *new_notes or ["none"], sep="\n  ")
```

Run: `PYTHONPATH=. python <scratchpad>/compare_4b.py <scratchpad>/baseline_4b.json`

Expected:
- `GitHub differences: none`.
- HN story-count changes, if any, are small and explainable by decoded entities or soft hyphens.
- New notes appear for concentrated or thin GitHub searches. Edge AI and `bun` from Jan 2020 should get the concentration note, and `bun` the rough-code note.

A lost note is acceptable only if it's a rough-talk note that flipped because of a story-count change listed above. Any GitHub difference is a finding: stop and debug.

- [ ] **Step 3: Benchmark**

Run: `python -m pipeline.benchmark_search`
Expected: about 0.5–0.7 s at default threads and about 2.2–2.6 s at 2 threads (4a was about 0.5 s and 2.0 s; the spike measured +0.4 s at 2 threads for the top lists). Record the numbers for the PR.

- [ ] **Step 4: Docs and commit**

In `CLAUDE.md`:
- In the `gh_repo_names.parquet and gh_name_month.parquet` bullet, change "(integer name IDs, lowercase names, pushes by name per month)" to "(integer name IDs, lowercase names, pushes by name and repo per month)".
- Replace the Week 2 status bullet with:

```markdown
- **Week 2 (started early, Oct 7).** Done: HN data; search design spec;
  search engine build steps 1–4 (`core/query.py`, `core/metrics.py`,
  `core/search.py`): matching, metrics and tiles, rough and concentration
  notes, what-matched lists, about 0.5 s per search on the laptop, and
  build-ID checks. Next: bare-bones Streamlit prototype on the laptop
  (Week 3 work pulled forward, user's choice Oct 7), then the Week 3 app
  and the 3-person user test.
```

Run: `python -m pytest -q`
Expected: 115 passed.

```bash
git add CLAUDE.md
git commit -m "Update status after completing the search engine"
```
