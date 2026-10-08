# Automated Repos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Search leaves out automated GitHub repos by default (from both a topic's pushes and the GitHub totals), says what it left out, and one toggle on the page puts them back.

**Architecture:**
- `pipeline/build_gh_names.py` flags each repo as automated (median month > 300 pushes per contributor) in `gh_repo_names.parquet`. It also writes `gh_automated_month.parquet` (automated pushes per month), stamped with the same build ID as the other two files.
- `core/search.py` filters flagged repos inside the one GitHub match, subtracts automated pushes from `gh_totals`, and reports the matched automated repos. `include_automated=True` reproduces today's numbers exactly.
- The page shows one disclosure line plus a toggle.

**Tech Stack:** Python 3.12 (`.venv`), DuckDB 1.5, Streamlit 1.65, pytest 9.

**Spec:** `docs/specs/2026-10-08-automated-repos-design.md`

## Global Constraints

- Threshold: `AUTOMATED_PUSHES_PER_CONTRIBUTOR = 300`, in `pipeline/build_gh_names.py`. A repo is automated when the median, over its months with `pushes > 0 AND contributors > 0`, of `pushes / contributors` is **more than** 300. The flag is per `repo_id`, the same on every name; the (NULL, NULL) row is `false`.
- Default `include_automated=False` everywhere: `search()`, `gh_matches()`, `monthly_totals()`.
- `include_automated=True` must give exactly today's numbers. Task 4 proves it on real data.
- HN numbers never change.
- GitHub names are matched once per search, never in a second regex pass.
- User text reaches DuckDB only as parameters. Module constants (`TOP_N`, `AUTOMATED_NAMES`, the threshold) may be written into SQL text.
- Page wording, exactly:
  - "Left out {N} automated repo(s) ({share} of matched pushes), such as {names}. These are pushed by scripts, not people."
  - "Including …" when the toggle is on.
  - "1 automated repo" in the singular.
  - Use ":" instead of "such as" when every repo is named.
  - A share below 1% reads "under 1%".
  - Toggle label: "Include automated repos".
- Tests use tiny Parquet files in `tmp_path`, never `data/`. Run `python -m pytest -q` before every commit that touches `core/`.
- Rebuilding `data/` only through `python -m pipeline.build_gh_names`. No BigQuery.
- Run commands from the repo root after `source .venv/bin/activate`. Commit messages are short and imperative and end with the `Co-Authored-By` trailer.

## Review Focus

Inputs or conditions the spec implies but doesn't spell out, most likely first. Each has a test in the task named.

1. **An automated repo active only in the lookback months** (the two months before the start) must not be counted or named in the disclosure. Task 2 (`test_automated_facts_cover_only_the_range`).
2. **A renamed automated repo** counts once, under its latest matching name. Task 2 (`test_renamed_automated_repo_counts_once_under_its_latest_name`).
3. **Data built before this change** (no `gh_automated_month.parquet`) must raise a DuckDB error, which the page shows as "can't be read… rebuild them", never a traceback. Task 2 (`test_data_built_before_automated_flags_is_refused`).
4. **A tiny automated share** (0.4%) must read "under 1%", not "0%". Task 3 (`test_automated_note_says_under_one_percent`).
5. **Toggle on, then a search with no automated repos** must show no disclosure and no error. Task 3 (`test_automated_repos_are_disclosed_and_can_be_included`).

---

### Task 1: Baseline, then flag automated repos at build time

**Files:**
- Modify: `pipeline/build_gh_names.py`
- Test: `tests/test_build_gh_names.py`
- Scratch (not committed): `<scratchpad>/baseline.py`, `<scratchpad>/baseline.pkl`

**Interfaces:**
- Produces:
  - `AUTOMATED_PUSHES_PER_CONTRIBUTOR = 300` and `AUTOMATED_MONTH_PATH = DATA_DIR / "gh_automated_month.parquet"`
  - `build_names(repo_month: Path, names: Path, name_month: Path, automated_month: Path | None = None) -> str`. With `None`, it writes `gh_automated_month.parquet` next to `names`. Existing three-argument callers keep working.
  - `gh_repo_names.parquet` columns: `name_id, repo_id, repo_name, name_lc, automated`
  - `gh_automated_month.parquet` columns: `month DATE, pushes BIGINT`. Months without automated pushes are absent; the file may have zero rows.

- [ ] **Step 1: Save today's results before changing anything**

Write `<scratchpad>/baseline.py`:

```python
"""Save today's results for the benchmark searches (full window and the app's default range)."""
import pickle, sys
from dataclasses import asdict
from datetime import date
from core.search import FIRST_MONTH, LAST_MONTH, open_data, search
from pipeline.benchmark_search import SEARCHES

con = open_data()
out = {(terms, start): asdict(search(terms, start, LAST_MONTH, con))
       for terms in SEARCHES for start in (FIRST_MONTH, date(2020, 1, 1))}
with open(sys.argv[1], "wb") as f:
    pickle.dump(out, f)
print(f"saved {len(out)} results")
```

