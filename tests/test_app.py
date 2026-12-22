"""Smoke tests: the Streamlit page runs on sample data and never shows a crash."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app import slots, view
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


TILES = ["Hacker News (HN) stories", "GitHub (GH) pushes", "Talk vs. building", "Repo retention"]   # Dec 17: one row of four


def base_label(metric) -> str:
    """A tile's label without its flag badges (redesign, Nov 6)."""
    return metric.label.split(" :orange-badge[")[0]


def set_range(at, start, end):
    """Set a custom range, as the Custom dialog's Apply does, then rerun."""
    at.session_state["start"], at.session_state["end"] = start, end
    at.session_state["range_preset"] = "Custom…"
    at.run()


def page_hash(at, url_path: str) -> str:
    """The registered page with this url_path ("" is Home, the default)."""
    if not url_path:
        return ""
    return next(h for h, info in at._registered_pages.items() if info.get("url_pathname") == url_path)


def follow_pages(at):
    """Make the test app keep its page like a browser does.

    AppTest reruns the default page after an st.switch_page; a browser stays on
    /topic. After any run whose address carries a search (only the topic page keeps
    q), the next run stays on the topic page. Uses AppTest internals (_run,
    _page_hash, _registered_pages): test-only, recheck on a Streamlit upgrade.
    """
    inner = at._run

    def run(widget_state=None, timeout=None):
        result = inner(widget_state, timeout)
        if at.query_params.get("q"):
            at._page_hash = page_hash(at, "topic")
        return result
    at._run = run
    return at


