"""Buzz vs. Build: one topic's Hacker News talk vs GitHub code, month by month.

Pages (Nov 10, docs/specs/2026-11-10-home-categories-topic-design.md): Home, Categories,
Our data, and a hidden topic page whose address carries the search. First spec:
docs/specs/2026-10-07-streamlit-prototype-design.md. Run from the repo
root with `python -m streamlit run app/streamlit_app.py`; `python -m` puts the
repo root on the import path, so `core` and `app` import.
"""

from __future__ import annotations

import logging
import math
import os
import threading
import time
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

import anthropic
import duckdb
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx

from app import landing, owner, searchlog, slots, style, view
from core.browse import (SORTS, Browse, TopicRow, all_topics, browse_stamp, category_tiles,
                         home_findings, load_browse, sort_rows)
from core import assist, overview
from core.metrics import month_range
from core.query import parse_query
from core.search import (DATA_DIR, FIRST_MONTH, LAST_MONTH, SearchResult, last_judged_year,
                         open_data, search, term_counts, term_history)
from core.takeaways import Report, report
from core.verdict import (Reference, lines_start, load_reference, opening_preset,
                          reference_stamp, typical_building_growth, typical_ratio,
                          typical_retention, typical_series)
from pipeline.build_reference import REFERENCE_TERMS

EXAMPLE = "robotics, ros"
DEFAULT_START, _ = view.preset_range(view.DEFAULT_PRESET, FIRST_MONTH, LAST_MONTH)
WARM_ENV = "BUZZ_VS_BUILD_WARM_CHIPS"   # "1": run the Try chips at start-up (the server)
SEARCHING = "Searching… a new topic takes about 15 seconds; repeats are instant."
DATA_ERROR = "The data files can't be read right now. Try again, or rebuild them."
# The toggle's value lives under its own key: Streamlit drops a widget's state
# on any run that doesn't draw it (a warning instead of a result, say).
INCLUDE_KEY = "include_automated"
TOGGLE_KEY = "include_automated_toggle"
TERMS_KEY = "terms"
START_KEY, END_KEY = "start", "end"   # the range searched, set by a preset or Custom
PRESET_KEY = "range_preset"           # the time-range dropdown
HOME_TERMS_KEY = "home_terms"         # Home's search box
EDIT_KEY = "edit_terms"               # the topic page's search box, in the ✎ pop-up
NAV_KEY = "nav_request"               # a pending switch to the topic page
HERE_KEY = "here"                     # (from, cat) of the page the visitor is on
ORIGIN_KEY = "topic_origin"           # (from, cat) the topic page's back line uses
ORIGINS = ("home", "category", "all")
APPLIED_KEY = "applied_address"       # the topic page's address it last applied or wrote
PENDING_SOURCE_KEY = "pending_source"  # the log source of the search being opened
AUTO_RANGE_KEY = "auto_range"         # a typed search may open on a shorter range (Dec 19)
NEW_RANGE_KEY = "new_range"           # (preset, start, end) it steps down to, applied next run
RANGE_NOTE_KEY = "range_note"         # (note, start, end): why it did, while that range shows
SORT_KEY = "table_sort"               # the tables' Sort by control
HELP_LINE = "Commas mean OR · a minus leaves a word out"
CATEGORIES_MISSING = "Categories aren't available right now. Search for a topic from Home."
DIALOG_KEY = "range_dialog"           # True: open the Custom dates dialog on this run
ASSIST_KEY, ASSIST_NOTE_KEY = "assist_topic", "assist_note"   # the suggestion panel
STAMPS_KEY = "assist_stamps"          # this visitor's uncached suggestion times
OVERVIEW_STAMPS_KEY = "overview_stamps"  # this visitor's live overview call times
AI_QUERY_KEY = "assist_query"         # the search text the panel last wrote
SOURCE_KEY = "search_source"          # how the current search text got there
LOGGED_KEY = "logged_search"          # the last search this visit logged
OWNER_KEY = "is_owner"                # True: this visit is the site owner's (app/owner.py)
LOG = logging.getLogger(__name__)
# The site's line colors (app/style.py); they read on light and dark cards alike.
COLORS = {view.GH: style.LIGHT["build"], view.HN: style.LIGHT["talk"]}
NEUTRAL = "#898781"          # reference lines: start = 100, the typical topic


def data_dir() -> str:
    """The data folder: BUZZ_VS_BUILD_DATA_DIR if set (the tests use sample data), else data/."""
    return os.environ.get("BUZZ_VS_BUILD_DATA_DIR", str(DATA_DIR))


# No spinners on the caches the warm-up thread uses: a spinner sent from that thread
# after a run ends breaks the run (seen as a flaky test, Nov 5).
@st.cache_resource(show_spinner=False)
def connection(folder: str) -> duckdb.DuckDBPyConnection:
    """One DuckDB connection per data folder, opened once per app process."""
    return open_data(Path(folder))


def build_ids(con: duckdb.DuckDBPyConnection) -> tuple[tuple[str, str], ...]:
    """The data files' build IDs, read on every search to key the result cache."""
    with con.cursor() as cur:
        return tuple(cur.execute(
            "SELECT file_group, build_id FROM build_ids ORDER BY file_group, build_id").fetchall())


@st.cache_data(show_spinner=False)
def cached_search(terms: str, start: date, end: date, include_automated: bool, folder: str,
                  builds: tuple[tuple[str, str], ...]) -> SearchResult:
    """search() on its own cursor. `builds` is unused here; it keys the cache, so a
    data rebuild never serves a stale result (search spec carry-over)."""
    with slots.search_slot(), connection(folder).cursor() as cur:
        return search(terms, start, end, con=cur, include_automated=include_automated)


@st.cache_resource(show_spinner=False)
def warm_chips(folder: str) -> threading.Thread:
    """Run Home's findings (on Past year, as they open) and each Try chip's default search
    once per app process, in the background, findings first: they're the likeliest clicks.

    A new search takes about 14 s on the 2-CPU server (docs/DEPLOY.md), so this
    keeps the first visitor to click one from waiting. Turned on by WARM_ENV,
    which only the Docker image sets. Never logs a search; any error is left for
    the visitor's own search to report.
    """
    def run() -> None:
        try:
            builds = build_ids(connection(folder))
            cached_reference(folder, builds, reference_stamp(Path(folder)))
            browse = cached_browse(folder, builds, browse_stamp(Path(folder)))
            # Dec 18: the retired featured topics are no longer warmed; Home's findings are.
            findings = home_findings(browse, limit=landing.FINDINGS_SHOWN) if browse else []
            searches = [(f.row.terms, "Past year") for f in findings]     # as open_finding opens them
            searches += [(chip_terms, preset) for _, chip_terms, preset in view.TRY_CHIPS]
            for terms, preset in searches:
                start, end = view.preset_range(preset, FIRST_MONTH, LAST_MONTH)
                cached_search(terms, start, end, False, folder, builds)
            # print, not LOG.info: the server's log shows only warnings and up.
            print(f"Warmed {len(view.TRY_CHIPS)} Try chips and {len(findings)} Home findings",
                  flush=True)
        except Exception:   # a warm-up must never break the page
            LOG.exception("Warming the Try chips failed")

    thread = threading.Thread(target=run, name="warm-chips", daemon=True)
    add_script_run_ctx(thread, get_script_run_ctx())
    thread.start()
    return thread