Run: `PYTHONPATH="$PWD" python <scratchpad>/baseline.py <scratchpad>/baseline.pkl`
Expected: `saved 16 results`.

- [ ] **Step 2: Write the failing tests**

Append to `tests/test_build_gh_names.py`:

```python
AUTOMATED_ROWS = [
    (1, "acme/status", JAN, 700, 0, 2),        # 350 per contributor
    (1, "acme/status-page", FEB, 900, 0, 1),   # renamed; 900 per contributor
    (1, "acme/status-page", MAR, 10, 0, 2),    # 5; median of 350, 900, 5 is 350 > 300
    (2, "acme/llvm", JAN, 2000, 0, 2),         # one spike month (1000)...
    (2, "acme/llvm", FEB, 10, 0, 2),
    (2, "acme/llvm", MAR, 12, 0, 2),           # ...but the median is 6
    (3, "acme/edge", JAN, 600, 0, 2),          # exactly 300: not more than 300
    (4, "acme/quiet", JAN, 0, 1, 1),           # PR-only month: ignored
    (4, "acme/quiet", FEB, 4, 0, 2),
]


def build_automated(tmp_path, write_parquet):
    repo_month = tmp_path / "gh_repo_month.parquet"
    write_parquet(repo_month, REPO_MONTH_SCHEMA, AUTOMATED_ROWS)
    names = tmp_path / "gh_repo_names.parquet"
    build_names(repo_month, names, tmp_path / "gh_name_month.parquet")
    return names, tmp_path / "gh_automated_month.parquet"


def test_automated_flag_is_set_per_repo_on_every_name(tmp_path, write_parquet):
    names, _ = build_automated(tmp_path, write_parquet)
    rows = duckdb.execute("SELECT repo_name, automated FROM read_parquet(?) ORDER BY ALL",
                          [str(names)]).fetchall()
    assert rows == [("acme/edge", False), ("acme/llvm", False), ("acme/quiet", False),
                    ("acme/status", True), ("acme/status-page", True)]


def test_automated_month_file_sums_automated_pushes(tmp_path, write_parquet):
    _, automated_month = build_automated(tmp_path, write_parquet)
    rows = duckdb.execute("SELECT month, pushes FROM read_parquet(?) ORDER BY month",
                          [str(automated_month)]).fetchall()
    assert rows == [(JAN, 700), (FEB, 900), (MAR, 10)]


def test_automated_month_file_is_written_when_nothing_is_automated(tmp_path, write_parquet):
    build(tmp_path, write_parquet)
    path = tmp_path / "gh_automated_month.parquet"
    assert duckdb.execute("SELECT count(*) FROM read_parquet(?)", [str(path)]).fetchone() == (0,)
```

Then replace `test_both_files_share_a_new_build_id_each_build` with:

```python
def test_all_three_files_share_a_new_build_id_each_build(tmp_path, write_parquet):
    first, repo_month, names, name_month = build(tmp_path, write_parquet)
    automated_month = tmp_path / "gh_automated_month.parquet"
    assert build_id_of(names) == build_id_of(name_month) == build_id_of(automated_month) == first
    second = build_names(repo_month, names, name_month)
    assert second != first
    assert build_id_of(names) == build_id_of(name_month) == build_id_of(automated_month) == second
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `python -m pytest tests/test_build_gh_names.py -q`
Expected: 4 failures. Duckdb can't find column `automated` or file `gh_automated_month.parquet`. The 2 existing tests still pass.

- [ ] **Step 4: Implement in `pipeline/build_gh_names.py`**

Change the module docstring's first lines to say three files and add the third:

```python
"""Build the three search-ready GitHub files from data/gh_repo_month.parquet.

- gh_repo_names.parquet: one row per distinct (repo_id, repo_name), with an
  integer name_id, a lowercased copy (name_lc) for matching, and an
  `automated` flag (the same for every name of a repo).
- gh_name_month.parquet: pushes per name_id per month, with repo_id so search
  can group renamed repos without another join.
- gh_automated_month.parquet: pushes per month from automated repos, so search
  can leave them out of the GitHub totals too.
```

Keep the rest of the docstring, but change "Both files carry" to "All three files carry".

Add the constants under `NAME_MONTH_PATH`:

```python
AUTOMATED_MONTH_PATH = DATA_DIR / "gh_automated_month.parquet"
# A repo is automated when its median month (months with pushes) has more than
# this many pushes per contributor (docs/specs/2026-10-08-automated-repos-design.md).
# Humans don't work this way: 20 famous projects have medians of 1 to 31.
AUTOMATED_PUSHES_PER_CONTRIBUTOR = 300
```

Replace `build_names` with:

```python
def build_names(repo_month: Path, names: Path, name_month: Path,
                automated_month: Path | None = None) -> str:
    """Write the three search files from repo_month, stamped with one new build ID; return it.

    automated_month defaults to gh_automated_month.parquet next to `names`.
    """
    automated_month = automated_month or names.with_name(AUTOMATED_MONTH_PATH.name)
    build_id = uuid.uuid4().hex
    options = f"FORMAT parquet, COMPRESSION zstd, KV_METADATA {{build_id: '{build_id}'}}"
    con = duckdb.connect()
    con.execute(f"""
        CREATE TEMP TABLE automated AS
        SELECT repo_id,
               median(pushes / contributors) > {AUTOMATED_PUSHES_PER_CONTRIBUTOR} AS automated
        FROM read_parquet(?) WHERE pushes > 0 AND contributors > 0 GROUP BY repo_id
    """, [str(repo_month)])
    con.execute(f"""
        COPY (SELECT row_number() OVER () AS name_id, r.repo_id, r.repo_name,
                     lower(r.repo_name) AS name_lc, coalesce(a.automated, false) AS automated
              FROM (SELECT DISTINCT repo_id, repo_name FROM read_parquet(?)) r
              LEFT JOIN automated a ON a.repo_id = r.repo_id)
        TO {sql_path(names)} ({options})
    """, [str(repo_month)])
    # IS NOT DISTINCT FROM keeps the index's (NULL, NULL) repo row joined.
    con.execute(f"""
        COPY (SELECT n.name_id, n.repo_id, g.month, g.pushes
              FROM read_parquet(?) g JOIN read_parquet(?) n
                ON g.repo_id IS NOT DISTINCT FROM n.repo_id
               AND g.repo_name IS NOT DISTINCT FROM n.repo_name
              ORDER BY g.month)
        TO {sql_path(name_month)} ({options})
    """, [str(repo_month), str(names)])
    con.execute(f"""
        COPY (SELECT g.month, sum(g.pushes)::BIGINT AS pushes
              FROM read_parquet(?) g JOIN automated a ON a.repo_id = g.repo_id
              WHERE a.automated GROUP BY g.month ORDER BY g.month)
        TO {sql_path(automated_month)} ({options})
    """, [str(repo_month)])
    return build_id
```

In `main()`, change `for path in (NAMES_PATH, NAME_MONTH_PATH):` to `for path in (NAMES_PATH, NAME_MONTH_PATH, AUTOMATED_MONTH_PATH):`, and change its docstring to "Build all three files from the local GitHub index and report their sizes."

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_build_gh_names.py -q`
Expected: 6 passed.

Then: `python -m pytest -q`
Expected: 143 passed. Search ignores the new column and file until Task 2, so nothing else changes.

- [ ] **Step 6: Commit**

```bash
git add pipeline/build_gh_names.py tests/test_build_gh_names.py
git commit -m "Flag automated repos and total their pushes at build time

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: Search leaves out automated repos by default

**Files:**
- Modify: `core/search.py`, `app/streamlit_app.py` (one SQL line: the renamed `build_ids` column)
- Test: `tests/test_search.py`

**Interfaces:**
- Consumes: Task 1's `automated` column, `gh_automated_month.parquet`, and `build_names` default path.
- Produces (used by Task 3):
  - `search(terms, start, end, con=None, include_automated: bool = False) -> SearchResult`
  - New `SearchResult` fields, appended after `top_repo_share`, in this order: `include_automated: bool`, `automated_repos: int`, `automated_share: float | None`, `automated_names: tuple[str, ...]`
  - `gh_matches(con, query, lookback, start, end, include_automated: bool = False) -> GhMatches`, with new `GhMatches` fields `automated_repos: int`, `automated_pushes: int`, `automated_names: tuple[str, ...]`, `all_range_pushes: int`
  - `monthly_totals(con, start, end, include_automated: bool = False)`
  - `BUILD_GROUPS` replaces `BUILD_PAIRS`. The `build_ids` view's columns are `file_group, files, build_id`.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_search.py` (after `test_thirty_stories_in_each_window_is_not_rough`):

```python
BOT_TOTALS = flat_totals(ALL_2020, 10 * REPOS + 4000 + 6000)   # humans + bot + everything else


def bot_pushes(counts: dict, repo_id: int = 999, name: str = "acme/ros-bot") -> list:
    """One automated repo: 2 contributors (the fixture's), so 4000 pushes is 2000 each."""
    return [(repo_id, name, m, n) for m, n in counts.items()]


def bot_data(make_data):
    return make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                     repo_months=ros_pushes({m: 10 for m in ALL_2020})
                     + bot_pushes({m: 4000 for m in ALL_2020}),
                     hn_totals=flat_totals(ALL_2020, 100), gh_totals=BOT_TOTALS)