def open_page(at, url_path: str, **params):
    """Open a page by its address, as typing it in the browser would."""
    if not at._registered_pages:
        at.run()
    at.query_params.clear()
    at.query_params.update(params)
    at._page_hash = page_hash(at, url_path)
    return at.run()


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
        (repo_id, name, m, pushes, 0, 2)
        for m in MONTHS
        for repo_id, name, pushes in [(1, "ros2/ros2", 10), (2, "acme/ros_tools", 20),
                                      (3, "acme/ros-status", 700)]])   # 350 each: automated
    write_parquet(tmp_path / "gh_totals.parquet", GH_TOTALS_SCHEMA,
                  [(m, 1000, 0, 0) for m in MONTHS])
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    monkeypatch.setenv("BUZZ_VS_BUILD_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)   # no suggest button, no real calls
    return follow_pages(AppTest.from_file(APP, default_timeout=30))


def test_search_shows_tiles_chart_and_lists(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert [base_label(m) for m in at.metric] == TILES
    assert at.get("plotly_chart")
    assert any(c.value.startswith("Both lines start at 100.") for c in at.caption)
    # ros2/ros2 doesn't match "ros" (whole words; digits are literal), so one repo shows.
    assert any("https://github.com/acme/ros_tools" in md.value for md in at.markdown)


def test_bad_term_shows_warning(sample_app):
    at = sample_app.run()
    at.text_input[0].input("-ros").run()
    assert not at.exception
    assert not at.metric
    assert "at least one topic" in at.warning[0].value


def test_missing_data_shows_error(tmp_path, monkeypatch):
    monkeypatch.setenv("BUZZ_VS_BUILD_DATA_DIR", str(tmp_path / "empty"))
    at = follow_pages(AppTest.from_file(APP, default_timeout=30)).run()
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert at.error[0].value == DATA_ERROR


def automated_caption(at) -> str | None:
    return next((c.value for c in at.caption if "automated" in c.value), None)


def test_automated_repos_are_disclosed_and_can_be_included(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert automated_caption(at).startswith("Left out 1 automated repo")
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert automated_caption(at).startswith("Including 1 automated repo")
    at.text_input[0].input("ros2").run()      # matches no automated repo
    assert not at.exception
    assert automated_caption(at) is None


def test_toggle_stays_on_across_searches_without_automated_repos(sample_app):
    # Found by the final review: the toggle's state vanished when it wasn't drawn.
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    at.toggle[0].set_value(True).run()
    at.text_input[0].input("ros2").run()      # matches no automated repo
    assert at.toggle[0].value is True          # still shown, still on: it changes the totals
    at.text_input[0].input("-ros").run()       # a warning, no result
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert automated_caption(at).startswith("Including 1 automated repo")


def test_no_chart_puts_the_notes_where_the_chart_goes(sample_app):
    at = sample_app.run()
    at.text_input[0].input("zzzz").run()        # matches nothing in the sample
    assert not at.exception
    assert not at.get("plotly_chart")
    assert any("No Hacker News stories match" in c.value for c in at.caption)
    assert len(at.warning) == 0


def test_automated_toggle_sits_in_the_chart_card(sample_app):
    # Oct 13: the toggle and its line go right under the chart; Dec 11: inside its card.
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    chart_column = next(column for column in at.columns if column.get("plotly_chart"))
    assert chart_column.get("toggle")
    assert any(c.value.startswith("Left out 1 automated repo") for c in chart_column.caption)


def test_charts_cannot_be_zoomed_dragged_or_toggled(sample_app):
    # A stray click or drag used to zoom a chart or hide a line, with no obvious way back.
    import json
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    charts = at.get("plotly_chart")
    assert len(charts) == 2
    for chart in charts:
        layout = json.loads(chart.proto.spec)["layout"]
        config = json.loads(chart.proto.config)
        assert layout["dragmode"] is False
        assert layout["legend"]["itemclick"] is False
        assert layout["legend"]["itemdoubleclick"] is False
        axes = [value for key, value in layout.items() if key.startswith(("xaxis", "yaxis"))]
        assert axes and all(axis["fixedrange"] is True for axis in axes)
        assert config["displayModeBar"] is False
        assert config["scrollZoom"] is False
        assert config["doubleClick"] is False


def test_results_have_no_download_button_for_now(sample_app):
    # Dec 11: the CSV download is pulled from the page (view.csv_data stays for later).
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert not at.get("download_button")


def keyed(node, key: str):
    """The block with this container key under node (depth first), or None."""
    if getattr(node, "key", None) == key:
        return node
    for child in getattr(node, "children", {}).values():
        found = keyed(child, key)
        if found is not None:
            return found
    return None


def test_topic_page_is_direction_a_without_the_report_structure(sample_app):
    # Dec 18 direction A: tiles, then chart | side column, then the secondary charts. No
    # contents rail, takeaways box, exhibit labels or phone standfirst.
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert not at.exception
    for gone in ("bvb-rail", "bvb-takeaways"):
        assert keyed(at._tree, gone) is None, gone
    page = html_text(at)
    for gone in ("bvb-exl", "bvb-rail", "KEY TAKEAWAYS", "bvb-stand", "EXHIBIT"):
        assert gone not in page, gone
    for row in ("bvb-tiles", "bvb-toprow", "bvb-secondary"):
        assert keyed(at._tree, row) is not None, row
    toprow = keyed(at._tree, "bvb-toprow")
    assert toprow.get("plotly_chart") and keyed(toprow, "bvbcard-chart") is not None
    assert keyed(toprow, "bvbcard-overview") is not None        # the side column, beside the chart


def test_side_column_holds_the_overview_then_most_discussed_stories(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    side = keyed(at._tree, "bvbcard-overview")
    side_html = " ".join(h.proto.body for h in side.get("html"))
    assert ">Overview</div>" in side_html and "About this search" in side_html
    assert "Most-discussed stories" in side_html and "news.ycombinator.com/item?id=" in side_html
    assert side_html.index("About this search") < side_html.index("Most-discussed stories")
    assert side_html.count("<li>") <= 4                          # What matched keeps the full ten


def test_secondary_charts_share_their_row_equally(sample_app):
    # Jan – Jun 2020: no start year to judge, so Repos that stuck isn't drawn; the other two
    # take half the row each, never a half-empty row of three.
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    row = keyed(at._tree, "bvb-secondary")
    assert len(row.get("column")) == 2
    assert keyed(row, "bvbcard-projects") is not None and keyed(row, "bvbcard-who") is not None
    assert keyed(row, "bvbcard-stick") is None


def test_talk_vs_typical_sits_full_width_under_the_secondary_row(quiet_app):
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    assert not at.exception
    assert keyed(at._tree, "bvbcard-vs-typical") is not None
    assert keyed(keyed(at._tree, "bvb-secondary"), "bvbcard-vs-typical") is None
    assert keyed(keyed(at._tree, "bvb-toprow"), "bvbcard-vs-typical") is None


def test_exhibits_carry_source_lines(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    page = html_text(at)
    assert ("Source: Hacker News (Algolia) · GitHub pushes (GH Archive) · automated repos left "
            "out · Buzz vs. Build analysis") in page
    assert "Source: GitHub pushes (GH Archive) · automated repos left out" in page


def test_repos_that_stuck_says_too_early_or_too_few(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)                          # 2020 only: no full start year yet
    at.text_input[0].input("ros").run()
    stuck = next(m for m in at.metric if base_label(m) == "Repo retention")
    assert stuck.value == "Too early"
    set_range(at, date(2019, 11, 1), JUN)            # 2019: one new repo, under 50
    stuck = next(m for m in at.metric if base_label(m) == "Repo retention")
    assert stuck.value == "—"


def test_buzz_chart_fills_the_width_on_a_phone(sample_app):
    # Long end labels used to stretch the timeline (to 2050 on a phone) so the text fit.
    import json
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    layout = json.loads(at.get("plotly_chart")[0].proto.spec)["layout"]
    assert layout["xaxis"]["range"][0].startswith("2020-01-01")
    assert layout["xaxis"]["range"][1].startswith("2020-06-01")   # ends at the last month
    labels = [a for a in layout["annotations"] if a.get("xref") == "paper" and a.get("x") == 1]
    assert len(labels) == 2                                       # one per line, beside the chart
    assert all(a["text"].isdigit() for a in labels)               # numbers only; legend names them
    assert layout["margin"]["r"] <= 40


def test_buzz_chart_legend_names_what_is_measured(sample_app):
    # Dec 3 feedback: the legend says what each line counts, not just the source.
    import json
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    data = lines(json.loads(at.get("plotly_chart")[0].proto.spec)["data"])
    assert [trace["name"] for trace in data] == ["Hacker News (HN) stories", "GitHub (GH) pushes"]


def test_charts_use_the_site_line_colors(sample_app):
    # Dec 3: amber talk, indigo building; the charts take them from app/style.py.
    import json
    from app.style import LIGHT
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    data = lines(json.loads(at.get("plotly_chart")[0].proto.spec)["data"])
    assert [trace["line"]["color"].upper() for trace in data] == [LIGHT["talk"], LIGHT["build"]]


def lines(data: list[dict]) -> list[dict]:
    """A chart's real lines, without the lead shading (Dec 17), which skips hover."""
    return [trace for trace in data if trace.get("hoverinfo") != "skip"]


def values(y) -> list[float]:
    """A trace's y values; Plotly writes numeric arrays as base64 ({"dtype", "bdata"})."""
    if isinstance(y, dict):
        import base64
        import numpy as np
        return np.frombuffer(base64.b64decode(y["bdata"]), dtype=y["dtype"]).tolist()
    return list(y)


def test_main_chart_shades_the_side_that_is_ahead(sample_app, tmp_path, write_parquet):
    # Dec 17: the gap between the lines takes the color of whichever side is ahead. The
    # sample's lines tie every month (no shading), so here building dips, then climbs.
    import json
    from app import style, view
    from app.streamlit_app import COLORS, RIBBON_ALPHA
    pushes = [40, 30, 20, 20, 10, 30, 60, 90]
    write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA,
                  [(2, "acme/ros_tools", m, p, 0, 2) for m, p in zip(MONTHS, pushes)])
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    data = json.loads(at.get("plotly_chart")[0].proto.spec)["data"]
    talk, build = (values(trace["y"]) for trace in lines(data))
    runs = view.ahead_runs(talk, build)
    shading = [trace for trace in data if trace.get("hoverinfo") == "skip"]
    fills = [trace for trace in shading if trace.get("fill") == "tonexty"]
    assert len(runs) >= 2 and RIBBON_ALPHA == 0.16               # it crosses at least once
    assert len(shading) == 2 * len(runs) and len(fills) == len(runs)
    assert [f["fillcolor"] for f in fills] == [style.rgba(COLORS[leader], 0.16) for *_, leader in runs]
    assert data.index(shading[-1]) < data.index(lines(data)[0])     # lines sit on top
    layout = json.loads(at.get("plotly_chart")[0].proto.spec)["layout"]
    assert [shape["layer"] for shape in layout["shapes"]] == ["below"]  # the 100 line too


from core import assist  # noqa: E402  (kept beside the tests that patch it)
from core.assist import SuggestedTerm, Suggestion  # noqa: E402


@pytest.fixture
def assist_app(sample_app, monkeypatch):
    """The page with a key present and suggest() replaced by a canned reply (no paid call)."""
    import streamlit as st
    st.cache_resource.clear()                       # a fresh suggestion cache per test
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    calls = []

    def fake_suggest(topic, client):
        calls.append(topic)
        return Suggestion(topic, (SuggestedTerm("ros", "the *core* term"),
                                  SuggestedTerm("zzz", "a term with no data")),
                          (SuggestedTerm("minecraft", "games, not robots"),))

    monkeypatch.setattr(assist, "suggest", fake_suggest)
    # The sample's own dates (the default, the past 5 years, has no sample data).
    sample_app.session_state["start"], sample_app.session_state["end"] = JAN, JUN
    sample_app.session_state["range_preset"] = "Custom…"
    return sample_app, calls


def test_suggest_button_hidden_without_a_key(sample_app):
    at = sample_app.run()
    assert "Suggest terms" not in [b.label for b in at.button]


def test_suggestions_fill_the_search(assist_app):
    at, calls = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    assert not at.exception
    assert calls == ["robots that see"]
    boxes = {box.label: box.value for box in at.checkbox}
    assert boxes["ros — 6 stories · 1 repo"] is True
    assert boxes["zzz — 0 stories · 0 repos"] is False             # no data: unchecked
    assert boxes["−minecraft"] is False            # excludes are opt-in (Oct 14 quality check)
    at.button(key="assist_search").click().run()
    assert at.text_input[0].value == "ros"


def test_empty_topic_asks_for_one_first(assist_app):
    at, calls = assist_app
    at.run()
    at.button(key="suggest").click().run()
    assert calls == []
    assert any(c.value == "Type a topic first, then ask for suggestions." for c in at.caption)


def test_failed_suggestion_is_retried_next_click(assist_app, monkeypatch):
    at, calls = assist_app
    attempts = []
    monkeypatch.setattr(assist, "suggest", lambda topic, client: attempts.append(topic))
    at.run()
    at.text_input[0].input("robots").run()
    at.button(key="suggest").click().run()
    assert any(c.value.startswith("Suggestions aren't available right now") for c in at.caption)
    at.button(key="suggest").click().run()
    assert attempts == ["robots", "robots"]                        # not cached as a failure
    # Found by the final review: failed calls can still be billed, so each one counts.
    assert len(at.session_state["assist_stamps"]) == 2


def test_panel_closes_when_the_topic_changes(assist_app):
    at, _ = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    assert at.checkbox
    at.text_input[0].input("something else").run()
    assert not at.checkbox


def test_a_topic_over_100_characters_is_not_sent(assist_app):
    # Found by the final review: an unbounded topic makes each paid call far costlier.
    at, calls = assist_app
    at.run()
    at.text_input[0].input("robots " * 20).run()                     # 140 characters
    at.button(key="suggest").click().run()
    assert calls == []
    assert any(c.value == "Keep the topic under 100 characters to get suggestions."
               for c in at.caption)


def test_typing_an_old_topic_back_does_not_reopen_its_panel(assist_app):
    # Found by the final review: a reopened panel could make a paid call nobody clicked for.
    at, calls = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    at.text_input[0].input("something else").run()
    at.text_input[0].input("robots that see").run()
    assert not at.checkbox
    assert calls == ["robots that see"]


def test_reasons_in_tooltips_are_escaped(assist_app):
    # Found by the final review: model text in the hover tooltip went out as raw Markdown.
    at, _ = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    # Dec 20: the reason shows under the term, not in a hover, still escaped.
    assert not at.checkbox[0].help
    assert r"the \*core\* term" in [c.value for c in at.caption]


def test_bar_hint_explains_suggest_terms_when_it_is_offered(assist_app):
    at, _ = assist_app
    at.run()
    captions = [c.value for c in at.caption]
    assert view.SUGGEST_HINT in captions
    assert "(commas mean OR, a minus leaves a word out)" in view.SUGGEST_HINT


def test_panel_header_says_what_claude_and_we_did(assist_app):
    at, _ = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    text = " ".join(m.value for m in at.markdown)
    assert "Claude suggested 2 terms for *robots that see*." in text
    assert view.EXCLUDE_LINE in [c.value for c in at.caption]


def test_a_thin_typed_search_offers_suggested_terms(assist_app):
    at, calls = assist_app
    at.run()
    at.text_input[0].input("ros").run()        # the sample has 1 repo: thin on GitHub
    offer = at.button(key="offer_suggest")
    assert offer.label == view.OFFER_BUTTON
    offer.click().run()
    assert not at.exception
    assert calls == ["ros"]                    # the search text is the topic
    assert any(box.label.startswith("ros — ") for box in at.checkbox)


def test_no_offer_after_searching_with_suggested_terms(assist_app):
    at, _ = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    at.button(key="assist_search").click().run()
    assert "offer_suggest" not in [b.key for b in at.button]


def test_terms_coined_after_the_start_come_unchecked_with_a_fix(assist_app):
    # Oct 15 term-history check: from Jan 2015, "ros" (first seen Nov 2019 in the
    # sample) would count its own arrival as growth, so it comes unchecked.
    at, _ = assist_app
    at.run()
    set_range(at, date(2015, 1, 1), JUN)
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    boxes = {box.label: box.value for box in at.checkbox}
    assert boxes["ros — 8 stories · 1 repo"] is False
    assert any(c.value.startswith("New since Nov 2019") for c in at.caption)
    at.button(key="fair_start").click().run()
    assert at.session_state["start"] == date(2019, 11, 1)
    assert at.selectbox(key="range_preset").value == "Custom…"
    assert {box.label: box.value for box in at.checkbox}["ros — 8 stories · 1 repo"] is True


def test_searches_built_from_ai_terms_say_so(assist_app):
    at, _ = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    at.button(key="assist_search").click().run()
    assert any(c.value.startswith("Terms suggested by AI and chosen by you.") for c in at.caption)


def logged(at=None) -> list[dict]:
    """The sample folder's search log, one dict per line."""
    import json
    import os
    path = Path(os.environ["BUZZ_VS_BUILD_DATA_DIR"]) / "search_log.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def test_each_new_search_is_logged_once(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    at.toggle[0].set_value(True).run()            # a new search: the toggle changed
    at.run()                                      # a plain rerun: not logged again
    entries = logged()
    assert [(e["terms"], e["source"], e["automated"]) for e in entries] == [
        ("ros", "typed", False), ("ros", "typed", True)]
    assert entries[0]["start"] == "2021-05" and entries[0]["end"] == "2026-05"


def test_assist_searches_are_logged_as_assist(assist_app):
    at, _ = assist_app
    at.run()
    at.text_input[0].input("robots that see").run()
    at.button(key="suggest").click().run()
    at.button(key="assist_search").click().run()
    assert logged()[-1]["source"] == "assist"


def warm_threads() -> list:
    """Running Try-chip warm-up threads (named in app/streamlit_app.py)."""
    import threading
    return [t for t in threading.enumerate() if t.name == "warm-chips"]


def test_no_warm_up_unless_switched_on(sample_app, monkeypatch):
    monkeypatch.delenv("BUZZ_VS_BUILD_WARM_CHIPS", raising=False)
    sample_app.run()
    assert not warm_threads()


def test_our_data_tab_explains_the_sources(sample_app):
    # Nov 4: a tab at the top for strategists and investors who need to trust the numbers.
    at = sample_app.run()
    at.switch_page("our_data.py").run()
    assert not at.exception
    assert [t.value for t in at.title] == ["Our data"]
    text = " ".join(md.value for md in at.markdown)
    for phrase in ("GH Archive", "Algolia", "Jan 2015 – May 2026", "Why GitHub data ends in May 2026",
                   "No IP addresses", "Repo retention", "87 everyday tech",
                   "12-month change", "outpacing", "Thin data", "New this year"):
        assert phrase in text, phrase


def test_page_carries_the_style_and_logo(sample_app, monkeypatch):
    # Nov 5 redesign: off-white light mode, its own dark mode, self-hosted fonts, logo top left.
    import streamlit as st
    logos = []
    monkeypatch.setattr(st, "logo", lambda image, **kw: logos.append((image, kw)))
    at = sample_app.run()
    assert not at.exception
    css = " ".join(h.proto.body for h in at.get("html"))
    # Dec 3: one set of colors that follows the Settings menu theme, plus the pop-up script.
    assert "--bvb-page: light-dark(#EEF0EF, #111416)" in css and "prefers-color-scheme" not in css
    assert "bvbScheme" in css
    assert "/app/static/fonts/Archivo-Variable.ttf" in css and "IBM Plex Mono" in css   # Dec 17
    assert logos and logos[0][0] == "app/static/logo.svg"


def test_charts_use_plex_mono_and_transparent_backgrounds(sample_app):
    import json
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    for chart in at.get("plotly_chart"):
        layout = json.loads(chart.proto.spec)["layout"]
        assert layout["paper_bgcolor"] == "rgba(0,0,0,0)" and layout["plot_bgcolor"] == "rgba(0,0,0,0)"
        assert layout["font"]["family"].startswith('"IBM Plex Mono"')


def write_categories(folder, rows, patterns=None):
    """A hand-made category file in the sample folder, stamped with its build IDs.

    patterns: label → (talk_pattern, build_pattern), the Past-year patterns Home's
    findings read; other rows have none."""
    from core.browse import TopicRow
    from core.momentum import Cuts
    from core.search import open_data
    from pipeline.build_categories import write_category_file
    patterns = patterns or {}
    full = [TopicRow(category=c, label=label, terms=terms, talk=talk, build=build,
                     talk_pct=pcts[0] if pcts else 0.5, build_pct=pcts[1] if pcts else 0.5,
                     stories_12m=200, repos_12m=200, signal=signal, best_preset=preset,
                     talk_series=(0.1,) * 24, build_series=(0.2,) * 24,
                     talk_pattern=patterns.get(label, (None, None))[0],
                     build_pattern=patterns.get(label, (None, None))[1])
            for c, label, terms, talk, build, signal, preset, *pcts in rows]
    cuts = Cuts(-0.43, -0.17, 0.19)
    write_category_file(open_data(folder), folder / "category_topics.parquet", full, cuts, cuts)


FEATURED = [("Agentic AI", "ROS", "ros", -0.42, 2.24, "Building outpacing", "Past 2 years"),
            ("AI Models", "SLAM", "slam", 4.9, 19.9, "Outpacing on both", "Past 3 years"),
            ("Cyber Security", "Nav", "navigation", 0.29, -0.47, "Talk outpacing", "Past 5 years"),
            ("Robotics & hardware", "Lidar", "lidar", 0.2, 1.2, "Building outpacing", "Past 10 years")]


@pytest.fixture
def browse_app(sample_app):
    """The sample page with a category file: the editorial landing view."""
    import os
    write_categories(Path(os.environ["BUZZ_VS_BUILD_DATA_DIR"]), FEATURED)
    return sample_app


def html_text(at) -> str:
    """Everything rendered through st.html, as one string."""
    return " ".join(h.proto.body for h in at.get("html"))


TABLE = [("Data & databases", "Mild", "ros", 0.1, 0.0, "Typical", "Past 5 years", 0.6, 0.5),
         ("Data & databases", "Thin", "slam", 0.9, 0.9, "Thin data", "Past year", 1.0, 1.0),
         ("Data & databases", "Strong", "navigation", -0.4, 2.0, "Building outpacing", "Past 3 years",
          0.2, 1.0)]


@pytest.fixture
def table_app(sample_app):
    """The sample page with a category file holding a three-row Data & databases table."""
    import os
    write_categories(Path(os.environ["BUZZ_VS_BUILD_DATA_DIR"]), FEATURED + TABLE)
    return sample_app


def test_search_hides_the_hero(sample_app):
    # Nov 5 redesign: a search steps the landing view aside; the result takes the page.
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    assert "Is anyone building it?" not in html_text(at)
    assert not at.title                                     # no big page title above results


@pytest.fixture
def quiet_app(tmp_path, write_parquet, monkeypatch):
    """The page over a quiet topic, a busy one, and a 20-term reference file.

    zephyr: 1 story a month and 35 repos whose pushes grow (building only).
    busy: 40 stories a month and 35 steady repos (the normal view). ref0..ref19:
    40 stories a month and one repo each, flat to Jan 2020, then 10 × k more
    pushes, so the typical topic's building grows by the median of 0%..190%, 95%.
    """
    from core.search import open_data
    from pipeline.build_reference import build_reference
    stories = [(n, title, "pg", datetime(m.year, m.month, 2), "", 10, 0, m)
               for n, (title, m) in enumerate(
                   [("zephyr news", m) for m in MONTHS]
                   + [(f"{word} news", m) for word in ["busy"] + [f"ref{k}" for k in range(20)]
                      for m in MONTHS for _ in range(40)])]
    write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, stories,
                  select=f"*, {CLEAN_TITLE} AS title_lc", build_id="hn-test")
    write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA,
                  [(m, 1000) for m in MONTHS], build_id="hn-test")
    repos = []
    for i, m in enumerate(MONTHS):
        repos += [(j, f"acme/zephyr-{j}", m, 4 + i, 0, 2) for j in range(35)]
        repos += [(100 + j, f"acme/busy-{j}", m, 5, 0, 2) for j in range(35)]
        repos += [(200 + k, f"acme/ref{k}", m, 100 + (10 * k if i >= 5 else 0), 0, 2)
                  for k in range(20)]
    write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, repos)
    write_parquet(tmp_path / "gh_totals.parquet", GH_TOTALS_SCHEMA,
                  [(m, 100000, 0, 0) for m in MONTHS])
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    build_reference(open_data(tmp_path), tuple(f"ref{k}" for k in range(20)),
                    tmp_path / "reference_month.parquet", JAN, JUN)
    monkeypatch.setenv("BUZZ_VS_BUILD_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return follow_pages(AppTest.from_file(APP, default_timeout=30))


RATIO_TITLE = "**Talk vs. building, compared with the typical topic**"   # the old quarterly chart
VS_TYPICAL_TITLE = "**Talk vs. building, against the typical topic**"
NEW_TITLES = (VS_TYPICAL_TITLE, "**How many projects are building with it**", "**Who's building with it**")


def charts(at) -> list[dict]:
    """Every Plotly chart's spec."""
    import json
    return [json.loads(chart.proto.spec) for chart in at.get("plotly_chart")]


def test_quiet_search_shows_building_only_view(quiet_app):
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("zephyr").run()
    assert not at.exception
    buzz = charts(at)[0]
    assert [trace["name"] for trace in buzz["data"]] == ["GitHub (GH) pushes"]
    assert not [t for t in buzz["data"] if t.get("fill") == "tonexty"]   # no shading, one line
    captions = [c.value for c in at.caption]
    assert ("Too little Hacker News talk to compare (6 stories in this range), so this topic is "
            "rated on GitHub building.") in captions
    gh_tile = next(m for m in at.metric if base_label(m) == "GitHub (GH) pushes")
    # Direction A (Dec 18): a one-line note under the number, the full caption on hover.
    assert "Typical topic, same dates: +95%" in captions
    assert gh_tile.proto.help.endswith("Typical topic, same dates: +95%.")
    assert [base_label(m) for m in at.metric] == ["GitHub (GH) pushes", "Active repos",
                                                  "Hacker News (HN) stories", "Repo retention"]
    assert [m.value for m in at.metric][2] == "6" and [m.value for m in at.metric][1] == "35 → 35"
    assert RATIO_TITLE not in [md.value for md in at.markdown]


def test_normal_search_unchanged(quiet_app):
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    assert not at.exception
    assert len(charts(at)[0]["data"]) == 2
    assert [base_label(m) for m in at.metric] == TILES
    assert not any("rated on GitHub building" in c.value for c in at.caption)
    assert VS_TYPICAL_TITLE in [md.value for md in at.markdown]


# Result page redesign (Nov 6): the new charts, flags instead of yellow boxes.

def markdown_text(at) -> list[str]:
    return [md.value for md in at.markdown]


def test_result_has_three_new_charts_and_no_old_ones(quiet_app):
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    assert not at.exception
    md = markdown_text(at)
    assert all(title in md for title in NEW_TITLES)
    assert RATIO_TITLE not in md and "**How much matched**" not in md


def test_building_only_drops_the_vs_typical_chart(quiet_app):
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("zephyr").run()
    md = markdown_text(at)
    assert VS_TYPICAL_TITLE not in md
    assert "**How many projects are building with it**" in md and "**Who's building with it**" in md


def test_no_yellow_boxes(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()                 # thin on both sides
    assert not at.exception and len(at.warning) == 0


def test_no_match_note_is_a_plain_line(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("news").run()                # stories match, no repo does
    assert len(at.warning) == 0
    assert any("No GitHub repos match this search" in c.value for c in at.caption)


def test_shortest_range_draws_the_new_charts(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)                             # 6 months, the minimum
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert "**How many projects are building with it**" in markdown_text(at)


def test_no_github_matches_hides_new_charts(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("news").run()
    assert not any(title in markdown_text(at) for title in NEW_TITLES)


def test_missing_reference_hides_vs_typical_chart(sample_app):
    at = sample_app.run()                               # sample_app has no reference file
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    md = markdown_text(at)
    # One matched repo (the other is automated): Exhibit 03's title says so (Task 7).
    assert VS_TYPICAL_TITLE not in md and "**One repo does most of the building**" in md


def test_tiles_show_flags(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    # Direction A (Dec 18): the flag is a quiet tag at each tile's foot, not in the label.
    # Repos that stuck has no thin rule of its own, so three tiles carry it.
    assert all("Thin data" not in m.label for m in at.metric)
    assert html_text(at).count('<span class="bvb-flag">Thin data</span>') == 3


# Result page redesign (Nov 6): no verdict anywhere on the result page or its help text.

def page_text(at) -> str:
    parts = [md.value for md in at.markdown] + [c.value for c in at.caption]
    parts += [m.label for m in at.metric] + [h.proto.body for h in at.get("html")]
    return " ".join(parts).lower()


def test_no_verdict_wording_on_result_or_help(quiet_app):
    from app.view import about_text, our_data_text
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    for terms in ("busy", "zephyr"):
        at.text_input[0].input(terms).run()
        assert not at.exception
        text = page_text(at)
        assert "verdict" not in text, terms
        assert "outpacing building" not in text and "outpacing talk" not in text, terms
    for help_text in (about_text(87), our_data_text(87)):
        assert "verdict" not in help_text.lower()


def test_our_data_explains_thin_data_flag():
    from app.view import our_data_text
    assert "rests on fewer than 30 stories or 30 repos" in our_data_text(87)


def test_search_log_records_view(quiet_app):
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    at.text_input[0].input("zephyr").run()
    assert [e["view"] for e in logged()][-2:] == ["normal", "building_only"]


# Result page redesign (Nov 6): the topic overview card beside the chart.

def test_no_key_shows_about_this_search(quiet_app):
    at = quiet_app.run()                                  # the fixture removes ANTHROPIC_API_KEY
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    assert not at.exception
    page = html_text(at)
    assert "About this search" in page and "matched 240 Hacker News stories and 35 GitHub repos" in page


def test_overview_text_is_escaped(quiet_app, monkeypatch):
    import streamlit as st
    st.cache_resource.clear()            # the overview cache outlives one AppTest
    from core import overview
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
    monkeypatch.setattr(overview, "describe",
                        lambda *args, **kwargs: "<b>Busy</b> is a tool. People use it daily.")
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    assert not at.exception
    page = html_text(at)
    assert "&lt;b&gt;Busy&lt;/b&gt; is a tool." in page and "<b>Busy</b>" not in page
    assert "AI-written from the stories and repos this search matched." in page


def test_category_topic_uses_its_written_overview(quiet_app, monkeypatch, tmp_path):
    import json
    from core import overview
    path = tmp_path / "overviews.json"
    path.write_text(json.dumps({"Busy": {"terms": "busy", "text": "Busy is a test topic. It is busy."}}))
    monkeypatch.setattr(overview, "OVERVIEW_FILE", path)
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    page = html_text(at)
    assert "Busy is a test topic." in page and "Written for Buzz vs. Build." in page


def test_unusable_overview_is_remembered_so_reruns_do_not_pay_again(quiet_app, monkeypatch):
    import streamlit as st
    st.cache_resource.clear()            # the overview cache outlives one AppTest
    # Final review (Nov 6): an unusable reply was not cached, so every rerun made a paid call.
    from core import overview
    calls = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
    monkeypatch.setattr(overview, "describe",
                        lambda *args, **kwargs: calls.append(1) or overview.UNUSABLE)
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    at.toggle[0].set_value(True).run()                  # a rerun of the same search
    assert not at.exception and len(calls) == 1
    assert "About this search" in html_text(at)


def test_search_with_no_matches_makes_no_overview_call(quiet_app, monkeypatch):
    import streamlit as st
    st.cache_resource.clear()            # the overview cache outlives one AppTest
    from core import overview
    calls = []
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-used")
    monkeypatch.setattr(overview, "describe", lambda *args, **kwargs: calls.append(1) or None)
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("xyzzyqqq").run()
    assert not at.exception and calls == []



# Nov 10 split: Home asks, Categories browses, the hidden topic page answers.

def links(at) -> list[str]:
    """Every st.page_link's label, in page order."""
    return [link.proto.label for link in at.get("page_link")]


def test_home_has_one_bar_and_no_charts(sample_app):
    at = sample_app.run()
    assert not at.exception
    assert "Is anyone building it?" in html_text(at) and "We measure how much Hacker News" in html_text(at)
    assert "✦" not in html_text(at)                                # Dec 17: no sparkle
    assert not at.metric and not at.get("plotly_chart") and not at.selectbox
    assert not at.get("button_group")                              # no category chips
    assert [b.label for b in at.button] == ["Measure →"]           # no key: no Suggest
    assert links(at) == ["Browse categories →"]                    # no category file here


def test_home_search_opens_the_topic_page_with_its_address(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert dict(at.query_params) == {"q": "ros", "range": "5y", "from": "home"}
    assert [box.label for box in at.selectbox] == ["Time range"]
    assert at.selectbox(key="range_preset").value == "Past 5 years"
    assert any(c.value == "May 2021 – May 2026" for c in at.caption)
    assert links(at) == ["← Home"] and "back_home" not in [b.key for b in at.button]
    assert not at.get("button_group")                              # the chips are gone


def test_compare_with_an_empty_box_does_nothing(sample_app):
    # Dec 20: no "Type a technology first." note; it could surface later on a topic page.
    at = sample_app.run()
    at.button(key="compare_home_terms").click().run()
    assert not at.query_params.get("q")
    assert not any("Type a technology" in c.value for c in at.caption)


def test_topic_title_is_the_first_term(sample_app):
    at = sample_app.run()
    at.text_input[0].input("zephyr, zephyrproject").run()
    assert '<h1 class="bvb-topic">Zephyr</h1>' in html_text(at)


def test_how_this_works_opens_from_the_topic_header(sample_app):
    from app.view import about_text
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    assert about_text(87).strip() in [md.value for md in at.markdown]


def test_how_this_works_is_only_in_the_topic_header(sample_app):
    # Direction A (Dec 18): the "?" by the topic name has it; the link at the foot is gone.
    from app.view import about_text
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    assert [md.value for md in at.markdown].count(about_text(87).strip()) == 1


def test_a_preset_updates_the_range_and_the_address(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    at.selectbox(key="range_preset").set_value("Past year").run()
    assert (at.session_state["start"], at.session_state["end"]) == (date(2025, 5, 1), date(2026, 5, 1))
    assert at.query_params["range"] == "1y"
    at.selectbox(key="range_preset").set_value("All (since 2015)").run()
    assert at.session_state["start"] == date(2015, 1, 1) and at.query_params["range"] == "all"


def test_custom_opens_a_dialog_that_sets_the_range(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    at.selectbox(key="range_preset").set_value("Custom…").run()
    assert not at.exception
    assert [box.label for box in at.selectbox] == ["Time range", "From", "To"]
    at.selectbox[1].set_value(JAN)
    at.selectbox[2].set_value(JUN)
    next(b for b in at.button if b.label == "Apply").click().run()
    assert not at.exception
    assert (at.session_state["start"], at.session_state["end"]) == (JAN, JUN)
    assert [box.label for box in at.selectbox] == ["Time range"]       # the dialog closed
    assert at.button(key="edit_range").label == "Jan 2020 – Jun 2020"
    assert (at.query_params["start"], at.query_params["end"]) == ("2020-01", "2020-06")


def test_custom_dialog_blocks_a_range_under_6_months(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    at.selectbox(key="range_preset").set_value("Custom…").run()
    at.selectbox[1].set_value(JAN)
    at.selectbox[2].set_value(MAR).run()
    assert next(b for b in at.button if b.label == "Apply").disabled
    assert any(c.value == "Pick a range of at least 6 months." for c in at.caption)


def test_a_shared_address_opens_the_same_search(sample_app):
    at = open_page(sample_app, "topic", q="ros", start="2020-01", end="2020-06", **{"from": "home"})
    assert not at.exception
    assert (at.session_state["start"], at.session_state["end"]) == (JAN, JUN)
    assert at.selectbox(key="range_preset").value == "Custom…"
    assert [base_label(m) for m in at.metric] == TILES
    assert logged()[-1]["source"] == "link"


def test_an_old_style_link_on_home_forwards(sample_app):
    at = open_page(sample_app, "", q="ros", start="2020-01", end="2020-06")
    assert not at.exception and at.metric and at.query_params["from"] == "home"


@pytest.mark.parametrize("params", [{"range": "zz"}, {"start": "2020-01", "end": "2020-03"},
                                    {"start": "2020-13", "end": "2021-01"}])
def test_a_malformed_address_falls_back_to_5_years(sample_app, params):
    at = open_page(sample_app, "topic", q="ros", **params)
    assert not at.exception
    assert at.selectbox(key="range_preset").value == "Past 5 years"
    assert at.query_params["range"] == "5y"


def test_topic_page_without_a_search_points_home(sample_app):
    at = open_page(sample_app, "topic")
    assert not at.exception and not at.metric
    assert "Search for a technology from Home, or browse Categories." in [md.value for md in at.markdown]


def test_editing_the_terms_searches_again_and_updates_the_address(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    at.text_input[0].input("ros2").run()                           # the ✎ pop-up's box
    assert not at.exception
    assert at.query_params["q"] == "ros2" and at.query_params["start"] == "2020-01"
    assert [(e["terms"], e["source"]) for e in logged()] == [("ros", "typed"), ("ros2", "typed")]


def test_invalid_searches_are_logged(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    at.text_input[0].input("-ros").run()
    assert [(e["terms"], e["source"], e["view"]) for e in logged()] == [
        ("ros", "typed", "normal"), ("-ros", "typed", "invalid")]


def test_server_warms_the_try_chips_without_logging_them(sample_app, monkeypatch, capsys):
    monkeypatch.setenv("BUZZ_VS_BUILD_WARM_CHIPS", "1")
    at = sample_app.run()
    for thread in warm_threads():
        thread.join(timeout=30)
    assert not at.exception
    assert not warm_threads()
    out = capsys.readouterr().out
    # Dec 18: Home's findings (opened on Past year) are warmed, not the retired featured topics.
    assert "Warmed 3 Try chips and" in out and "Home findings" in out and "featured" not in out
    assert logged() == []                       # a warm-up isn't a visitor's search
    at.text_input[0].input("python").run()      # a chip's search, now from the cache
    assert not at.exception and at.metric


TABLE = [("Data & databases", "Mild", "ros", 0.1, 0.0, "Typical", "Past 5 years", 0.6, 0.5),
         ("Data & databases", "Thin", "slam", 0.9, 0.9, "Thin data", "Past year", 1.0, 1.0),
         ("Data & databases", "Strong", "navigation", -0.4, 2.0, "Building outpacing", "Past 3 years",
          0.2, 1.0)]


@pytest.fixture
def table_app(sample_app):
    """The sample page with a category file: four one-topic categories and Data & databases."""
    import os
    write_categories(Path(os.environ["BUZZ_VS_BUILD_DATA_DIR"]), FEATURED + TABLE)
    return sample_app


def open_tile(at, category: str):
    """Click a grid tile by its category name."""
    label = "Browse all topics" if category == "all" else f"Open {category}"
    button = next(b for b in at.button if b.label == label)
    return button.click().run()


def test_home_links_to_categories_with_counts(table_app):
    at = table_app.run()
    assert links(at) == ["Or browse 7 topics in 5 categories →"]


def test_grid_shows_a_tile_per_category_and_all_topics(table_app):
    at = open_page(table_app, "categories")
    assert not at.exception
    page = html_text(at)
    assert all(name in page for name in ("Agentic AI", "AI Models", "Data &amp; databases"))
    assert "Biggest gap:" in page and "Browse all 7 topics →" in page
    assert "data:image/svg+xml;base64," in page                     # each tile's lines
    assert [b.label for b in at.button][-1] == "Browse all topics"
    assert not at.metric and not at.get("plotly_chart")


def test_a_tile_opens_its_table_in_strength_order(table_app):
    at = open_tile(open_page(table_app, "categories"), "Data & databases")
    assert not at.exception and at.query_params["cat"] == "Data & databases"
    page = html_text(at)
    assert page.index("Strong") < page.index("Mild") < page.index(">Thin<")
    assert "bvb-row-thin" in page
    assert ("Change in share over 12 months (Mar–May 2026 vs a year earlier). "
            "Typical topic: talk −17%, building −17%.") in page
    assert 'href="/our-data"' in page
    at.button(key="all_categories").click().run()
    assert "cat" not in at.query_params and "Browse all 7 topics →" in html_text(at)


def test_sorting_a_table(table_app):
    at = open_page(table_app, "categories", cat="Data & databases")
    at.segmented_control(key="table_sort").set_value("HN stories").run()
    page = html_text(at)
    assert page.index(">Thin<") < page.index("Mild") < page.index("Strong")


def test_all_topics_lists_every_topic_with_its_category(table_app):
    at = open_tile(open_page(table_app, "categories"), "all")
    page = html_text(at)
    assert at.query_params["cat"] == "all" and "All topics" in page
    assert all(label in page for label in ("ROS", "SLAM", "Nav", "Lidar", "Mild", "Strong"))
    assert "bvb-row-cat" in page


def test_a_row_opens_its_topic_page_over_its_best_range(table_app):
    at = open_page(table_app, "categories", cat="Data & databases")
    at.button(key="row_open_0").click().run()                      # Strong, the top row
    assert not at.exception
    assert at.text_input[0].value == "navigation"
    assert at.selectbox(key="range_preset").value == "Past 3 years"
    assert dict(at.query_params) == {"q": "navigation", "range": "3y", "from": "category",
                                     "cat": "Data & databases"}
    assert links(at) == ["← Categories", "Data & databases"]
    assert '<h1 class="bvb-topic">Strong</h1>' in html_text(at)      # the category topic's label
    assert logged()[-1]["source"] == "category"


def test_an_all_topics_row_logs_all_topics(table_app):
    at = open_page(table_app, "categories", cat="all")
    at.button(key="row_open_0").click().run()
    assert links(at) == ["← Categories", "All topics"]
    assert logged()[-1]["source"] == "all_topics"


def test_home_search_for_a_category_topic_opens_its_best_range(table_app):
    at = table_app.run()
    at.text_input[0].input("ROS").run()                            # ROS's best range: 2 years
    assert at.selectbox(key="range_preset").value == "Past 2 years"
    assert '<h1 class="bvb-topic">ROS</h1>' in html_text(at)


def test_unknown_category_shows_the_grid(table_app):
    at = open_page(table_app, "categories", cat="Nope")
    assert not at.exception and "Browse all 7 topics →" in html_text(at)


def test_no_category_file_says_so(sample_app):
    at = open_page(sample_app, "categories")
    assert not at.exception
    assert at.info[0].value == "Categories aren't available right now. Search for a topic from Home."


def test_the_same_search_again_from_home_refills_the_page(sample_app):
    # Self-review (Nov 10): an unchanged address skipped the page's setup, so the ✎ box came
    # back empty when the same search was opened again from Home.
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    open_page(at, "")
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert at.text_input[0].value == "ros"
    assert links(at) == ["← Home"]



def test_main_chart_has_a_title_and_units_line(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert "**Hacker News talk vs. GitHub building**" in [md.value for md in at.markdown]
    assert any(c.value.startswith("Index (Jan 2020 = 100) · 3-month average share") for c in at.caption)
    assert "**Buzz vs. code**" not in [md.value for md in at.markdown]


def test_what_matched_folds_into_an_expander_of_ten(sample_app, monkeypatch):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert "What matched: top Hacker News stories and GitHub repos" in [e.label for e in at.expander]
    stories = next(md.value for md in at.markdown if "news.ycombinator.com" in md.value)
    assert stories.count("\n") <= 9                                # 10 lines at most


def test_measure_button_has_room_for_its_label(assist_app):
    # Dec 17: "MEASURE →" in uppercase mono was cut to "MEASURE…" beside Suggest terms on
    # the live site; its column needs at least 18% of the bar.
    at, _ = assist_app
    at.run()
    box, suggest, measure = (column.weight for column in at.columns[:3])
    assert measure / (box + suggest + measure) >= 0.18


def test_suggest_sits_left_of_compare(assist_app):
    at, _ = assist_app
    at.run()
    assert [b.label for b in at.button][:2] == ["Suggest terms", "Measure →"]


def test_what_matched_is_keyed_for_its_quieter_style(sample_app):
    from app.style import CSS
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert any(e.label.startswith("What matched") for e in at.expander)
    assert ".st-key-bvb-matched" in CSS and "**Top 10" not in " ".join(md.value for md in at.markdown)



# Nov 11: the owner's own searches are labeled, so they can be left out of the numbers.

OWNER_CODE = "0123456789abcdef0123456789abcdef"


def scripts(at) -> str:
    """Every st.html body that carries an owner-cookie script (the theme script is always there)."""
    return " ".join(h.proto.body for h in at.get("html")
                    if "<script>" in h.proto.body and "bvb_owner" in h.proto.body)


def test_searches_are_logged_as_visitor_by_default(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    assert logged()[-1]["who"] == "visitor"


def test_the_secret_link_marks_this_browser_and_its_searches(sample_app, monkeypatch):
    monkeypatch.setenv("OWNER_TOKEN", OWNER_CODE)
    at = open_page(sample_app, "", owner=OWNER_CODE)
    assert f"bvb_owner={OWNER_CODE}" in scripts(at)
    assert "owner" not in at.query_params                         # the code leaves the address
    at.text_input[0].input("ros").run()
    assert logged()[-1]["who"] == "owner"


def test_a_wrong_code_is_ignored(sample_app, monkeypatch):
    monkeypatch.setenv("OWNER_TOKEN", OWNER_CODE)
    at = open_page(sample_app, "", owner="not-the-code-at-all-0000")
    assert not scripts(at) and "owner" not in at.query_params
    at.text_input[0].input("ros").run()
    assert logged()[-1]["who"] == "visitor"


def test_a_marked_browser_is_recognized_on_later_visits(sample_app, monkeypatch):
    from app import owner
    monkeypatch.setenv("OWNER_TOKEN", OWNER_CODE)
    monkeypatch.setattr(owner, "cookie_value", lambda: OWNER_CODE)  # the cookie a browser sends
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    assert logged()[-1]["who"] == "owner"


def test_owner_off_clears_the_mark(sample_app, monkeypatch):
    from app import owner
    monkeypatch.setenv("OWNER_TOKEN", OWNER_CODE)
    monkeypatch.setattr(owner, "cookie_value", lambda: OWNER_CODE)
    at = open_page(sample_app, "", owner="off")
    assert "bvb_owner=;" in scripts(at)
    at.text_input[0].input("ros").run()
    assert logged()[-1]["who"] == "visitor"


def test_our_data_says_owner_searches_are_labeled():
    from app.view import our_data_text
    assert "Searches by the site's owner are labeled so they can be left out." in our_data_text(87)


# Dec 17 report structure, Task 7: takeaways on the topic page, findings on Home.

FINDINGS = {"ROS": (None, "high"), "SLAM": ("high", "high"), "Nav": (None, "low"),
            "Lidar": (None, "high")}


@pytest.fixture
def findings_app(sample_app):
    """The sample page with a category file whose four topics each have a Past-year pattern."""
    import os
    write_categories(Path(os.environ["BUZZ_VS_BUILD_DATA_DIR"]), FEATURED, FINDINGS)
    return sample_app


def test_home_shows_four_findings_with_talk_and_build(findings_app):
    at = findings_app.run()
    assert not at.exception
    page = html_text(at)
    assert "Widest divergence · Last 12 months" in page
    # The strip's header links to every topic; no second browse link under it.
    assert links(at) == ["4 topics · 4 categories →"]
    link = at.get("page_link")[0].proto
    assert "cat=all" in link.query_string or dict(link.query_params) == {"cat": "all"}
    # The biggest gaps, one per category: ROS, SLAM, Nav, then Lidar.
    assert [b.key for b in at.button if b.key and b.key.startswith("find_open_")] == [
        "find_open_0", "find_open_1", "find_open_2", "find_open_3"]
    names = [page.index(f'bvb-fcell-name">{n}<') for n in ("ROS", "SLAM", "Nav", "Lidar")]
    assert names == sorted(names)
    assert ('<span class="bvb-talk">HN stories −42%</span><span class="bvb-build">GH pushes +224%</span>'
            in page)
    assert 'class="bvb-no"' not in page and "Typical topic, same months" not in page


def test_home_has_no_findings_without_patterns(browse_app):
    at = browse_app.run()
    assert not at.exception
    assert "Widest divergence" not in html_text(at)
    assert not [b for b in at.button if b.key and b.key.startswith("find_open_")]


def test_a_finding_opens_its_topic_over_the_past_year(findings_app):
    at = findings_app.run()
    at.button(key="find_open_0").click().run()                     # ROS
    assert not at.exception
    assert dict(at.query_params) == {"q": "ros", "range": "1y", "from": "home"}
    assert at.selectbox(key="range_preset").value == "Past year"
    assert logged()[-1]["source"] == "home_finding"


def test_chart_titles_state_the_finding(sample_app):
    import os
    from core.search import open_data, search
    from core.takeaways import trend_title, who_title
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert not at.exception
    result = search("ros", JAN, JUN, con=open_data(Path(os.environ["BUZZ_VS_BUILD_DATA_DIR"])))
    md = [m.value for m in at.markdown]
    assert f"**{trend_title(result, False)}**" in md and f"**{who_title(result)}**" in md
    assert keyed(at._tree, "bvb-takeaways") is None


def test_main_chart_draws_no_callouts(sample_app, monkeypatch):
    # Direction A has no chart callouts, even when the report would write some.
    import json
    from core import takeaways
    note = takeaways.Callout(date(2020, 3, 1), takeaways.HN, 100.0, "Talk peak · Mar 2020 · 100")
    monkeypatch.setattr(takeaways, "callouts", lambda result, building: (note,))
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert not at.exception
    layout = json.loads(at.get("plotly_chart")[0].proto.spec)["layout"]
    assert not [a for a in layout["annotations"] if a.get("showarrow")]
    assert "Talk peak" not in json.dumps(layout)


def test_secondary_chart_dates_are_spaced_out():
    """Dec 19: about four flat date labels, so a narrow card never tilts or crowds them."""
    from app.streamlit_app import date_step
    assert date_step(date(2021, 5, 1), date(2026, 5, 1)) == "M24"     # Past 5 years: 2022, 2024, 2026
    assert date_step(date(2023, 5, 1), date(2026, 5, 1)) == "M12"     # Past 3 years
    assert date_step(date(2015, 1, 1), date(2026, 5, 1)) == "M36"     # the full range
    assert date_step(date(2025, 5, 1), date(2026, 5, 1)) == "M4"      # Past year
    assert date_step(date(2024, 5, 1), date(2026, 5, 1)) == "M6"


def test_charts_tag_their_lines_for_the_on_line_hover(sample_app):
    """Dec 19: Plotly's own box is off (hoverinfo "none"); each line's points carry their tag
    text for app/chart_hover.js, which draws the tags on the lines."""
    import json
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    specs = [json.loads(chart.proto.spec) for chart in at.get("plotly_chart")]
    main = lines(specs[0]["data"])
    assert [t["hoverinfo"] for t in main] == ["none", "none"]
    assert specs[0]["layout"]["hovermode"] == "x"
    talk, build = (t["customdata"] for t in main)
    assert all(tag.endswith(" HN") and tag[:-3].isdigit() for tag in talk)
    assert all(tag.endswith(" GH") and tag[:-3].isdigit() for tag in build)   # the legend: (GH)
    for spec in specs:                       # every chart: no native box, tags where there's a line
        tagged = [t for t in spec["data"] if t.get("hoverinfo") != "skip"]
        assert tagged and all(t["hoverinfo"] == "none" and "customdata" in t for t in tagged)
        assert spec["layout"]["hovermode"] == "x"


def test_only_new_searches_wait_for_a_slot(sample_app, monkeypatch):
    """A new search takes a slot; the same search again is cached and takes none."""
    taken, real = [], slots.search_slot
    monkeypatch.setattr(slots, "search_slot", lambda: taken.append(1) or real())
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert not at.exception and at.metric
    first = len(taken)
    assert first >= 1
    at.run()
    assert len(taken) == first


def test_suggested_terms_are_counted_in_a_slot(assist_app, monkeypatch):
    """Counting the terms and checking their years each read the data files."""
    at, _ = assist_app
    at.run()
    taken, real = [], slots.search_slot
    monkeypatch.setattr(slots, "search_slot", lambda: taken.append(1) or real())
    at.text_input[0].input("robots that see").run()
    before = len(taken)
    at.button(key="suggest").click().run()
    assert not at.exception
    assert len(taken) == before + 2