@st.cache_resource(show_spinner=False)
def cached_browse(folder: str, builds: tuple[tuple[str, str], ...],
                  stamp: int | None) -> Browse | None:
    """The category file, loaded once per data build and file version (both only key the cache)."""
    with connection(folder).cursor() as cur:
        return load_browse(cur, Path(folder))


def page_browse(folder: str) -> Browse | None:
    """The category file for this data build, or None if it's missing, stale, or unreadable."""
    try:
        builds = build_ids(connection(folder))
    except (duckdb.Error, RuntimeError):
        return None
    return cached_browse(folder, builds, browse_stamp(Path(folder)))


@st.cache_resource(show_spinner=False)
def cached_reference(folder: str, builds: tuple[tuple[str, str], ...],
                     stamp: int | None) -> Reference | None:
    """The market, loaded once per data build and market file. `builds` and `stamp` (the
    file's modification time) only key the cache, so rebuilding either reloads it."""
    with connection(folder).cursor() as cur:
        return load_reference(cur, Path(folder))


def remember_toggle() -> None:
    """Copy the toggle's new value to the key that outlives the widget."""
    st.session_state[INCLUDE_KEY] = st.session_state[TOGGLE_KEY]


def show_plain_notes(result: SearchResult) -> None:
    """The "No … matches" notes as plain lines; thin and one-repo notes are tile flags now."""
    for note in view.plain_notes(result):
        st.caption(view.escape_markdown(note))


# No toolbar, scroll zoom, or double-click reset: the charts are locked in place.
CHART_CONFIG = {"displayModeBar": False, "scrollZoom": False, "doubleClick": False}


def show_figure(fig: go.Figure) -> None:
    """Show a chart locked in place: hovering shows numbers; clicks and drags change nothing.

    Hover is the on-line tags (Dec 19): app/chart_hover.js draws them from Plotly's hover
    events at the hovered month, so every chart hovers by month ("x"); see `tag_line`.
    """
    fig.update_layout(dragmode=False, hovermode="x", legend={"itemclick": False, "itemdoubleclick": False},
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font={"family": style.PLOT_FONT})
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    st.plotly_chart(fig, config=CHART_CONFIG)


def tag_line(trace, tags: list[str]) -> None:
    """Give a line its hover tags (Dec 19): one text per point, read by app/chart_hover.js,
    with Plotly's own box turned off. An empty text (a month with no value) shows no tag."""
    trace.update(customdata=tags, hoverinfo="none", hovertemplate=None, hoveron="points")


SHORT = {view.HN: "HN", view.GH: "GH"}   # the main chart's tags: "145 HN", "96 GH" (the legend says which is which)


def label_line_ends(fig: go.Figure, chart: pd.DataFrame) -> None:
    """Each line's last value, just right of the chart; the legend names the lines.

    The labels sit in the margin, not on the timeline: long labels there made Plotly
    stretch the dates (to 2050 on a phone). Labels that would touch are nudged apart.
    """
    ends = sorted(((points.iloc[-1]["index"], series) for series, points in chart.groupby("series")))
    span = chart["index"].max() - chart["index"].min()
    gap = 7 if len(ends) == 2 and ends[1][0] - ends[0][0] < span * 0.06 else 0
    for (value, series), shift in zip(ends, (-gap, gap)):
        fig.add_annotation(xref="paper", x=1, y=value, yshift=shift, text=f"{value:.0f}",
                           xanchor="left", xshift=4, showarrow=False,
                           font={"color": COLORS[series]})


RIBBON_ALPHA = 0.16    # the lead shading's strength, one value that reads in both modes (Dec 17)


def shade_the_lead(fig: go.Figure, chart: pd.DataFrame) -> None:
    """Fill the gap between the two lines in the color of whichever side is ahead (Dec 17).

    Each run is a pair of borderless traces (talk, then building filled to it), placed
    under the lines and skipped by hover, so hovering still shows just the two lines.
    """
    wide = chart.pivot(index="month", columns="series", values="index")
    if view.HN not in wide or view.GH not in wide:
        return
    months = [pd.Timestamp(month) for month in wide.index]
    shading = []
    for xs, talk, build, leader in view.lead_segments(months, wide[view.HN].tolist(),
                                                     wide[view.GH].tolist()):
        common = {"x": xs, "mode": "lines", "line": {"width": 0}, "showlegend": False,
                  "hoverinfo": "skip"}
        shading.append(go.Scatter(y=talk, **common))
        shading.append(go.Scatter(y=build, fill="tonexty",
                                  fillcolor=style.rgba(COLORS[leader], RIBBON_ALPHA), **common))
    if shading:              # add, then move under the lines (Plotly only reorders traces it has)
        count = len(fig.data)
        fig.add_traces(shading)
        fig.data = fig.data[count:] + fig.data[:count]


def show_chart(result: SearchResult, building: bool = False, title: str = "") -> bool:
    """The main chart's card: its finding title (the report's trend title), the lines (each
    labeled at its end, the lead shaded), the source line, and the card's foot.

    In the building-only view (building=True) it draws the GitHub line alone,
    under a line saying why. Returns False (nothing drawn) without the indexes.
    """
    chart = view.building_chart_data(result) if building else view.chart_data(result)
    if chart is None:
        return False
    with st.container(border=True, key="bvbcard-chart"):
        st.markdown(f"**{title}**")
        if building:
            st.caption(view.building_only_note(result))
            st.caption(view.BUILDING_CHART_CAPTION)
        else:
            st.caption(view.CHART_CAPTION)
        # The y-axis units, left-aligned just above the axis (Nov 10 feedback).
        with st.container(key="bvb-units"):      # mono, like the axis numbers (Dec 17)
            st.caption(view.chart_units(chart["month"].min(), building))
        fig = px.line(chart, x="month", y="index", color="series", color_discrete_map=COLORS,
                      labels={"month": "", "index": "", "series": ""})
        fig.add_hline(y=100, line_dash="solid", line_width=1, line_color=NEUTRAL, layer="below")
        fig.update_traces(line_width=2)
        fig.for_each_trace(lambda trace: tag_line(
            trace, [f"{v:.0f} {SHORT[trace.name]}" if v == v else "" for v in trace.y]))
        fig.for_each_trace(lambda trace: trace.update(name=view.LEGEND[trace.name]))
        if not building:
            shade_the_lead(fig, chart)
        fig.update_xaxes(range=[chart["month"].min(), chart["month"].max()])
        label_line_ends(fig, chart)
        fig.update_layout(legend={"orientation": "h", "yanchor": "bottom", "y": 1.0,
                                  "x": 1, "xanchor": "right"},
                          margin={"l": 8, "r": 36, "t": 28, "b": 24})
        show_figure(fig)
        show_source(result, "bvb-ex-trend")
        show_chart_footer(result)
    return True


def show_source(result: SearchResult, exhibit: str) -> None:
    """The muted source line at the foot of a chart card (Dec 17; `exhibit` names the chart)."""
    st.html(f'<p class="bvb-src">{escape(view.source_line(result, exhibit, len(REFERENCE_TERMS)))}</p>')