def test_automated_repos_are_left_out_by_default(make_data):
    result = search("ros", MAR, AUG, bot_data(make_data))
    mar = result.months[0]
    assert mar.gh_pushes == 10 * REPOS
    assert mar.gh_share == pytest.approx(10 * REPOS / (10 * REPOS + 6000))  # bot left out of totals
    assert "acme/ros-bot" not in [r.name for r in result.top_repos]
    assert result.include_automated is False
    assert (result.automated_repos, result.automated_names) == (1, ("acme/ros-bot",))
    assert result.automated_share == pytest.approx(4000 / (4000 + 10 * REPOS))


def test_including_automated_repos_restores_every_push(make_data):
    result = search("ros", MAR, AUG, bot_data(make_data), include_automated=True)
    mar = result.months[0]
    assert mar.gh_pushes == 10 * REPOS + 4000
    assert mar.gh_share == pytest.approx((10 * REPOS + 4000) / (10 * REPOS + 10000))
    assert result.top_repos[0].name == "acme/ros-bot"
    assert result.include_automated is True
    assert (result.automated_repos, result.automated_names) == (1, ("acme/ros-bot",))


def test_automated_names_are_the_top_three_by_pushes(make_data):
    bots = [row for i in range(1, 5)
            for row in bot_pushes({m: 1000 * i for m in ALL_2020}, 900 + i, f"acme/ros-bot{i}")]
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({m: 10 for m in ALL_2020}) + bots,
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 100000))
    result = search("ros", MAR, AUG, con)
    assert result.automated_repos == 4
    assert result.automated_names == ("acme/ros-bot4", "acme/ros-bot3", "acme/ros-bot2")


def test_automated_facts_cover_only_the_range(make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({m: 10 for m in ALL_2020})
                    + bot_pushes({JAN: 4000, FEB: 4000}),               # lookback months only
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=BOT_TOTALS)
    result = search("ros", MAR, AUG, con)
    assert (result.automated_repos, result.automated_share, result.automated_names) == (0, 0.0, ())


def test_renamed_automated_repo_counts_once_under_its_latest_name(make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({m: 10 for m in ALL_2020})
                    + bot_pushes({m: 4000 for m in ALL_2020[:5]})
                    + bot_pushes({m: 4000 for m in ALL_2020[5:]}, name="acme/ros-agent"),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=BOT_TOTALS)
    result = search("ros", MAR, AUG, con)
    assert (result.automated_repos, result.automated_names) == (1, ("acme/ros-agent",))


def test_no_matched_pushes_means_no_automated_share(make_data):
    con = make_data(repo_months=[(1, "acme/other", JAN, 5)],
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000))
    result = search("ros", MAR, AUG, con)
    assert (result.automated_repos, result.automated_share, result.automated_names) == (0, None, ())


def test_automated_file_from_another_build_is_refused(tmp_path, make_data):
    make_data(repo_months=[(1, "acme/ros", JAN, 1)])
    old = (tmp_path / "gh_automated_month.parquet").read_bytes()
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    (tmp_path / "gh_automated_month.parquet").write_bytes(old)
    with pytest.raises(RuntimeError, match="python -m pipeline.build_gh_names"):
        open_data(tmp_path)


def test_data_built_before_automated_flags_is_refused(tmp_path, make_data):
    make_data(repo_months=[(1, "acme/ros", JAN, 1)])
    (tmp_path / "gh_automated_month.parquet").unlink()
    with pytest.raises(duckdb.IOException):
        open_data(tmp_path)
```

(`test_automated_facts_cover_only_the_range` expects share `0.0`: there are matched human pushes but no automated ones in range.)

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_search.py -q`
Expected:
- The 8 new tests fail: `search()` has no `include_automated`, `SearchResult` has no `automated_repos`, and the swap and missing-file tests don't raise.
- The old tests still pass.

- [ ] **Step 3: Implement in `core/search.py`**

Replace `VIEWS` and `BUILD_PAIRS`:

```python
VIEWS = ("hn_stories", "hn_totals", "gh_repo_names", "gh_name_month", "gh_automated_month",
         "gh_totals")
# File groups that must come from one build, and the command that rebuilds each.
BUILD_GROUPS = {
    ("gh_repo_names", "gh_name_month", "gh_automated_month"): "python -m pipeline.build_gh_names",
    ("hn_stories", "hn_totals"): "python -m pipeline.hn_combine",
}
```

Add after `CONCENTRATION = 0.5`:

```python
# How many automated repos the page names (docs/specs/2026-10-08-automated-repos-design.md).
AUTOMATED_NAMES = 3
```

In `open_data`, replace the `parts` loop:

```python
    parts = []
    for group in BUILD_GROUPS:
        files = ", ".join(_sql_path(data_dir / f"{view}.parquet") for view in group)
        parts.append(f"SELECT '{group[0]}' AS file_group, {len(group)} AS files, "
                     f"decode(value) AS build_id FROM parquet_kv_metadata([{files}]) "
                     "WHERE decode(key) = 'build_id'")
```

