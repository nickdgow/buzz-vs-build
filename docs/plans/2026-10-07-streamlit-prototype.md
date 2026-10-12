# Streamlit Prototype Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A bare-bones Streamlit page on the laptop: type a topic, pick months, and see the three tiles, any notes, the buzz-vs-code chart, and the top HN stories and repos.

**Architecture:**
- `app/view.py` turns a `SearchResult` into display-ready values (tile strings, the chart's table, Markdown lists). It has no Streamlit calls, so pytest checks it directly.
- `app/streamlit_app.py` lays out the page. It opens the data once (`st.cache_resource`) and caches each result (`st.cache_data`) by search text, months, and the four build IDs.
- `core/` doesn't change.

**Tech Stack:** Python 3.12 (`.venv`), Streamlit (new), Plotly (new), pandas (comes with Streamlit), DuckDB 1.5, pytest 9 with Streamlit's `AppTest`.

**Spec:** `docs/specs/2026-10-07-streamlit-prototype-design.md`

## Global Constraints

- **No changes to `core/` or `pipeline/`.** The app only calls `open_data()`, `search()`, `month_range()`, and the `FIRST_MONTH`, `LAST_MONTH`, `DATA_DIR` constants.
- **Installing packages needs the user's approval** (CLAUDE.md rule 5). Task 1 step 1 asks before running `pip install`.
- User text reaches DuckDB only through `search()` (which uses parameters). The app never builds SQL from user text.
- Tests use tiny Parquet files in `tmp_path`, never `data/`.
- The page runs from the repo root with `python -m streamlit run app/streamlit_app.py`. `python -m` puts the repo root on the import path; plain `streamlit run` would fail to import `core`.
- Default range Jan 2020 – May 2026; slider Jan 2015 – May 2026.
- Tile formats: growth as a signed whole percent with a true minus sign (`+42%`, `−14%`, `0%`); signal-to-code as `1.15×`; missing values as `—`.
- Error box text for unreadable data, exactly: "The data files can't be read right now. Try again, or rebuild them."
- Chart colors (dataviz reference palette, categorical slots 1–2, light mode): GitHub `#2a78d6`, Hacker News `#eb6834`. One y-axis, a dashed reference line at 100, a legend, 2px lines.
- Run `source .venv/bin/activate` first. Commit messages are short and imperative and end with the `Co-Authored-By` trailer.

## Review Focus

Inputs or conditions the spec implies but doesn't spell out, most likely first. Each has a test in the task named.

1. **Titles, repo names, and messages with Markdown or LaTeX characters** (`$5`, `*`, `[`, `_` in `acme/ros_tools`) must show as typed, not as italics, links, or math. Task 1 (`test_escape_markdown`, `test_story_list`, `test_repo_list`).
2. **A slider range under 6 months** must show `search()`'s warning, not a crash. Task 2 (`test_short_range_shows_warning`).
3. **Search text that's only an exclusion** (`-ros`) must show the friendly warning. Task 2 (`test_bad_term_shows_warning`).
4. **Missing data folder or file** must show the error box, not a stack trace. Task 2 (`test_missing_data_shows_error`).
5. **Growth that rounds to zero** (−0.4%) must show `0%`, never `−0%`. Task 1 (`test_format_growth`).

---

### Task 1: Install libraries and build the display helpers

**Files:**
- Create: `requirements.txt`, `app/__init__.py` (empty), `app/view.py`
- Test: `tests/test_view.py`

**Interfaces:**
- Consumes: `core.search.SearchResult`, `MonthRow`, `StoryMatch`, `RepoMatch`; `core.query.parse_query`.
- Produces (used by Task 2):
  - `HN = "Hacker News"`, `GH = "GitHub"`, `DASH = "—"`, `NO_MATCHES = "No matches."`
  - `Tile(label: str, value: str, caption: str)` (frozen dataclass)
  - `escape_markdown(text: str) -> str`
  - `format_growth(growth: float | None) -> str`
  - `format_ratio(ratio: float | None) -> str`
  - `month_label(month: date) -> str`
  - `tiles(result: SearchResult) -> tuple[Tile, Tile, Tile]`
  - `chart_data(result: SearchResult) -> pd.DataFrame | None` with columns `month`, `series`, `index`
  - `story_list(stories: tuple[StoryMatch, ...]) -> str` and `repo_list(repos: tuple[RepoMatch, ...]) -> str` (Markdown)

- [ ] **Step 1: Install Streamlit and Plotly (ask the user first)**

Tell the user the command and why, and wait for a yes. Then:

```bash
source .venv/bin/activate
pip install streamlit plotly
```

Expected: ends with `Successfully installed ... plotly-... streamlit-...`.

- [ ] **Step 2: Record exact versions in `requirements.txt`**

```bash
{ echo "# Exact versions in .venv; the Week 4 server installs these."; \
  pip freeze | grep -i -E "^(duckdb|google-cloud-bigquery|plotly|pytest|streamlit)=="; } > requirements.txt
cat requirements.txt
```

Expected: a comment line plus five `name==version` lines, including `duckdb==1.5.6`.

- [ ] **Step 3: Write the failing tests**

Create empty `app/__init__.py`. Create `tests/test_view.py`:

```python
"""Tests for the app's display helpers (no Streamlit needed)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pytest

from app.view import (DASH, GH, HN, NO_MATCHES, chart_data, escape_markdown, format_growth,
                      format_ratio, month_label, repo_list, story_list, tiles)
from core.query import parse_query
from core.search import MonthRow, RepoMatch, SearchResult, StoryMatch

JAN, FEB, JUN = date(2020, 1, 1), date(2020, 2, 1), date(2020, 6, 1)


def row(month: date, hn_index: float | None = 100.0, gh_index: float | None = 100.0) -> MonthRow:
    """A month row; only the index columns matter to these tests."""
    return MonthRow(month=month, hn_stories=1, gh_pushes=1, hn_share=0.1, gh_share=0.1,
                    hn_avg=0.1, gh_avg=0.1, hn_index=hn_index, gh_index=gh_index,
                    signal_to_code=None)


BASE = SearchResult(
    query=parse_query("ros"), start=JAN, end=JUN,
    months=(row(JAN), row(FEB, 150.0, 120.0)),
    hn_growth=0.5, gh_growth=0.2, signal_to_code_now=1.25, notes=(),
    hn_start_stories=40, hn_end_stories=60, gh_start_pushes=100, gh_end_pushes=120,
    gh_start_repos=40, gh_end_repos=50, top_stories=(), top_repos=(), top_repo_share=None)


@pytest.mark.parametrize("growth, shown", [
    (0.42, "+42%"), (-0.14, "−14%"), (0.0, "0%"), (-0.004, "0%"), (12.5, "+1,250%"), (None, DASH)])
def test_format_growth(growth, shown):
    assert format_growth(growth) == shown


def test_format_ratio():
    assert format_ratio(1.149) == "1.15×"
    assert format_ratio(None) == DASH


def test_month_label():
    assert month_label(JAN) == "Jan 2020"


def test_escape_markdown():
    assert escape_markdown("Show HN: $5 *fast* [beta]") == r"Show HN: \$5 \*fast\* \[beta\]"
    assert escape_markdown("acme/ros_tools") == r"acme/ros\_tools"
    assert escape_markdown("ros 2 released") == "ros 2 released"


def test_tiles():
    hn, gh, signal = tiles(BASE)
    assert (hn.label, hn.value) == ("Hacker News growth", "+50%")
    assert (gh.label, gh.value) == ("GitHub growth", "+20%")
    assert (signal.label, signal.value) == ("Signal-to-code", "1.25×")
    assert "Jan 2020 to Jun 2020" in hn.caption
    assert signal.caption == "Above 1 = talk outpacing code"


def test_tiles_show_dash_when_missing():
    result = replace(BASE, hn_growth=None, signal_to_code_now=None)
    assert [tile.value for tile in tiles(result)] == [DASH, "+20%", DASH]


def test_chart_data():
    data = chart_data(BASE)
    assert list(data.columns) == ["month", "series", "index"]
    assert data.values.tolist() == [[JAN, HN, 100.0], [FEB, HN, 150.0],
                                    [JAN, GH, 100.0], [FEB, GH, 120.0]]


@pytest.mark.parametrize("hn_index, gh_index", [(None, 100.0), (100.0, None)])
def test_chart_data_none_when_an_index_is_missing(hn_index, gh_index):
    result = replace(BASE, months=(row(JAN, hn_index, gh_index), row(FEB, hn_index, gh_index)))
    assert chart_data(result) is None


def test_story_list():
    stories = (
        StoryMatch(id=1, title="Show HN: $5 robots", created_at=datetime(2024, 3, 4),
                   points=1234, num_comments=5, url="",
                   hn_url="https://news.ycombinator.com/item?id=1"),
        StoryMatch(id=2, title="ROS 2 released", created_at=datetime(2020, 1, 9),
                   points=7, num_comments=0, url="",
                   hn_url="https://news.ycombinator.com/item?id=2"))
    assert story_list(stories) == (
        r"1. [Show HN: \$5 robots](https://news.ycombinator.com/item?id=1) · 1,234 points · Mar 2024"
        "\n"
        "2. [ROS 2 released](https://news.ycombinator.com/item?id=2) · 7 points · Jan 2020")


def test_repo_list():
    repos = (RepoMatch(name="acme/ros_tools", pushes=12345, url="https://github.com/acme/ros_tools"),)
    assert repo_list(repos) == (
        r"1. [acme/ros\_tools](https://github.com/acme/ros_tools) · 12,345 pushes")


def test_empty_lists_say_no_matches():
    assert story_list(()) == NO_MATCHES
    assert repo_list(()) == NO_MATCHES
```

- [ ] **Step 4: Run the tests to verify they fail**

Run: `python -m pytest tests/test_view.py -q`
Expected: collection error, `ModuleNotFoundError: No module named 'app.view'`.

- [ ] **Step 5: Write `app/view.py`**

```python
"""Display-ready values for the Streamlit app.

Spec: docs/specs/2026-10-07-streamlit-prototype-design.md. No Streamlit calls
here, so every rule is testable without a browser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

import pandas as pd

from core.search import RepoMatch, SearchResult, StoryMatch

DASH = "—"
NO_MATCHES = "No matches."
HN, GH = "Hacker News", "GitHub"
# Characters Streamlit's Markdown treats as formatting; `$` starts LaTeX math.
_MARKDOWN = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~$])")


@dataclass(frozen=True)
class Tile:
    """One headline tile: a label, its value as shown, and a one-line caption."""

    label: str
    value: str
    caption: str


def escape_markdown(text: str) -> str:
    """Text with Markdown and LaTeX characters backslash-escaped, so it shows as typed."""
    return _MARKDOWN.sub(r"\\\1", text)


def format_growth(growth: float | None) -> str:
    """A growth fraction as a signed whole percent (0.42 → '+42%'); '—' if None."""
    if growth is None:
        return DASH
    percent = round(growth * 100)
    if percent == 0:
        return "0%"
    return f"{'+' if percent > 0 else '−'}{abs(percent):,}%"


def format_ratio(ratio: float | None) -> str:
    """Signal-to-code as '1.15×'; '—' if None."""
    return DASH if ratio is None else f"{ratio:.2f}×"


def month_label(month: date) -> str:
    """A month as 'Jan 2020'."""
    return month.strftime("%b %Y")


def tiles(result: SearchResult) -> tuple[Tile, Tile, Tile]:
    """The three headline tiles: HN growth, GitHub growth, signal-to-code now."""
    span = f"{month_label(result.start)} to {month_label(result.end)}"
    return (
        Tile("Hacker News growth", format_growth(result.hn_growth),
             f"Change in share of HN stories, {span}"),
        Tile("GitHub growth", format_growth(result.gh_growth),
             f"Change in share of GitHub pushes, {span}"),
        Tile("Signal-to-code", format_ratio(result.signal_to_code_now),
             "Above 1 = talk outpacing code"),
    )


def chart_data(result: SearchResult) -> pd.DataFrame | None:
    """Buzz-vs-code rows (month, series, index); None if either index is missing.

    search() sets an index for every month or for none, so the first row decides.
    """
    first = result.months[0] if result.months else None
    if first is None or first.hn_index is None or first.gh_index is None:
        return None
    rows = [{"month": r.month, "series": HN, "index": r.hn_index} for r in result.months]
    rows += [{"month": r.month, "series": GH, "index": r.gh_index} for r in result.months]
    return pd.DataFrame(rows)


def story_list(stories: tuple[StoryMatch, ...]) -> str:
    """Top stories as a numbered Markdown list linking to each HN discussion."""
    if not stories:
        return NO_MATCHES
    return "\n".join(
        f"{i}. [{escape_markdown(s.title)}]({s.hn_url}) · {s.points:,} points · {s.created_at:%b %Y}"
        for i, s in enumerate(stories, 1))


def repo_list(repos: tuple[RepoMatch, ...]) -> str:
    """Top repos as a numbered Markdown list linking to each repo on GitHub."""
    if not repos:
        return NO_MATCHES
    return "\n".join(
        f"{i}. [{escape_markdown(r.name)}]({r.url}) · {r.pushes:,} pushes"
        for i, r in enumerate(repos, 1))
```

- [ ] **Step 6: Run the tests to verify they pass**

Run: `python -m pytest tests/test_view.py -q`
Expected: all pass (17 tests, counting parametrized cases).

Then the full suite: `python -m pytest -q`. Expected: 115 earlier tests plus the new ones, all passing.

- [ ] **Step 7: Commit**

```bash
git add requirements.txt app/__init__.py app/view.py tests/test_view.py
git commit -m "Add Streamlit and Plotly, and display helpers for the app

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: The Streamlit page and its smoke tests

**Files:**
- Create: `app/streamlit_app.py`, `.streamlit/config.toml`
- Test: `tests/test_app.py`

**Interfaces:**
- Consumes: everything Task 1 lists under Produces; `core.search.open_data`, `search`, `SearchResult`, `DATA_DIR`, `FIRST_MONTH`, `LAST_MONTH`; `core.metrics.month_range`.
- Produces: the page, run with `python -m streamlit run app/streamlit_app.py`. Reads the environment variable `BUZZ_VS_BUILD_DATA_DIR` (a folder path; defaults to `data`).

- [ ] **Step 1: Write the failing smoke tests**

Create `tests/test_app.py`:

```python
"""Smoke tests: the Streamlit page runs on sample data and never shows a crash."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.metrics import month_range
from pipeline.build_gh_names import build_names
from pipeline.hn_combine import CLEAN_TITLE

APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")
JAN, MAR, JUN = date(2020, 1, 1), date(2020, 3, 1), date(2020, 6, 1)
MONTHS = month_range(date(2019, 11, 1), JUN)   # Jan 2020 plus its two lookback months
# The real files' columns (same as tests/test_search.py).
STORY_SCHEMA = ("id BIGINT, title VARCHAR, author VARCHAR, created_at TIMESTAMP, url VARCHAR, "
                "points INTEGER, num_comments INTEGER, month DATE")
REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
HN_TOTALS_SCHEMA = "month DATE, stories BIGINT"
GH_TOTALS_SCHEMA = "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT"
DATA_ERROR = "The data files can't be read right now. Try again, or rebuild them."


@pytest.fixture
def sample_app(tmp_path, write_parquet, monkeypatch):
    """The page, pointed at sample ROS stories and repos for Nov 2019 – Jun 2020."""
    write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, [
        (i, f"ROS news {i}", "pg", datetime(m.year, m.month, 2), "", 10, 0, m)
        for i, m in enumerate(MONTHS)],
        select=f"*, {CLEAN_TITLE} AS title_lc", build_id="hn-test")
    write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA,
                  [(m, 100) for m in MONTHS], build_id="hn-test")
    write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
        (repo_id, name, m, 10 * repo_id, 0, 2)
        for m in MONTHS for repo_id, name in [(1, "ros2/ros2"), (2, "acme/ros_tools")]])
    write_parquet(tmp_path / "gh_totals.parquet", GH_TOTALS_SCHEMA,
                  [(m, 1000, 0, 0) for m in MONTHS])
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    monkeypatch.setenv("BUZZ_VS_BUILD_DATA_DIR", str(tmp_path))
    return AppTest.from_file(APP, default_timeout=30)


def test_hint_before_first_search(sample_app):
    at = sample_app.run()
    assert not at.exception
    assert len(at.info) == 1
    assert not at.metric


def test_search_shows_tiles_chart_and_lists(sample_app):
    at = sample_app.run()
    at.select_slider[0].set_range(JAN, JUN).run()
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert [m.label for m in at.metric] == ["Hacker News growth", "GitHub growth", "Signal-to-code"]
    assert at.get("plotly_chart")
    assert any("ros2/ros2" in md.value for md in at.markdown)


def test_bad_term_shows_warning(sample_app):
    at = sample_app.run()
    at.text_input[0].input("-ros").run()
    assert not at.exception
    assert not at.metric
    assert "at least one topic" in at.warning[0].value


def test_short_range_shows_warning(sample_app):
    at = sample_app.run()
    at.select_slider[0].set_range(JAN, MAR).run()
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert "at least 6 months" in at.warning[0].value


def test_missing_data_shows_error(tmp_path, monkeypatch):
    monkeypatch.setenv("BUZZ_VS_BUILD_DATA_DIR", str(tmp_path / "empty"))
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert at.error[0].value == DATA_ERROR
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_app.py -q`
Expected: 5 failures; `AppTest.from_file` can't find `app/streamlit_app.py`.

- [ ] **Step 3: Write `app/streamlit_app.py`**

```python
"""Streamlit prototype: one topic's Hacker News talk vs GitHub code, month by month.

Spec: docs/specs/2026-10-07-streamlit-prototype-design.md. Run from the repo
root with `python -m streamlit run app/streamlit_app.py`; `python -m` puts the
repo root on the import path, so `core` and `app` import.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import duckdb
import plotly.express as px
import streamlit as st

from app import view
from core.metrics import month_range
from core.search import DATA_DIR, FIRST_MONTH, LAST_MONTH, SearchResult, open_data, search

EXAMPLE = "robotics, ros"
DEFAULT_START = date(2020, 1, 1)
DATA_ERROR = "The data files can't be read right now. Try again, or rebuild them."
# Categorical slots 1 and 2 of the dataviz reference palette (light mode).
COLORS = {view.GH: "#2a78d6", view.HN: "#eb6834"}


def data_dir() -> str:
    """The data folder: BUZZ_VS_BUILD_DATA_DIR if set (the tests use sample data), else data/."""
    return os.environ.get("BUZZ_VS_BUILD_DATA_DIR", str(DATA_DIR))


@st.cache_resource
def connection(folder: str) -> duckdb.DuckDBPyConnection:
    """One DuckDB connection per data folder, opened once per app process."""
    return open_data(Path(folder))


def build_ids(con: duckdb.DuckDBPyConnection) -> tuple[tuple[str, str], ...]:
    """The four data files' build IDs, read on every search to key the result cache."""
    with con.cursor() as cur:
        return tuple(cur.execute(
            "SELECT pair, build_id FROM build_ids ORDER BY pair, build_id").fetchall())


@st.cache_data(show_spinner=False)
def cached_search(terms: str, start: date, end: date, folder: str,
                  builds: tuple[tuple[str, str], ...]) -> SearchResult:
    """search() on its own cursor. `builds` is unused here; it keys the cache, so a
    data rebuild never serves a stale result (search spec carry-over)."""
    with connection(folder).cursor() as cur:
        return search(terms, start, end, con=cur)


def show_result(result: SearchResult) -> None:
    """Tiles, notes, the buzz-vs-code chart, and the what-matched lists."""
    for column, tile in zip(st.columns(3), view.tiles(result)):
        column.metric(tile.label, tile.value)
        column.caption(tile.caption)
    for note in result.notes:
        st.warning(view.escape_markdown(note))

    chart = view.chart_data(result)
    if chart is not None:
        fig = px.line(chart, x="month", y="index", color="series", color_discrete_map=COLORS,
                      labels={"month": "", "index": "Share of activity (start = 100)",
                              "series": ""})
        fig.add_hline(y=100, line_dash="dash", line_width=1, line_color="#898781")
        fig.update_traces(line_width=2, hovertemplate="%{y:.0f}")
        fig.update_layout(hovermode="x unified",
                          legend={"orientation": "h", "y": 1.1, "x": 0})
        st.plotly_chart(fig)

    st.subheader("What matched")
    stories, repos = st.columns(2)
    stories.markdown("**Top Hacker News stories**")
    stories.markdown(view.story_list(result.top_stories))
    repos.markdown("**Top GitHub repos**")
    repos.markdown(view.repo_list(result.top_repos))


def main() -> None:
    """The whole page; Streamlit reruns this on every input change."""
    st.set_page_config(page_title="Buzz vs. Build", layout="wide")
    st.title("Buzz vs. Build")
    st.caption("Is a topic hype or real? Hacker News talk vs GitHub code, month by month.")
    terms = st.text_input("Topic", placeholder=EXAMPLE)
    start, end = st.select_slider("Months", options=month_range(FIRST_MONTH, LAST_MONTH),
                                  value=(DEFAULT_START, LAST_MONTH),
                                  format_func=view.month_label)
    if not terms.strip():
        st.info(f"Type a topic, for example `{EXAMPLE}`. Commas mean OR; a leading minus "
                "leaves a word out, as in `ros, -minecraft`.")
        return

    folder = data_dir()
    try:
        with st.spinner("Searching…"):
            result = cached_search(terms, start, end, folder, build_ids(connection(folder)))
    except duckdb.Error:                 # a file missing or half-copied
        st.error(DATA_ERROR)
        return
    except ValueError as error:          # bad terms or range; search() wrote the message
        st.warning(view.escape_markdown(str(error)))
        return
    except RuntimeError as error:        # files from different builds; names the fix
        st.error(view.escape_markdown(str(error)))
        return
    show_result(result)


main()
```

Create `.streamlit/config.toml` (Streamlit reads it from the folder you run in; this turns off Streamlit's anonymous usage reporting and its first-run email prompt):

```toml
[browser]
gatherUsageStats = false

[server]
headless = true
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_app.py -q`
Expected: 5 passed.

If `set_range` rejects `date` values, or a DuckDB cursor can't see the parent connection's views, stop and report the exact error (systematic-debugging); don't work around it silently.

Then the full suite: `python -m pytest -q`. Expected: all pass.

- [ ] **Step 5: Commit**

```bash
git add app/streamlit_app.py .streamlit/config.toml tests/test_app.py
git commit -m "Add the Streamlit prototype page

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Check it on the real data and record how to run it

**Files:**
- Modify: `README.md` (add a "Run the app" line), `CLAUDE.md` ("Current status")
- Scratch only (not committed): a timing script in the session scratchpad

**Interfaces:**
- Consumes: the page from Task 2 and `data/` on the laptop.
- Produces: timings and screenshots the user has seen; updated docs.

- [ ] **Step 1: Time five taxonomy searches through the page**

Write `<scratchpad>/time_app.py`:

```python
"""Time first (uncached) and repeat searches through the real page on data/."""
import sys, time
from streamlit.testing.v1 import AppTest

APP = sys.argv[1]
SEARCHES = [
    "digital twin, openfoam, finite element, multiphysics, cfd",
    "freertos, zephyr, esp32, stm32, micropython",
    "tinyml, jetson nano, onnxruntime, edge tpu, tflite micro",
    "ros, ros2, slam, gazebo, moveit",
    "3d printing, prusaslicer, cura, openscad, additive manufacturing",
]
at = AppTest.from_file(APP, default_timeout=60).run()
for terms in SEARCHES + SEARCHES[:1]:          # the last one repeats, so it's cached
    began = time.perf_counter()
    at.text_input[0].input(terms).run()
    assert not at.exception, at.exception
    print(f"{time.perf_counter() - began:5.2f}s  {[m.value for m in at.metric]}  {terms}")
```

Run from the repo root: `python <scratchpad>/time_app.py "$PWD/app/streamlit_app.py"`
Expected: each first search under about 2 s, the repeat well under 1 s, and no exceptions.

- [ ] **Step 2: Start the app for the user to look at**

Run in the background: `python -m streamlit run app/streamlit_app.py`
Tell the user to open http://localhost:8501 and try: one taxonomy, `-ros` (warning), a 3-month range (warning), and a nonsense word (notes, no chart). Ask what reads confusingly; record answers for the Week 3 app. Stop the server afterwards.

- [ ] **Step 3: Update README and CLAUDE.md**

In `README.md`, add:

```markdown
## Run the app

    source .venv/bin/activate
    pip install -r requirements.txt
    python -m streamlit run app/streamlit_app.py
```

In `CLAUDE.md` "Current status", Week 2 bullet: replace "Next: bare-bones Streamlit prototype on the laptop (Week 3 work pulled forward, user's choice Oct 7), then the Week 3 app and the 3-person test." with "Done Oct 7: bare-bones Streamlit prototype (`app/streamlit_app.py`; tiles, buzz-vs-code chart, notes, what matched). Next: the rest of the Week 3 app (Try chips, signal-to-code chart, volume bars, About panel), then the 3-person test." Add the measured first-search time from step 1.

- [ ] **Step 4: Commit**

```bash
git add README.md CLAUDE.md
git commit -m "Document how to run the app and update status

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