def show_chart_footer(result: SearchResult) -> None:
    """The chart card's foot: plain notes, the AI terms note, then the toggle (Dec 11:
    inside the card, so every gap on the page is the same)."""
    show_plain_notes(result)
    if st.session_state.get(AI_QUERY_KEY) == st.session_state.get(TERMS_KEY):
        st.caption(view.AI_TERMS_NOTE)
    show_automated(result)


TALK_FILL, BUILD_FILL = style.rgba(COLORS[view.HN], 0.30), style.rgba(COLORS[view.GH], 0.30)
NEW_CHART_HEIGHT = 230      # matches the Repos that stuck columns and the Who list (Dec 18)


def date_step(start: date, end: date) -> str:
    """The gap between date labels on the secondary charts: about four labels, whole years
    from three years up (every second year from five), else every six or four months."""
    years = (end.year - start.year) + (end.month - start.month) / 12
    if years >= 3:
        return f"M{12 * math.ceil(years / 4)}"
    return "M6" if years > 1.5 else "M4"


def new_chart_layout(fig: go.Figure, result: SearchResult, narrow: bool = True) -> None:
    """The new charts' shared look: the main chart's dates, compact, no legend. `narrow` (a
    third-width card) spaces the dates out; the full-width chart keeps Plotly's own."""
    # Flat, spaced-out dates (Dec 19): Plotly tilts crowded dates in a narrow card, which
    # also lifts the axis out of line with Repos that stuck's beside it.
    fig.update_xaxes(range=[result.start, result.end], tickangle=0)
    if narrow:
        fig.update_xaxes(dtick=date_step(result.start, result.end))
    fig.update_layout(height=NEW_CHART_HEIGHT, showlegend=False,
                      margin={"l": 8, "r": 36, "t": 8, "b": 24})


def show_vs_typical(result: SearchResult, typical: dict[date, float]) -> bool:
    """Talk vs. building against the typical topic, month by month; False if nothing to draw."""
    data = view.vs_typical_rows(result, typical)
    if data is None:
        return False
    with st.container(border=True, key="bvbcard-vs-typical"):
        st.markdown("**Talk vs. building, against the typical topic**")
        st.caption(view.VS_TYPICAL_CAPTION)
        months, values = data["month"], data["vs_typical"]
        ones = [1.0] * len(values)
        upper = [max(v, 1.0) if v == v else None for v in values]     # v == v is False for NaN
        lower = [min(v, 1.0) if v == v else None for v in values]
        fig = go.Figure()
        for side, fill in ((upper, TALK_FILL), (lower, BUILD_FILL)):
            fig.add_scatter(x=months, y=ones, mode="lines", line={"width": 0}, hoverinfo="skip")
            fig.add_scatter(x=months, y=side, mode="lines", line={"width": 0}, fill="tonexty",
                            fillcolor=fill, hoverinfo="skip")
        fig.add_scatter(x=months, y=values, mode="lines", line={"color": NEUTRAL, "width": 1.5})
        tag_line(fig.data[-1], [f"{v:.2f}× typical" if v == v else "" for v in values])
        fig.add_hline(y=1, line_width=1.5, line_color=NEUTRAL)
        for text, y, anchor, color in (("↑ Talk ahead", 1, "top", COLORS[view.HN]),
                                       ("↓ Building ahead", 0, "bottom", COLORS[view.GH])):
            fig.add_annotation(text=text, xref="paper", yref="paper", x=0.01, y=y, xanchor="left",
                               yanchor=anchor, showarrow=False, font={"color": color})
        # Symmetric around 1× on a log scale, so 2× ahead and 2× behind look the same size.
        present = [v for v in values if v == v and v > 0]
        reach = max(max(abs(math.log2(v)) for v in present) * 1.15, 1.2)
        step = max(1, round(reach / 3))                # about 5 labels whatever the spread
        powers = [k for k in range(-int(reach), int(reach) + 1) if k % step == 0]
        fig.update_yaxes(type="log", range=[-reach * math.log10(2), reach * math.log10(2)],
                         tickvals=[2.0 ** k for k in powers],
                         ticktext=["1×" if k == 0 else f"{2 ** k:g}×" if k > 0 else f"1/{2 ** -k:g}×"
                                   for k in powers])
        new_chart_layout(fig, result, narrow=False)
        show_figure(fig)
        show_source(result, "bvb-ex-typical")
    return True


def show_projects(result: SearchResult) -> bool:
    """How many projects are building with it: repos with pushes in the past 3 months, monthly."""
    data = view.projects_rows(result)
    if data is None:
        return False
    with st.container(border=True, key="bvbcard-projects"):
        st.markdown("**How many projects are building with it**")
        st.caption(view.projects_caption(result))
        fig = go.Figure()
        fig.add_scatter(x=data["month"], y=data["repos"], mode="lines", fill="tozeroy",
                        line={"color": COLORS[view.GH], "width": 2},
                        fillcolor=style.rgba(COLORS[view.GH], 0.15))
        tag_line(fig.data[-1], [f"{v:,} repos" for v in data["repos"]])
        last = data["repos"].iloc[-1]
        fig.add_annotation(xref="paper", x=1, y=last, text=f"{last:,}", xanchor="left", xshift=4,
                           showarrow=False, font={"color": COLORS[view.GH]})
        fig.update_yaxes(rangemode="tozero")
        new_chart_layout(fig, result)
        # Room for the end label, so "2,238" is never clipped (Dec 19).
        fig.update_layout(margin={"r": max(36, 12 + 8 * len(f"{last:,}"))})
        show_figure(fig)
        show_source(result, "bvb-ex-projects")
    return True


def show_whos_building(result: SearchResult, title: str) -> bool:
    """Who's building it, under its title: the top repos' shares of matched pushes, then
    everyone else."""
    rows = view.whos_building(result)
    if not rows:
        return False
    with st.container(border=True, key="bvbcard-who"):
        st.markdown(f"**{title}**")
        st.caption(view.who_caption(result, rows))
        st.html(view.whos_building_html(rows))
        show_source(result, "bvb-ex-who")
    return True


def show_secondary(result: SearchResult, typical_kept: dict[int, float], title: str,
                   written: Report) -> None:
    """The secondary charts, side by side: Repos that stuck, Projects building it, Who's
    building it. Only those with data are drawn, and they share the row equally (two are
    halves, one is full width), so the row is never half empty. Repos that stuck and Who's
    building it take their titles from the report (`written`); `title` is the topic's name."""
    shown = []
    if view.stuck_tile(result, {}).columns:
        shown.append(lambda: show_stick(result, typical_kept, title, written.stick_title))
    if view.projects_rows(result) is not None:
        shown.append(lambda: show_projects(result))
    if view.whos_building(result):
        shown.append(lambda: show_whos_building(result, written.who_title))
    if not shown:
        return
    with st.container(key="bvb-secondary"):
        for column, draw in zip(st.columns(len(shown)), shown):
            with column:
                draw()


def show_automated(result: SearchResult) -> None:
    """The automated-repos line (when any matched) and the toggle, right under the chart."""
    automated = view.automated_note(result)
    if automated is not None:
        st.caption(automated)
    # Shown with every result: the setting changes the GitHub totals even when
    # no matched repo is automated.
    st.toggle("Include automated repos", value=st.session_state.get(INCLUDE_KEY, False),
              key=TOGGLE_KEY, on_change=remember_toggle)