and change its docstring's "if paired files" to "if grouped files".

Replace `check_builds`'s body (keep its docstring, changing "each file pair" to "each file group"):

```python
    ok = dict(con.execute(
        "SELECT file_group, count(*) = any_value(files) AND count(DISTINCT build_id) = 1 "
        "FROM build_ids GROUP BY file_group").fetchall())
    for group, command in BUILD_GROUPS.items():
        if not ok.get(group[0]):
            files = ", ".join(f"{view}.parquet" for view in group)
            raise RuntimeError(f"{files} come from different builds "
                               f"(or predate build IDs). Rebuild them: {command}")
```

Add the four fields to `GhMatches`, after `end_repos`:

```python
    # Matched automated repos in start..end, whether or not they're included,
    # and every matched push in start..end (for the automated share).
    automated_repos: int
    automated_pushes: int
    automated_names: tuple[str, ...]
    all_range_pushes: int
```

Replace `gh_matches`:

```python
def gh_matches(con: duckdb.DuckDBPyConnection, query: Query,
               lookback: date, start: date, end: date,
               include_automated: bool = False) -> GhMatches:
    """Match lowercase names once; return the monthly series, top repos, and repo counts.

    Pushes are read from gh_name_month by integer name_id. Each name_id is one
    (repo_id, repo_name) pair, so a repo counts only in the months it had a
    matching name. The file also carries repo_id, so renamed repos group as
    one without another join. Automated repos (flagged at build time) are
    left out unless include_automated; the automated_* facts describe the
    matched automated repos in start..end either way. Top repos and
    range_pushes cover start..end. start_repos and end_repos count distinct
    repos with pushes in the 3-month windows behind the start and end averages.
    Names are looked up only for the repos shown; ties at the TOP_N cutoff
    fall back to repo ID.
    """
    condition, params = match_condition(GH_TEXT, query)
    (monthly, top, range_pushes, start_repos, end_repos, automated_repos, automated_pushes,
     automated_names, all_range_pushes) = con.execute(f"""
        WITH matched AS MATERIALIZED (
            SELECT name_id, automated FROM gh_repo_names WHERE {condition}),
        all_hits AS MATERIALIZED (
            SELECT g.name_id, g.repo_id, g.month, g.pushes, m.automated FROM gh_name_month g
            JOIN matched m ON g.name_id = m.name_id
            WHERE g.month BETWEEN $lookback AND $end),
        hits AS MATERIALIZED (
            SELECT name_id, repo_id, month, pushes FROM all_hits
            WHERE $include_automated OR NOT automated),
        per_repo AS MATERIALIZED (
            SELECT repo_id,
                   arg_max(name_id, month) FILTER (WHERE month >= $start) AS name_id,
                   coalesce(sum(pushes) FILTER (WHERE month >= $start), 0) AS pushes,
                   bool_or(pushes > 0 AND month <= $start) AS in_start,
                   bool_or(pushes > 0 AND month >= $end_window) AS in_end
            FROM hits GROUP BY repo_id),
        top AS MATERIALIZED (
            SELECT * FROM per_repo WHERE pushes > 0 ORDER BY pushes DESC, repo_id LIMIT {TOP_N}),
        auto_repos AS MATERIALIZED (
            SELECT repo_id, arg_max(name_id, month) AS name_id, sum(pushes) AS pushes
            FROM all_hits WHERE automated AND month >= $start
            GROUP BY repo_id HAVING sum(pushes) > 0),
        auto_top AS MATERIALIZED (
            SELECT * FROM auto_repos ORDER BY pushes DESC, repo_id LIMIT {AUTOMATED_NAMES})
        SELECT
            (SELECT list({{'month': month, 'pushes': pushes}})
               FROM (SELECT month, sum(pushes) AS pushes FROM hits GROUP BY month)),
            (SELECT list({{'name': n.repo_name, 'pushes': t.pushes}}
                         ORDER BY t.pushes DESC, n.repo_name)
               FROM top t JOIN gh_repo_names n ON n.name_id = t.name_id),
            (SELECT coalesce(sum(pushes), 0) FROM per_repo),
            (SELECT count(*) FILTER (WHERE in_start) FROM per_repo),
            (SELECT count(*) FILTER (WHERE in_end) FROM per_repo),
            (SELECT count(*) FROM auto_repos),
            (SELECT coalesce(sum(pushes), 0) FROM auto_repos),
            (SELECT list(n.repo_name ORDER BY t.pushes DESC, t.repo_id)
               FROM auto_top t JOIN gh_repo_names n ON n.name_id = t.name_id),
            (SELECT coalesce(sum(pushes), 0) FROM all_hits WHERE month >= $start)
    """, {**params, "lookback": lookback, "start": start, "end": end,
          "end_window": add_months(end, -2), "include_automated": include_automated}).fetchone()
    return GhMatches(
        monthly={row["month"]: int(row["pushes"]) for row in monthly or []},
        top_repos=tuple(RepoMatch(name=r["name"], pushes=int(r["pushes"]),
                                  url=f"https://github.com/{r['name']}") for r in top or []),
        range_pushes=int(range_pushes),
        start_repos=start_repos,
        end_repos=end_repos,
        automated_repos=automated_repos,
        automated_pushes=int(automated_pushes),
        automated_names=tuple(automated_names or ()),
        all_range_pushes=int(all_range_pushes))
```

