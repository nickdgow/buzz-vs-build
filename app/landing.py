"""The editorial landing view (redesign, Nov 5): tagline, story card, and gap cards.

Shown only while the search box is empty. The story and gap cards come from the
prebuilt category file, so they load instantly. Every word on these cards comes
from our own constants and data file, and is escaped anyway.
"""

from __future__ import annotations

from collections.abc import Callable
from html import escape

import streamlit as st

from app import view
from core.browse import TopicRow
from core.search import LAST_MONTH

TAGLINE = ("Hype is noise.", "Code is signal.")
QUIET = "Quiet"      # a building-only topic's Talk cell
OnOpen = Callable[[TopicRow, str], None]


def show_tagline() -> None:
    """The two-line serif tagline and the one-line explainer."""
    st.html(f'<div class="bvb-hero"><h1 class="bvb-tagline">{TAGLINE[0]}<br>{TAGLINE[1]}</h1>'
            '<p class="bvb-lede">Hacker News shows what the tech world is '
            '<span class="bvb-talk">talking about</span>. GitHub shows what it\'s actually '
            '<span class="bvb-build">building</span>.</p></div>')


def _numbers(row: TopicRow) -> str:
    """The two 12-month changes, talk then building."""
    return (f'<span class="bvb-talk">{view.format_momentum(row.talk)}</span> talk · '
            f'<span class="bvb-build">{view.format_momentum(row.build)}</span> building')


def show_story(row: TopicRow, on_open: OnOpen) -> None:
    """'This year's sharpest split': the topic, its two-year lines, both changes, one sentence."""
    with st.container(key="bvbtap-story"):
        st.html(
            '<div class="bvb-card bvb-story">'
            "<div class=\"bvb-label\">This year's sharpest split</div>"
            f'<h3 class="bvb-story-title">{escape(row.label)}</h3>'
            f"{view.sparkline_img(row.talk_series, row.build_series, 520, 120, row.label)}"
            '<div class="bvb-nums">'
            f'<div><b class="bvb-talk">{view.format_momentum(row.talk)}</b>talk</div>'
            f'<div><b class="bvb-build">{view.format_momentum(row.build)}</b>building</div></div>'
            f'<p class="bvb-story-line">{view.story_sentence(row.talk, row.build)} '
            '<span class="bvb-more">See why →</span></p>'
            f'<div class="bvb-note">12-month change in share, {view.window_label(LAST_MONTH)}'
            "</div></div>")
        st.button(f"Open {row.label}", key="story_open", on_click=on_open,
                  args=(row, "featured"))


def show_gap_cards(rows: list[TopicRow], on_open: OnOpen) -> None:
    """Up to three more big talk-vs-building gaps, one card each."""
    for i, (column, row) in enumerate(zip(st.columns(3), rows)):
        with column.container(key=f"bvbtap-gap-{i}"):
            st.html(f'<div class="bvb-card bvb-gap"><div class="bvb-label">'
                    f"{escape(row.category)}</div><strong>{escape(row.label)}</strong>"
                    f"<div>{_numbers(row)}</div></div>")
            st.button(f"Open {row.label}", key=f"gap_open_{i}", on_click=on_open,
                      args=(row, "featured"))


def show_category_chips(names: list[str], key: str, on_change: Callable[[], None]) -> str | None:
    """The 'Browse by category' chips; returns the chosen category, or None."""
    return st.pills("Browse by category", names, key=key, on_change=on_change)


def _row_html(row: TopicRow | None) -> str:
    """One table line: Topic · Talk · Building · Signal · Stories (or the header when None)."""
    if row is None:
        cells = ("Topic", "Talk", "Building", "Signal", "Stories")
        return ('<div class="bvb-row bvb-row-head">'
                + "".join(f"<span>{c}</span>" for c in cells[:4])
                + f'<span class="bvb-row-stories">{cells[4]}</span></div>')
    muted = " bvb-row-thin" if row.signal == "Thin data" else ""
    return (f'<div class="bvb-row{muted}"><span class="bvb-row-topic">{escape(row.label)}</span>'
            f'<span class="bvb-talk">{QUIET if row.quiet else view.format_momentum(row.talk)}</span>'
            f'<span class="bvb-build">{view.format_momentum(row.build)}</span>'
            f'<span class="bvb-signal">{escape(row.signal)}</span>'
            f'<span class="bvb-row-stories">{row.stories_12m:,}</span></div>')


def show_category_table(category: str, rows: list[TopicRow], talk_median: float,
                        build_median: float, on_open: OnOpen) -> None:
    """A category's topics, strongest movers first; each row opens its full search."""
    st.html(f'<div class="bvb-table-head"><h3 class="bvb-table-title">{escape(category)}</h3>'
            f'<p class="bvb-note">Change in share over 12 months '
            f"({view.window_label(LAST_MONTH)}). Typical topic: talk "
            f"{view.format_momentum(talk_median)}, building "
            f"{view.format_momentum(build_median)}.</p></div>")
    with st.container(key="bvb-table"):
        st.html(_row_html(None))
        for i, row in enumerate(rows):
            with st.container(key=f"bvbtap-row-{i}"):
                st.html(_row_html(row))
                st.button(f"Open {row.label}", key=f"row_open_{i}", on_click=on_open,
                          args=(row, "category"))
    st.html('<p class="bvb-note">Click a topic to see its full chart and verdict. '
            '<a href="/our-data" target="_self">About these numbers →</a></p>')