def show_tile(tile: view.Tile, key: str) -> None:
    """One headline tile: its label (with flags), number, and one short note (direction A,
    Dec 18). What the number is made of, in full, is the label's hover help."""
    with st.container(border=True, key=key):
        st.metric(view.tile_label(tile), tile.value, help=tile.caption)
        st.caption(tile.note)
        if tile.flags:
            st.html(view.flags_html(tile))


def show_stuck(result: SearchResult, typical_kept: dict[int, float]) -> None:
    """The Repos that stuck tile, last in the tile row: its number, one short note, and the
    full caption as hover help (it starts "of new repos…", so the help leads with the number)."""
    tile = view.stuck_tile(result, typical_kept)
    with st.container(border=True, key="bvbcard-stuck"):
        help_text = f"{tile.value} {tile.caption}" if tile.columns else tile.caption
        st.metric(view.STUCK_LABEL, tile.value, help=help_text)
        st.caption(tile.note)


def show_stick(result: SearchResult, typical_kept: dict[int, float], title: str,
               exhibit_title: str) -> None:
    """Repos that stuck as a chart (Dec 17; in the tile before): a column per start year,
    with its legend. `title` is the topic's name (the legend's); `exhibit_title` the report's."""
    tile = view.stuck_tile(result, typical_kept)
    with st.container(border=True, key="bvbcard-stick"):
        st.markdown(f"**{exhibit_title}**")
        st.caption(view.STICK_CAPTION)
        # Dec 19: the legend in one row at the plot's top right, as on the main chart; one
        # block with the columns, so it stays on top of them when the plot sits at the bottom.
        if tile.columns:
            st.html(view.stuck_legend_html(tile, title) + view.stuck_html(tile))
        show_source(result, "bvb-ex-stick")


def show_side(result: SearchResult):
    """The side column's card: the Overview (a placeholder line until it loads, last), then
    the Most-discussed stories. Returns the Overview's slot."""
    with st.container(border=True, key="bvbcard-overview"):
        slot = st.empty()
        slot.html(view.overview_loading_html())
        stories = view.side_stories_html(result.top_stories)
        if stories:
            st.html(stories)
    return slot


def show_result(result: SearchResult, typical: float | None,
                typical_by_month: dict[date, float],
                building_growth: float | None = None,
                typical_kept: dict[int, float] | None = None, title: str = "", *,
                reference: Reference | None = None):
    """The topic page, direction A (Dec 18, docs/specs/2026-12-18-prototype-a-design.md):
    one row of four tiles; the main chart (2/3) beside the Overview and Most-discussed
    stories (1/3); the secondary charts side by side; Talk vs. typical full width; then
    What matched and How this works. Returns the Overview's slot, filled last.

    Chart titles state the finding: they come from the report's fixed rules (`reference`,
    the typical topic, is already loaded; no new search). No takeaways and no callouts.
    Rows are keyed so the style can give their cards one height on wide screens;
    Streamlit stacks the columns on phones (the side column drops under the chart).
    """
    building = view.building_only(result)
    written = report(result, reference, building, last_judged_year(LAST_MONTH))
    # Talk vs. building (or, building-only, Hacker News stories) is the third tile.
    row_tiles = (view.building_only_tiles(result, building_growth) if building
                 else view.tiles(result, typical))
    with st.container(key="bvb-tiles"):
        columns = st.columns(4)
        for i, (column, tile) in enumerate(zip(columns, row_tiles)):
            with column:
                show_tile(tile, view.tile_key(tile, i))
        with columns[3]:
            show_stuck(result, typical_kept or {})

    with st.container(key="bvb-toprow"):
        chart, side = st.columns([2, 1])
        with chart:
            if not show_chart(result, building, written.trend_title):
                show_chart_footer(result)
        with side:
            overview_slot = show_side(result)

    show_secondary(result, typical_kept or {}, title, written)
    if not building:                         # hidden on building-only pages, as before
        show_vs_typical(result, typical_by_month)

    # Quieter than the charts: secondary text, no bold (Nov 10 feedback; styled by key).
    with st.expander("What matched: top Hacker News stories and GitHub repos", key="bvb-matched"):
        stories, repos = st.columns(2)
        stories.markdown(f"Top {view.MATCHES_SHOWN} Hacker News stories")
        stories.markdown(view.story_list(result.top_stories))
        repos.markdown(f"Top {view.MATCHES_SHOWN} GitHub repos")
        repos.markdown(view.repo_list(result.top_repos))
    return overview_slot


def request_topic(terms: str, source: str, preset: str | None = None,
                  origin: tuple[str, str | None] | None = None) -> None:
    """Ask for the topic page: the page body turns this into a page switch (a callback can't).

    preset None means: a category topic's best range, else the range in use. origin is
    (from, cat) for the back line; None keeps where the visitor is now.
    """
    st.session_state[NAV_KEY] = {"terms": terms.strip(), "source": source, "preset": preset,
                                 "origin": origin or st.session_state.get(HERE_KEY, ("home", None))}


def compare(key: str) -> None:
    """Enter in a search box or its Measure click: open the topic page for the typed terms."""
    terms = st.session_state.get(key, "").strip()
    if terms:                            # an empty box does nothing (Dec 20: no note)
        request_topic(terms, "typed")


def topic_rows(browse: Browse | None, prefer: str | None = None) -> dict:
    """The category topics by parsed terms, to name a search and pick its range. When two
    topics share terms, one in the `prefer` category wins (the table the visitor came from)."""
    rows = {}
    ordered = sorted(browse.rows, key=lambda r: r.category != prefer) if browse else ()
    for row in ordered:
        try:
            rows.setdefault(parse_query(row.terms), row)
        except ValueError:
            continue
    return rows


def follow_request(browse: Browse | None) -> None:
    """Turn a pending topic request into a switch to the topic page, its search in the address."""
    request = st.session_state.pop(NAV_KEY, None)
    if not request or not request["terms"]:
        return
    preset = request["preset"]
    if preset is None:
        try:
            match = topic_rows(browse).get(parse_query(request["terms"]))
        except ValueError:
            match = None
        preset = match.best_preset if match else None
        # Dec 19: a typed search that isn't a category topic opens on the range in use,
        # unless its data starts later: the page then steps down (show_search_result).
        st.session_state[AUTO_RANGE_KEY] = match is None
    if preset in view.RANGE_PRESETS:
        start, end = view.preset_range(preset, FIRST_MONTH, LAST_MONTH)
    else:
        start = st.session_state.get(START_KEY, DEFAULT_START)
        end = st.session_state.get(END_KEY, LAST_MONTH)
    origin, cat = request["origin"]
    params = {"q": request["terms"], **view.range_params(start, end, FIRST_MONTH, LAST_MONTH),
              "from": origin, **({"cat": cat} if cat else {})}
    st.session_state[PENDING_SOURCE_KEY] = request["source"]
    st.switch_page(TOPIC, query_params=params)


def open_category(target: str) -> None:
    """A grid tile's click: show that category's table ("all": every topic)."""
    st.query_params["cat"] = target


def all_categories() -> None:
    """The table's "← All categories" click: back to the grid."""
    st.query_params.pop("cat", None)


def open_finding(row: TopicRow) -> None:
    """A Home finding's click: the topic page over the past year, where its numbers match."""
    request_topic(row.terms, "home_finding", "Past year", ("home", None))