Change `gh_monthly_matches` to pass nothing new. Its default leaves automated repos out, and its docstring gains: "Automated repos are left out."

Add the four fields to `SearchResult`, after `top_repo_share`:

```python
    # Automated repos (docs/specs/2026-10-08-automated-repos-design.md): whether
    # they're included, and the matched ones in start..end either way.
    include_automated: bool
    automated_repos: int
    automated_share: float | None
    automated_names: tuple[str, ...]
```

Replace `monthly_totals`:

```python
def monthly_totals(con: duckdb.DuckDBPyConnection, start: date, end: date,
                   include_automated: bool = False) -> tuple[dict[date, int], dict[date, int]]:
    """All HN stories and GitHub pushes per month, start to end inclusive.

    GitHub totals leave out automated repos' pushes unless include_automated.
    """
    hn = con.execute("SELECT month, stories FROM hn_totals WHERE month BETWEEN ? AND ?",
                     [start, end]).fetchall()
    gh = con.execute("""
        SELECT t.month, t.pushes - CASE WHEN $include THEN 0 ELSE coalesce(a.pushes, 0) END
        FROM gh_totals t LEFT JOIN gh_automated_month a ON a.month = t.month
        WHERE t.month BETWEEN $start AND $end
    """, {"include": include_automated, "start": start, "end": end}).fetchall()
    return dict(hn), dict(gh)
```

In `search()`:
- Signature: `def search(terms: str, start: date, end: date, con: duckdb.DuckDBPyConnection | None = None, include_automated: bool = False) -> SearchResult:`
- Docstring, add: "Automated GitHub repos are left out of matches and totals unless include_automated."
- `gh = gh_matches(con, query, lookback, start, end, include_automated)`
- `hn_totals, gh_totals = monthly_totals(con, lookback, end, include_automated)`
- In the returned `SearchResult(...)`, after `top_repo_share=top_share,`:

```python
        include_automated=include_automated,
        automated_repos=gh.automated_repos,
        automated_share=(gh.automated_pushes / gh.all_range_pushes
                         if gh.all_range_pushes else None),
        automated_names=gh.automated_names,
```

In `app/streamlit_app.py`'s `build_ids`, change the query to
`"SELECT file_group, build_id FROM build_ids ORDER BY file_group, build_id"`, and its docstring to "The data files' build IDs, read on every search to key the result cache."

- [ ] **Step 4: Run the tests to verify they pass**

`tests/test_view.py` builds a `SearchResult` by hand, so it needs the four new fields. In its `BASE`, after `top_repo_share=None`, add `include_automated=False, automated_repos=0, automated_share=None, automated_names=()`.

Run: `python -m pytest tests/test_search.py -q`, then `python -m pytest -q`.
Expected: all pass (151). If an existing search test fails, a fixture row may have crossed 300 pushes per contributor. Report it with a ledger ruling; don't quietly edit the fixture.

- [ ] **Step 5: Commit**

```bash
git add core/search.py app/streamlit_app.py tests/test_search.py tests/test_view.py
git commit -m "Leave automated repos out of search by default

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: The disclosure line and the toggle

**Files:**
- Modify: `app/view.py`, `app/streamlit_app.py`
- Test: `tests/test_view.py`, `tests/test_app.py`

**Interfaces:**
- Consumes: Task 2's `SearchResult.include_automated`, `automated_repos`, `automated_share`, `automated_names`, and `search(..., include_automated=)`.
- Produces: `view.automated_note(result: SearchResult) -> str | None`; page constant `INCLUDE_KEY = "include_automated"`.

- [ ] **Step 1: Write the failing tests**

In `tests/test_view.py`, add `automated_note` to the `app.view` import (keep alphabetical order). Then append:

```python
def test_automated_note_left_out():
    result = replace(BASE, automated_repos=5, automated_share=0.54,
                     automated_names=("rust-lang/crates.io-index", "acme/a_b", "x/y"))
    assert automated_note(result) == (
        r"Left out 5 automated repos (54% of matched pushes), such as "
        r"rust-lang/crates\.io\-index, acme/a\_b, x/y. These are pushed by scripts, not people.")


