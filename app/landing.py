"""Home's hero and findings, the Categories grid, and the topic tables (Nov 10 split).

HTML builders plus the Streamlit blocks that place them. Every word comes from our
own constants and the category file, and is escaped anyway.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from html import escape

import streamlit as st

from app import view
from core.browse import CategoryTile, Finding, TopicRow
from core.metrics import add_months

TAGLINE = "Is anyone actually building it?"   # Dec 17 instrument look
LEDE = ("Type a technology. We measure how much Hacker News talks about it against how much "
        "GitHub builds it, every month since 2015.")
QUIET = "Quiet"      # a building-only topic's Talk cell
GRID_COLUMNS = 3


def tagline_html() -> str:
    """Home's channel line, the question, and the one-sentence explainer (Dec 17)."""
    return ('<div class="bvb-home-hero"><div class="bvb-channels">'
            '<span class="bvb-ch bvb-ch-talk">CH1 · Talk · Hacker News stories</span>'
            '<span class="bvb-ch bvb-ch-build">CH2 · Build · GitHub pushes</span></div>'
            f'<h1 class="bvb-tagline">{TAGLINE}</h1><p class="bvb-lede">{LEDE}</p></div>')


def _changes(row: TopicRow) -> str:
    """The two 12-month changes, talk then building, in their colors."""
    return (f'<span class="bvb-talk">{view.format_momentum(row.talk)}</span> '
            f'<span class="bvb-build">{view.format_momentum(row.build)}</span>')


def category_tile_html(tile: CategoryTile) -> str:
    """A grid tile: the category, its topic count, and its biggest-gap topic's lines and changes."""
    head = (f'<div class="bvb-ctile-name">{escape(tile.category)}</div>'
            f'<div class="bvb-ctile-count">{tile.topics} topics</div>')
    if tile.gap is None:
        return f'<div class="bvb-card bvb-ctile"><div class="bvb-ctile-head"><div>{head}</div></div></div>'
    gap = tile.gap
    lines = view.sparkline_img(gap.talk_series, gap.build_series, 96, 36, gap.label,
                               css_class="bvb-ctile-spark")
    return (f'<div class="bvb-card bvb-ctile"><div class="bvb-ctile-head"><div>{head}</div>{lines}</div>'
            f'<div class="bvb-ctile-gap"><span class="bvb-muted">Biggest gap:</span> '
            f'{escape(gap.label)} {_changes(gap)}</div></div>')


def all_topics_tile_html(count: int) -> str:
    """The grid's last tile: every topic in one table."""
    return (f'<div class="bvb-card bvb-ctile bvb-ctile-all"><div class="bvb-ctile-name">'
            f'Browse all {count} topics →</div><div class="bvb-ctile-count">'
            "One table, sortable by talk, building, or stories.</div></div>")


def head_html() -> str:
    """The table's column names."""
    cells = ("Topic", "2 years", "Talk", "Building", "Signal")
    return ('<div class="bvb-row bvb-row-head">' + "".join(f"<span>{c}</span>" for c in cells)
            + '<span class="bvb-row-stories">Stories</span></div>')


def row_html(row: TopicRow, show_category: bool = False) -> str:
    """One table line: Topic (and its category) · 2-year lines · Talk · Building · Signal · Stories."""
    muted = " bvb-row-thin" if row.signal == "Thin data" else ""
    category = (f'<span class="bvb-row-cat">{escape(row.category)}</span>' if show_category else "")
    lines = view.sparkline_img(row.talk_series, row.build_series, 72, 24, row.label,
                               css_class="bvb-row-spark")
    return (f'<div class="bvb-row{muted}"><span class="bvb-row-topic">{escape(row.label)}{category}</span>'
            f'<span class="bvb-row-lines">{lines}</span>'
            f'<span class="bvb-talk">{QUIET if row.quiet else view.format_momentum(row.talk)}</span>'
            f'<span class="bvb-build">{view.format_momentum(row.build)}</span>'
            f'<span class="bvb-signal">{escape(row.signal)}</span>'
            f'<span class="bvb-row-stories">{row.stories_12m:,}</span></div>')


def show_grid(tiles: list[CategoryTile], total: int, on_open: Callable[[str], None]) -> None:
    """The Categories grid: a tile per category, then the all-topics tile; whole tiles click."""
    cells = [(category_tile_html(t), t.category, f"Open {t.category}") for t in tiles]
    cells.append((all_topics_tile_html(total), "all", "Browse all topics"))
    with st.container(key="bvb-grid"):
        for start in range(0, len(cells), GRID_COLUMNS):
            for i, column in enumerate(st.columns(GRID_COLUMNS), start):
                if i >= len(cells):
                    break
                html, target, label = cells[i]
                with column.container(key=f"bvbtap-cat-{i}"):
                    st.html(html)
                    st.button(label, key=f"cat_open_{i}", on_click=on_open, args=(target,))


def show_table(rows: list[TopicRow], show_category: bool,
               on_open: Callable[[TopicRow], None]) -> None:
    """A table of topics; each row opens its topic page."""
    with st.container(key="bvb-table"):
        st.html(head_html())
        for i, row in enumerate(rows):
            with st.container(key=f"bvbtap-row-{i}"):
                st.html(row_html(row, show_category))
                st.button(f"Open {row.label}", key=f"row_open_{i}", on_click=on_open, args=(row,))


# Home's findings (Dec 17, spec "Home findings"): a ruled panel under the search bar.

FINDINGS_RULE = ("A finding is shown only when it beats 9 in 10 everyday tech topics for three "
                 "months running and rests on enough data.")


def findings_title(end: date) -> str:
    """The panel's header: the last month against the same month a year earlier."""
    return f"Findings · {view.month_label(end)} vs. {view.month_label(add_months(end, -12))}"


def findings_link(total: int) -> str:
    """The header's link to every topic (`total` comes from the category file)."""
    return f"All {total} topics →"


def findings_foot_html(typical_talk: float, typical_build: float) -> str:
    """The muted line under the rows: the typical topic's changes and when a finding shows."""
    return ('<p class="bvb-ffoot">Typical topic, same months: talk '
            f'<span class="bvb-talk">{view.format_growth(typical_talk)}</span>, building '
            f'<span class="bvb-build">{view.format_growth(typical_build)}</span>. {FINDINGS_RULE}</p>')


def show_findings(findings: list[Finding], typical_talk: float, typical_build: float, end: date,
                  total: int, categories, on_open: Callable[[TopicRow], None]) -> None:
    """The findings panel: header (with a link to `categories`, All topics), a clickable row
    per finding, and the foot line. Draws nothing when there are no findings.

    The panel is built in parts, not one HTML string: each row carries its own invisible
    button (the tables' button-over-row), and the header link is a Streamlit page link.
    """
    if not findings:
        return
    with st.container(key="bvb-findings"):
        with st.container(horizontal=True, vertical_alignment="center", key="bvb-findhead"):
            st.html(f'<span class="bvb-fhead">{escape(findings_title(end))}</span>')
            st.page_link(categories, label=findings_link(total), query_params={"cat": "all"})
        for i, finding in enumerate(findings):
            with st.container(key=f"bvbtap-find-{i}"):
                st.html(view.finding_html(finding, i + 1))
                st.button(f"Open {finding.row.label}", key=f"find_open_{i}", on_click=on_open,
                          args=(finding.row,))
        st.html(findings_foot_html(typical_talk, typical_build))