def open_row(row: TopicRow) -> None:
    """A table row's click: the topic page over the topic's best range."""
    cat = st.query_params.get("cat")
    origin = ("all", None) if cat == "all" else ("category", row.category)
    request_topic(row.terms, "all_topics" if cat == "all" else "category", row.best_preset, origin)


@st.cache_resource
def log_lock() -> threading.Lock:
    """One lock per app process, so visitors' log lines never interleave."""
    return threading.Lock()


def log_search(terms: str, start: date, end: date, include_automated: bool,
               view_kind: str) -> None:
    """Log a search once per visit (reruns of the same search aren't logged again)."""
    key = (terms, start, end, include_automated)
    if st.session_state.get(LOGGED_KEY) == key:
        return
    st.session_state[LOGGED_KEY] = key
    record = searchlog.log_line(terms, st.session_state.get(SOURCE_KEY, "typed"), start, end,
                                include_automated, view_kind, datetime.now(timezone.utc),
                                "owner" if st.session_state.get(OWNER_KEY) else "visitor")
    searchlog.append(Path(data_dir()) / searchlog.LOG_FILE, record, log_lock())


SUGGESTION_TTL = 7 * 24 * 3600


@st.cache_resource
def assist_client() -> anthropic.Anthropic:
    """One API client per app process; reads ANTHROPIC_API_KEY from the environment."""
    return anthropic.Anthropic(max_retries=1, timeout=15.0)


@st.cache_resource
def assist_store() -> dict:
    """Process-wide suggestion cache and today's call count, shared by every visitor."""
    return {"cache": {}, "day": None, "count": 0}


def get_suggestion(topic: str) -> tuple[assist.Suggestion | None, str | None]:
    """The suggestion for a topic (cached, or one new call within the limits), or a message.

    Every call that reaches the API counts against the visitor and the day, success
    or not, because a cut-off or refused reply is still billed. Failures aren't cached.
    """
    store, now = assist_store(), time.time()
    hit = store["cache"].get(topic)
    if hit is not None and now - hit[0] < SUGGESTION_TTL:
        return hit[1], None
    today = time.strftime("%Y-%m-%d")
    if store["day"] != today:
        store["day"], store["count"] = today, 0
    stamps = st.session_state.setdefault(STAMPS_KEY, [])
    blocked = view.limit_message(stamps, now, store["count"])
    if blocked is not None:
        return None, blocked
    try:
        client = assist_client()
    except anthropic.AnthropicError:     # e.g. a saved login profile that can't be read
        return None, view.ASSIST_FAILED
    store["count"] += 1
    stamps.append(now)
    with busy(view.ASSIST_STEPS[0]):
        suggestion = assist.suggest(topic, client)
    if suggestion is None:
        return None, view.ASSIST_FAILED
    store["cache"][topic] = (now, suggestion)
    return suggestion, None


OVERVIEW_TTL = 7 * 24 * 3600


@st.cache_resource
def overview_store() -> dict:
    """Process-wide overview cache (by parsed query) and today's live call count."""
    return {"cache": {}, "day": None, "count": 0}


def get_overview(result: SearchResult, terms: str) -> overview.Overview:
    """The overview for this search: the category text, a cached or new AI one, or the fallback.

    A live call needs an API key, something matched, and room in the limits (20 a day
    overall, 10 an hour per visitor); every call that reaches the API counts. An unusable
    reply is cached as the fallback; a failed call isn't.
    """
    found = overview.category_overview(result.query)
    if found is not None:
        return found
    fallback = overview.about_this_search(terms, view.range_stories(result),
                                          result.gh_range_repos, result.start, result.end)
    store, now = overview_store(), time.time()
    hit = store["cache"].get(result.query)
    if hit is not None and now - hit[0] < OVERVIEW_TTL:
        return hit[1]
    if view.range_stories(result) == 0 and result.gh_range_repos == 0:
        return fallback                  # nothing matched: nothing to describe
    today = time.strftime("%Y-%m-%d")
    if store["day"] != today:
        store["day"], store["count"] = today, 0
    stamps = st.session_state.setdefault(OVERVIEW_STAMPS_KEY, [])
    if not assist.available() or not overview.within_limits(store["count"], stamps, now):
        return fallback
    try:
        client = assist_client()
    except anthropic.AnthropicError:
        return fallback
    store["count"] += 1
    stamps.append(now)
    text = overview.describe(terms, [s.title for s in result.top_stories],
                             [r.name for r in result.top_repos], client)
    if text is None:                     # the call failed: try again on a later search
        return fallback
    if text == overview.UNUSABLE:        # answered but unusable: remember, don't pay again
        store["cache"][result.query] = (now, fallback)
        return fallback
    card = overview.Overview(overview.title_for(result.query), text, overview.AI_SOURCE)
    store["cache"][result.query] = (now, card)
    return card


def show_overview(slot, result: SearchResult, terms: str) -> None:
    """Fill the side column's Overview slot. Called last, so an AI call never delays the
    charts; the spinner shows in the slot."""
    with slot.container():
        with busy("Writing an overview…"):
            card = get_overview(result, terms)
    slot.html(view.overview_html(card))


def ask_for_suggestions(key: str) -> None:
    """The Suggest terms click: remember which topic the panel is for.

    Clicking it right after typing also fires the box's Enter callback; the panel wins,
    so the visitor sees suggestions instead of a search they didn't ask for yet.
    """
    st.session_state.pop(NAV_KEY, None)
    topic = view.topic_key(st.session_state.get(key, ""))
    if len(topic) > view.MAX_TOPIC:
        st.session_state[ASSIST_KEY] = None
        st.session_state[ASSIST_NOTE_KEY] = view.ASSIST_TOO_LONG
        return
    st.session_state[ASSIST_KEY] = topic
    st.session_state[ASSIST_NOTE_KEY] = None if topic else view.ASSIST_EMPTY


def search_with(include: list[str], exclude: list[str], start: date) -> None:
    """The panel's search click: put the ticked terms in the box and close the panel."""
    chosen = [t for t in include if st.session_state.get(f"assist_in::{start}::{t}")]
    dropped = [t for t in exclude if st.session_state.get(f"assist_ex::{start}::{t}")]
    query = view.suggestion_query(chosen, dropped)
    st.session_state[AI_QUERY_KEY] = query     # so the result can say its terms came from AI
    st.session_state[ASSIST_KEY] = None
    request_topic(query, "assist")


def set_start(month: date) -> None:
    """The panel's fair-start click: move the start to when every suggested term exists."""
    st.session_state[START_KEY] = month
    st.session_state[PRESET_KEY] = view.CUSTOM


def pick_preset() -> None:
    """The time-range dropdown changed: apply the preset, or open the Custom dialog."""
    preset = st.session_state[PRESET_KEY]
    if preset == view.CUSTOM:
        st.session_state[DIALOG_KEY] = True
    else:
        st.session_state[START_KEY], st.session_state[END_KEY] = view.preset_range(
            preset, FIRST_MONTH, LAST_MONTH)


def open_dialog() -> None:
    """The custom dates' edit click: open the dialog again."""
    st.session_state[DIALOG_KEY] = True


def close_dialog() -> None:
    """The dialog's ✕ (or a click outside it): close it without changing the range."""
    st.session_state[DIALOG_KEY] = False