def test_automated_note_included_and_singular():
    result = replace(BASE, include_automated=True, automated_repos=1, automated_share=0.54,
                     automated_names=("acme/bot",))
    assert automated_note(result) == (
        "Including 1 automated repo (54% of matched pushes): acme/bot. "
        "These are pushed by scripts, not people.")


def test_automated_note_says_under_one_percent():
    result = replace(BASE, automated_repos=2, automated_share=0.004, automated_names=("a/b", "c/d"))
    assert "(under 1% of matched pushes): a/b, c/d." in automated_note(result)


def test_no_automated_note_when_none_matched():
    assert automated_note(BASE) is None
```

In `tests/test_app.py`, add an automated repo to the `sample_app` fixture's repo list:
`[(1, "ros2/ros2"), (2, "acme/ros_tools")]` becomes the same list plus a third generator for the bot. Replace that `write_parquet(tmp_path / "gh_repo_month.parquet", ...)` call with:

```python
    write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
        (repo_id, name, m, pushes, 0, 2)
        for m in MONTHS
        for repo_id, name, pushes in [(1, "ros2/ros2", 10), (2, "acme/ros_tools", 20),
                                      (3, "acme/ros-status", 700)]])   # 350 each: automated
```

and append:

```python
def automated_caption(at) -> str | None:
    return next((c.value for c in at.caption if "automated" in c.value), None)


def test_automated_repos_are_disclosed_and_can_be_included(sample_app):
    at = sample_app.run()
    at.select_slider[0].set_range(JAN, JUN).run()
    at.text_input[0].input("ros").run()
    assert automated_caption(at).startswith("Left out 1 automated repo")
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert automated_caption(at).startswith("Including 1 automated repo")
    at.text_input[0].input("ros2").run()      # matches no automated repo
    assert not at.exception
    assert automated_caption(at) is None
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_view.py tests/test_app.py -q`
Expected: collection error in `test_view.py`, `ImportError: cannot import name 'automated_note'`. Run `tests/test_app.py` alone: the new test fails because there's no automated caption (`AttributeError: 'NoneType' object has no attribute 'startswith'`). The other app tests pass.

- [ ] **Step 3: Implement**

In `app/view.py`, add after `repo_list`:

```python
def automated_note(result: SearchResult) -> str | None:
    """The line saying which automated repos were left out (or included); None if none matched."""
    count = result.automated_repos
    if not count:
        return None
    verb = "Including" if result.include_automated else "Left out"
    repos = "1 automated repo" if count == 1 else f"{count:,} automated repos"
    share = result.automated_share or 0.0
    shown = "under 1%" if share < 0.01 else f"{share:.0%}"
    names = ", ".join(escape_markdown(name) for name in result.automated_names)
    # "such as" only when some matched automated repos go unnamed.
    joiner = ", such as " if count > len(result.automated_names) else ": "
    return (f"{verb} {repos} ({shown} of matched pushes){joiner}{names}. "
            "These are pushed by scripts, not people.")
```

In `app/streamlit_app.py`:
- Add `INCLUDE_KEY = "include_automated"` under `DATA_ERROR`.
- `cached_search` gains `include_automated: bool` after `end` and passes it on:

```python
@st.cache_data(show_spinner=False)
def cached_search(terms: str, start: date, end: date, include_automated: bool, folder: str,
                  builds: tuple[tuple[str, str], ...]) -> SearchResult:
    """search() on its own cursor. `builds` is unused here; it keys the cache, so a
    data rebuild never serves a stale result (search spec carry-over)."""
    with connection(folder).cursor() as cur:
        return search(terms, start, end, con=cur, include_automated=include_automated)
```

- In `show_result`, right after the notes loop:

```python
    automated = view.automated_note(result)
    if automated is not None:
        st.caption(automated)
        st.toggle("Include automated repos", key=INCLUDE_KEY)
```

- In `main`, before the `try`, add
  `include_automated = st.session_state.get(INCLUDE_KEY, False)   # the toggle, from the last run`
  and call `cached_search(terms, start, end, include_automated, folder, build_ids(connection(folder)))`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_view.py tests/test_app.py -q`, then `python -m pytest -q`.
Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add app/view.py app/streamlit_app.py tests/test_view.py tests/test_app.py
git commit -m "Show left-out automated repos with a toggle to include them

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Rebuild the real data, prove the toggle-on numbers are unchanged, record findings

**Files:**
- Modify: `docs/DATA_NOTES.md`, `docs/BUILD_PLAN.md`, `CLAUDE.md`
- Data (gitignored): `data/gh_repo_names.parquet`, `data/gh_name_month.parquet`, new `data/gh_automated_month.parquet`
- Scratch: `<scratchpad>/compare.py`

**Interfaces:**
- Consumes: Task 1's baseline pickle; Tasks 1–3.

- [ ] **Step 1: Stop the running app, then rebuild**

Stop the background Streamlit server (it would briefly show "different builds" mid-rebuild). Then:

Run: `python -m pipeline.build_gh_names`
Expected: three lines with row counts and sizes. `gh_automated_month.parquet` has about 164 rows. Then a `build_id` line.

- [ ] **Step 2: Compare against the baseline**

Write `<scratchpad>/compare.py`:

```python
"""Toggle-on results must equal the baseline; print default-mode tiles next to them."""
import pickle, sys
from dataclasses import asdict
from core.search import LAST_MONTH, open_data, search

with open(sys.argv[1], "rb") as f:
    baseline = pickle.load(f)
con = open_data()
same = 0
for (terms, start), old in baseline.items():
    new = asdict(search(terms, start, LAST_MONTH, con, include_automated=True))
    diffs = [k for k, v in old.items() if new[k] != v]
    same += not diffs
    print("identical" if not diffs else f"DIFFERENT {diffs}", start, terms)
    clean = search(terms, start, LAST_MONTH, con)
    fmt = lambda g: "  n/a" if g is None else f"{g:+5.0%}"
    print(f"    GitHub growth {fmt(old['gh_growth'])} -> {fmt(clean.gh_growth)}; "
          f"left out {clean.automated_repos} repos ({(clean.automated_share or 0):.0%}): "
          f"{', '.join(clean.automated_names)}")
print(f"{same} of {len(baseline)} identical")
```

Run: `PYTHONPATH="$PWD" python <scratchpad>/compare.py <scratchpad>/baseline.pkl`
Expected: `16 of 16 identical`. Any DIFFERENT line is a bug: stop and use systematic-debugging.

- [ ] **Step 3: Time the default searches**

Run: `python -m pipeline.benchmark_search`
Expected: each search under about 1 s at the default thread count. Record the range.

- [ ] **Step 4: Record findings in the docs**

Append to `docs/DATA_NOTES.md`:

```markdown
## Automated repos, Oct 8, 2026

Some repos are pushed by scripts, not people: package indexes
(`rust-lang/crates.io-index`), result dumps (`Risk-DAO/simulation-results`),
status pages, proxy and blocklist feeds, mirrors, news bots. Our bot filter
misses them because they push from ordinary account names.

**Rule:** a repo is automated when its median month (months with pushes) has
more than 300 pushes per contributor (`pipeline/build_gh_names.py`). The median
repo-month has 3 pushes per contributor; 99.9% have under 348. Twenty famous
human projects have medians of 1–31; LLVM's 9-month history import in 2019
peaked at 940 but its median is 6, so it stays in.

**Size:** about 4,400 repos, 16% of all pushes. The automated share of pushes
grew from 4.7% (2015) to about 20% (2021–22), so leaving them in quietly
shrinks every topic's GitHub share in later years.

**Effect (GitHub growth, Jan 2020 – May 2026):** Rust +177% with them, −13%
without; Robotics +53% → +34%; Simulation, Kubernetes, Docker about the same.

**Default:** search leaves them out of both matches and totals; the page says
what it left out and a toggle includes them (spec:
`docs/specs/2026-10-08-automated-repos-design.md`).

**Known gaps:** repos with a median of 100–300 are a mix of machines and
people and stay in; automation spread over many accounts may slip through.
```

Replace the numbers above with the measured ones from step 2 if they differ (the spec's figures came from the Oct 8 test, before this build).

In `docs/BUILD_PLAN.md`, under Week 3's **App** list, add after the "What matched" line:

```markdown
- [x] Leave automated repos out by default, with a toggle (added Oct 8 after the prototype review; `docs/specs/2026-10-08-automated-repos-design.md`)
- [ ] Verdict line: "buzz ahead / building ahead / mixed", counted across start months, held back when evidence is thin (added Oct 8; next)
- [ ] Explain "change in share" on the tiles (start → end share) and in the About panel (added Oct 8)
```

In `CLAUDE.md`'s **Data files** list, change the search-files bullet to:

```markdown
- `gh_repo_names.parquet`, `gh_name_month.parquet`, and
  `gh_automated_month.parquet`: search-ready GitHub files (integer name IDs,
  lowercase names, an `automated` flag per repo, pushes by name and repo per
  month, automated pushes per month), built by
  `python -m pipeline.build_gh_names`. They share a build ID.
```

In `CLAUDE.md` **Current status**, after the Oct 8 prototype sentence, add: "Oct 8: automated repos (median month > 300 pushes per contributor, 16% of pushes) are left out by default, with a toggle; the verdict line is next."

- [ ] **Step 5: Commit, then restart the app for the user**

```bash
git add docs/DATA_NOTES.md docs/BUILD_PLAN.md CLAUDE.md
git commit -m "Record automated-repo findings and update plan and status

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Restart `python -m streamlit run app/streamlit_app.py` in the background. Tell the user to try `rust` and `simulation` with the toggle off and on.