def apply_custom() -> None:
    """The dialog's Apply click: search the months now picked and close the dialog."""
    st.session_state[START_KEY] = st.session_state["custom_start"]
    st.session_state[END_KEY] = st.session_state["custom_end"]
    st.session_state[PRESET_KEY] = view.CUSTOM
    close_dialog()


# The dialog stays open across reruns until Apply or ✕, so DIALOG_KEY is cleared
# only by those two, never by simply drawing the dialog.
@st.dialog("Custom time range", on_dismiss=close_dialog)
def custom_range(months: list[date]) -> None:
    """From and To month pickers; Apply closes the dialog and reruns the page."""
    start = st.selectbox("From", months, index=months.index(st.session_state[START_KEY]),
                         format_func=view.month_label, key="custom_start")
    end = st.selectbox("To", months, index=months.index(st.session_state[END_KEY]),
                       format_func=view.month_label, key="custom_end")
    problem = view.range_problem(start, end)
    if problem:
        st.caption(problem)
    st.caption(f"Data runs {view.range_label(months[0], months[-1])}.")
    if st.button("Apply", type="primary", disabled=problem is not None,
                 on_click=apply_custom):
        st.rerun()


def show_range_picker(months: list[date]) -> None:
    """The time-range dropdown, with the months it covers underneath."""
    with st.container(key="bvb-range"):
        _range_picker(months)


def _range_picker(months: list[date]) -> None:
    """show_range_picker's body, inside its keyed container (styled in app/style.py)."""
    st.selectbox("Time range", [*view.RANGE_PRESETS, view.CUSTOM], key=PRESET_KEY,
                 label_visibility="collapsed", on_change=pick_preset)
    if st.session_state.get(DIALOG_KEY):
        custom_range(months)
    span = view.range_label(st.session_state[START_KEY], st.session_state[END_KEY])
    if st.session_state[PRESET_KEY] == view.CUSTOM:
        st.button(span, key="edit_range", type="tertiary", icon=":material/edit:",
                  on_click=open_dialog)
    else:
        st.caption(span)


def show_suggestions(topic: str, start: date, end: date, folder: str,
                     builds: tuple[tuple[str, str], ...]) -> None:
    """The suggestion panel: checkboxes with our own counts and history checks.

    Checkbox keys include the start month, so a new range re-applies the defaults.
    """
    suggestion, note = get_suggestion(topic)
    if suggestion is None:
        st.caption(note)
        st.session_state[ASSIST_KEY] = None   # retry only on the next click, never on a rerun
        return
    include = [t.term for t in suggestion.include]
    exclude = [t.term for t in suggestion.exclude]
    with busy(view.ASSIST_STEPS[1]) as say:
        counts = cached_counts(tuple(include), start, end, folder, builds)
        say(view.ASSIST_STEPS[2])
        history = cached_history(tuple(include), folder, builds)
    checks = {t.term: view.term_check(t.since, *history[t.term], *counts[t.term], start)
              for t in suggestion.include}
    with st.container(border=True, key="bvbcard-suggest"):
        st.markdown(view.suggestion_header(topic, len(suggestion.include)))
        for term in suggestion.include:
            check = checks[term.term]
            label = f"{view.escape_markdown(term.term)} — {view.count_label(*counts[term.term])}"
            st.checkbox(label, value=check.checked, key=f"assist_in::{start}::{term.term}")
            for line in (view.escape_markdown(term.reason), check.note, check.side):
                if line:                 # the reason in plain sight, not a hover (Dec 20)
                    st.caption(line)
        if suggestion.exclude:
            st.caption(view.EXCLUDE_LINE)
        for term in suggestion.exclude:
            # Opt-in: an exclude removes every match containing it (Oct 14 quality check).
            st.checkbox(f"−{view.escape_markdown(term.term)}", value=False,
                        key=f"assist_ex::{start}::{term.term}")
            st.caption(view.escape_markdown(term.reason))
        fair = view.fair_start([c.new_since for c in checks.values() if c.new_since], end)
        if fair is not None:
            st.button(view.start_label(fair), key="fair_start", on_click=set_start,
                      args=(fair,))
        ticked = [t for t in include if st.session_state.get(f"assist_in::{start}::{t}")]
        st.caption(view.suggestion_summary(len(ticked), sum(counts[t][0] for t in ticked),
                                           sum(counts[t][1] for t in ticked)))
        st.button("Search with these terms", key="assist_search", disabled=not ticked,
                  on_click=search_with, args=(include, exclude, start))


@st.cache_data(show_spinner=False)   # busy() shows the status (Dec 19)
def cached_history(terms: tuple[str, ...], folder: str, builds: tuple[tuple[str, str], ...]
                   ) -> dict[str, tuple[date | None, date | None]]:
    """term_history on its own cursor; `builds` keys the cache like cached_search."""
    with slots.search_slot(), connection(folder).cursor() as cur:
        return term_history(cur, list(terms))


@st.cache_data(show_spinner=False)   # busy() shows the status (Dec 19)
def cached_counts(terms: tuple[str, ...], start: date, end: date, folder: str,
                  builds: tuple[tuple[str, str], ...]) -> dict[str, tuple[int, int]]:
    """term_counts on its own cursor; `builds` keys the cache like cached_search."""
    with slots.search_slot(), connection(folder).cursor() as cur:
        return term_counts(cur, list(terms), start, end)


def main() -> None:
    """The tabs (Home, Categories, Our data) plus the hidden topic page; reruns on every input."""
    st.set_page_config(page_title="Buzz vs. Build", layout="wide")
    style.inject()
    st.logo("app/static/logo.svg", size="large")
    check_owner()
    if os.environ.get(WARM_ENV) == "1":
        warm_chips(data_dir())
    st.navigation([HOME, CATEGORIES, OUR_DATA, TOPIC], position="top").run()


def check_owner() -> None:
    """Mark or unmark this browser from ?owner=..., else recognize its cookie (once a visit).

    The code never stays in the address, so a shared link can't carry it.
    """
    code = owner.token()
    asked = st.query_params.get("owner")
    if asked is not None:
        st.query_params.pop("owner")
        if code and asked == owner.OFF:
            st.html(owner.cookie_script(None), unsafe_allow_javascript=True)
            st.session_state[OWNER_KEY] = False
            st.toast("This browser is no longer marked as yours.")
            return
        if owner.matches(asked, code):
            st.html(owner.cookie_script(code), unsafe_allow_javascript=True)
            st.session_state[OWNER_KEY] = True
            st.toast("This browser is now marked as yours: your searches are logged as owner.")
            return
    if OWNER_KEY not in st.session_state:
        st.session_state[OWNER_KEY] = owner.matches(owner.cookie_value(), code)


def show_bar(key: str) -> None:
    """The one search bar (Home and the topic page's pop-up): box, Suggest terms, Measure →."""
    with st.container(key=f"bvb-bar-{key}"):
        # Dec 17: uppercase mono labels are wider; "MEASURE →" needs ~19% of the bar.
        columns = st.columns([6, 2.2, 1.9] if assist.available() else [6, 1.6],
                             vertical_alignment="center")
        columns[0].text_input("Topic", key=key, placeholder=f"Search a technology, e.g. {EXAMPLE}",
                              label_visibility="collapsed", on_change=compare, args=(key,))
        if assist.available():         # Suggest left of Measure (Nov 10 feedback)
            columns[1].button("Suggest terms", key="suggest", on_click=ask_for_suggestions,
                              args=(key,), width="stretch")
        columns[-1].button("Measure →", key=f"compare_{key}", type="primary", on_click=compare,
                           args=(key,), width="stretch")
    st.caption(view.SUGGEST_HINT if assist.available() else HELP_LINE)


def show_assist(key: str, start: date, end: date, narrow: bool = False) -> None:
    """A note for the bar (asked with an empty box, say), or the suggestion panel.

    `narrow` (the topic page) puts it in two-thirds of the width. The columns are made only
    when there's something to show: an empty row still adds a gap to the page (Dec 19).
    """
    terms = st.session_state.get(key, "")
    note = st.session_state.get(ASSIST_NOTE_KEY)
    panel_topic = st.session_state.get(ASSIST_KEY)
    if panel_topic and panel_topic != view.topic_key(terms):
        # The topic changed: close the panel for good, so typing the old topic back
        # never reopens it (or makes a paid call nobody clicked for).
        st.session_state[ASSIST_KEY] = panel_topic = None
    if not note and not (panel_topic and assist.available()):
        return
    with st.columns([2, 1])[0] if narrow else nullcontext():
        if note:
            st.caption(note)
            st.session_state[ASSIST_NOTE_KEY] = None
        else:
            try:
                show_suggestions(panel_topic, start, end, data_dir(),
                                 build_ids(connection(data_dir())))
            except (duckdb.Error, RuntimeError):   # data unreadable; a search would say why
                st.caption(view.ASSIST_FAILED)


def home_page() -> None:
    """Home (Nov 10): the tagline, one search bar, and a strip of up to four findings
    (direction A, Dec 18) whose header links to every topic; without findings, a link to
    Categories. No charts."""
    browse = page_browse(data_dir())
    if st.query_params.get("q"):             # an old-style link (/?q=...): open its topic page
        st.session_state[PENDING_SOURCE_KEY] = "link"
        st.switch_page(TOPIC, query_params=st.query_params.to_dict())
    st.session_state[HERE_KEY] = ("home", None)
    st.session_state.pop(APPLIED_KEY, None)  # so arriving at the topic page always applies its address
    follow_request(browse)
    st.session_state.setdefault(START_KEY, DEFAULT_START)
    st.session_state.setdefault(END_KEY, LAST_MONTH)
    with st.container(key="bvb-home"):
        st.html(landing.tagline_html())
        show_bar(HOME_TERMS_KEY)
        show_assist(HOME_TERMS_KEY, st.session_state[START_KEY], st.session_state[END_KEY])
        findings = home_findings(browse, limit=landing.FINDINGS_SHOWN) if browse is not None else []
        if findings:
            count = len({row.category for row in browse.rows})
            landing.show_findings(findings, len(browse.rows), count, CATEGORIES,
                                  open_finding)
        elif browse is not None:
            count = len({row.category for row in browse.rows})
            st.page_link(CATEGORIES, label=f"Or browse {len(browse.rows)} topics in {count} categories →")
        else:
            st.page_link(CATEGORIES, label="Browse categories →")


def categories_page() -> None:
    """Categories (Nov 10): a tile per category, then a category's (or every topic's) table."""
    browse = page_browse(data_dir())
    st.session_state[HERE_KEY] = ("home", None)
    st.session_state.pop(APPLIED_KEY, None)  # so arriving at the topic page always applies its address
    follow_request(browse)
    if browse is None:
        st.html('<h1 class="bvb-page-title">Categories</h1>')
        st.info(CATEGORIES_MISSING)
        return
    tiles = category_tiles(browse)
    window = view.window_label(LAST_MONTH)
    if view.renamed_category(st.query_params.get("cat")):   # an old link still opens it
        st.query_params["cat"] = view.renamed_category(st.query_params["cat"])
    cat = st.query_params.get("cat")
    if cat != "all" and cat not in {tile.category for tile in tiles}:
        st.html('<h1 class="bvb-page-title">Categories</h1>'
                f'<p class="bvb-note">{len(browse.rows)} topics in {len(tiles)} categories. '
                f"Change in share over 12 months ({window}). Lines: "
                f'<span class="bvb-talk">{view.LEGEND[view.HN]}</span> and '
                f'<span class="bvb-build">{view.LEGEND[view.GH]}</span> '
                "for each category's biggest gap, past two years.</p>")
        landing.show_grid(tiles, len(browse.rows), open_category)
        return
    st.button("← All categories", key="all_categories", type="tertiary", on_click=all_categories)
    rows = all_topics(browse) if cat == "all" else [r for r in browse.rows if r.category == cat]
    st.html(f'<h1 class="bvb-page-title">{escape("All topics" if cat == "all" else cat)}</h1>'
            f'<p class="bvb-note">Change in share over 12 months ({window}). Typical topic: talk '
            f"{view.format_momentum(browse.talk.median)}, building "
            f"{view.format_momentum(browse.build.median)}.</p>")
    how = st.segmented_control("Sort by", SORTS, default=SORTS[0], key=SORT_KEY, required=True)
    landing.show_table(sort_rows(rows, how or SORTS[0]), cat == "all", open_row)
    st.html('<p class="bvb-note">Click a topic to see its full chart. '
            '<a href="/our-data" target="_self">About these numbers →</a></p>')


def apply_address() -> None:
    """Put the address's search into session state when the address changed since this page
    last wrote it: a new link, a page switch, or the browser's back button."""
    params = st.query_params.to_dict()
    if params == st.session_state.get(APPLIED_KEY):
        return
    terms = params.get("q", "").strip()
    preset, start, end = view.range_from_params(params, FIRST_MONTH, LAST_MONTH)
    origin = params.get("from") if params.get("from") in ORIGINS else "home"
    st.session_state.update({TERMS_KEY: terms, EDIT_KEY: terms, PRESET_KEY: preset,
                             START_KEY: start, END_KEY: end, DIALOG_KEY: False, ASSIST_KEY: None,
                             ASSIST_NOTE_KEY: None,    # a note never follows a page change
                             ORIGIN_KEY: (origin, params.get("cat"))})
    st.session_state[SOURCE_KEY] = st.session_state.pop(PENDING_SOURCE_KEY, "link")
    st.session_state[APPLIED_KEY] = params


def write_address(terms: str) -> None:
    """Write the search and range now in use back to the address, so it can be shared."""
    origin, cat = st.session_state.get(ORIGIN_KEY, ("home", None))
    params = {"q": terms, **view.range_params(st.session_state[START_KEY], st.session_state[END_KEY],
                                              FIRST_MONTH, LAST_MONTH),
              "from": origin, **({"cat": cat} if cat else {})}
    if st.query_params.to_dict() != params:
        st.query_params.from_dict(params)
    st.session_state[APPLIED_KEY] = params


def show_topic_header(terms: str, browse: Browse | None, months: list[date]) -> str:
    """The back line, the topic's name with "?", the terms chip (✎ opens the bar), the range.

    Returns the topic's name as shown."""
    origin, cat = st.session_state.get(ORIGIN_KEY, ("home", None))
    labels = {query: row.label for query, row in topic_rows(browse, cat).items()}
    title = view.topic_title(terms, labels)
    with st.container(key="bvb-topichead"):
        with st.container(horizontal=True, gap="small", key="bvb-crumbs"):
            for label, page, link_cat in view.back_line(origin, cat):
                st.page_link(HOME if page == "home" else CATEGORIES, label=label,
                             query_params={"cat": link_cat} if link_cat else None)
        name, controls = st.columns([3, 2], vertical_alignment="bottom")
        with name, st.container(horizontal=True, vertical_alignment="center", key="bvb-titlerow"):
            st.html(f'<h1 class="bvb-topic">{escape(title)}</h1>', width="content")
            with st.popover("?", key="how_this_works", help="How this works"):
                st.markdown(view.about_text(len(REFERENCE_TERMS)))
        with controls, st.container(horizontal=True, horizontal_alignment="right",
                                     key="bvb-controls"):
            with st.popover(f"{view.escape_markdown(terms)} ✎", key="edit_search"):
                show_bar(EDIT_KEY)
            show_range_picker(months)
    return title


def topic_page() -> None:
    """The topic page (Nov 10): hidden from the tabs; its address carries the search."""
    browse = page_browse(data_dir())
    follow_request(browse)
    apply_address()
    st.session_state[HERE_KEY] = st.session_state.get(ORIGIN_KEY, ("home", None))
    st.session_state.setdefault(START_KEY, DEFAULT_START)
    st.session_state.setdefault(END_KEY, LAST_MONTH)
    st.session_state.setdefault(PRESET_KEY, view.preset_for(
        st.session_state[START_KEY], st.session_state[END_KEY], FIRST_MONTH, LAST_MONTH))
    terms = st.session_state.get(TERMS_KEY, "")
    if not terms:
        st.markdown("Search for a technology from Home, or browse Categories.")
        st.page_link(HOME, label="← Home")
        st.page_link(CATEGORIES, label="Categories →")
        return
    auto = st.session_state.pop(AUTO_RANGE_KEY, False)
    if NEW_RANGE_KEY in st.session_state:   # a typed search stepping down (Dec 19)
        preset, start, end = st.session_state.pop(NEW_RANGE_KEY)
        st.session_state.update({PRESET_KEY: preset, START_KEY: start, END_KEY: end})
    title = show_topic_header(terms, browse, month_range(FIRST_MONTH, LAST_MONTH))
    write_address(terms)
    start, end = st.session_state[START_KEY], st.session_state[END_KEY]
    note = st.session_state.get(RANGE_NOTE_KEY)
    if note and note[1:] == (start, end):
        st.html(f'<p class="bvb-note bvb-range-note">{escape(note[0])}</p>')
    show_assist(EDIT_KEY, start, end, narrow=True)
    show_search_result(terms, start, end, title, auto=auto)


@contextmanager
def busy(text: str):
    """The site's status while work runs (Dec 19, option 2 "Ruled bar" in
    docs/specs/assets/2026-12-19-search-status-options.html): a ruled panel with the words,
    a seconds counter, and a sliding bar. Yields a function that changes the words."""
    slot = st.empty()
    say = lambda words: slot.html(view.status_html(words))   # noqa: E731
    say(text)
    try:
        yield say
    finally:
        slot.empty()


def opening_range(terms: str, result: SearchResult, include_automated: bool, folder: str,
                  builds) -> str | None:
    """Dec 19: the shorter preset a typed search should open on when its lines don't start
    in the range in use (the Categories rule, core.verdict.opening_preset); else None."""
    quiet = view.building_only(result)
    if lines_start(result, quiet):
        return None
    presets = view.shorter_presets(st.session_state.get(PRESET_KEY, view.CUSTOM))
    if len(presets) < 2:
        return None

    def run(preset: str) -> SearchResult | None:
        try:
            return cached_search(terms, *view.preset_range(preset, FIRST_MONTH, LAST_MONTH),
                                 include_automated, folder, builds)
        except ValueError:
            return None
    pick = opening_preset(run, presets, quiet)
    if pick == presets[0] or not lines_start(run(pick), quiet):
        return None                      # no shorter range does better: keep the one in use
    return pick


def show_search_result(terms: str, start: date, end: date, title: str = "",
                       auto: bool = False) -> None:
    """Search the terms and draw the result (or say why there's none); the Overview loads last.

    `auto` (a typed search just opened): when the lines don't start in this range, switch
    to the longest shorter range where they do, with a note saying so (Dec 19)."""
    def message():
        """Two-thirds of the width for a message; made only when one shows (Dec 19)."""
        return st.columns([2, 1])[0]
    folder = data_dir()
    include_automated = st.session_state.get(INCLUDE_KEY, False)   # the toggle, from the last run
    try:
        with busy(SEARCHING):
            builds = build_ids(connection(folder))
            result = cached_search(terms, start, end, include_automated, folder, builds)
            pick = opening_range(terms, result, include_automated, folder, builds) if auto else None
            if pick is not None:             # the range picker is drawn: switch next run
                new_start, new_end = view.preset_range(pick, FIRST_MONTH, LAST_MONTH)
                st.session_state[NEW_RANGE_KEY] = (pick, new_start, new_end)
                st.session_state[RANGE_NOTE_KEY] = (view.range_note(title or terms, pick),
                                                    new_start, new_end)
                st.rerun()
            reference = cached_reference(folder, builds, reference_stamp(Path(folder)))
    except duckdb.Error:                 # a file missing or half-copied
        message().error(DATA_ERROR)
        return
    except ValueError as error:          # bad terms or range; search() wrote the message
        log_search(terms, start, end, include_automated, "invalid")
        message().warning(view.escape_markdown(str(error)))
        return
    except RuntimeError as error:        # files from different builds; names the fix
        message().error(view.escape_markdown(str(error)))
        return
    log_search(terms, start, end, include_automated,
               "building_only" if view.building_only(result) else "normal")
    show_offer(result, terms)
    about_slot = show_result(result, typical_ratio(result, reference),
                             typical_series(result, reference,
                                            [row.month for row in result.months]),
                             typical_building_growth(result, reference),
                             typical_retention(result, reference), title,
                             reference=reference)
    show_overview(about_slot, result, terms)   # last, so it never delays the charts


# Searches whose terms someone already chose with care: no offer of suggested terms.
CURATED_SOURCES = ("assist", "category", "all_topics", "home_finding")


def show_offer(result: SearchResult, terms: str) -> None:
    """Under a thin typed search, offer suggested terms (Dec 20); the click opens the panel
    above the result, for the search text as the topic. Not on a building-only page: it
    already says talk is too thin, and new terms rarely change that."""
    note = view.few_matches_note(result)
    if (note is None or not assist.available() or view.building_only(result)
            or st.session_state.get(SOURCE_KEY) in CURATED_SOURCES
            or st.session_state.get(ASSIST_KEY) == view.topic_key(terms)):
        return
    with st.columns([2, 1])[0], st.container(horizontal=True, vertical_alignment="center",
                                              key="bvb-offer"):
        st.caption(note, width="content")
        st.button(view.OFFER_BUTTON, key="offer_suggest", type="tertiary",
                  on_click=ask_for_suggestions, args=(EDIT_KEY,))


HOME = st.Page(home_page, title="Home", default=True)
CATEGORIES = st.Page(categories_page, title="Categories",
                     url_path="categories")
OUR_DATA = st.Page("our_data.py", title="Our data", url_path="our-data")
TOPIC = st.Page(topic_page, title="Topic", url_path="topic", visibility="hidden")
main()
