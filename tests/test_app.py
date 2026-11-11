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


def base_label(metric) -> str:
    """A tile's label without its flag badges (redesign, Nov 6)."""
    return metric.label.split(" :orange-badge[")[0]


def set_range(at, start, end):
    """Set a custom range, as the Custom dialog's Apply does, then rerun."""
    at.session_state["start"], at.session_state["end"] = start, end
    at.session_state["range_preset"] = "Custom…"
    at.run()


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
    return AppTest.from_file(APP, default_timeout=30)


def test_hint_before_first_search(sample_app):
    at = sample_app.run()
    assert not at.exception
    assert len(at.info) == 1
    assert not at.metric


def test_search_shows_tiles_chart_and_lists(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert [base_label(m) for m in at.metric] == ["Hacker News growth", "GitHub growth", "Talk vs. building"]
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


def test_short_range_shows_warning(sample_app):
    at = sample_app.run()
    set_range(at, JAN, MAR)
    at.text_input[0].input("ros").run()
    assert not at.exception
    assert "at least 6 months" in at.warning[0].value


def test_missing_data_shows_error(tmp_path, monkeypatch):
    monkeypatch.setenv("BUZZ_VS_BUILD_DATA_DIR", str(tmp_path / "empty"))
    at = AppTest.from_file(APP, default_timeout=30).run()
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


def test_how_this_works_shows_before_a_search(sample_app):
    at = sample_app.run()
    assert not at.exception
    assert [e.label for e in at.expander] == ["How this works"]


def test_try_chips_fill_the_search_and_run_it(sample_app):
    at = sample_app.run()
    assert [b.label for b in at.button] == ["Blockchain", "Python", "LLM"]
    at.button[2].click().run()
    assert not at.exception
    assert at.text_input[0].value == "llm, large language model"
    assert at.selectbox(key="range_preset").value == "Past 3 years"     # the chip's own range
    assert at.session_state["start"] == date(2023, 6, 1)
    assert [base_label(m) for m in at.metric] == ["Hacker News growth", "GitHub growth",
                                            "Talk vs. building"]


def test_no_chart_puts_the_notes_where_the_chart_goes(sample_app):
    at = sample_app.run()
    at.text_input[0].input("zzzz").run()        # matches nothing in the sample
    assert not at.exception
    assert not at.get("plotly_chart")
    assert any("No Hacker News stories match" in c.value for c in at.caption)
    assert len(at.warning) == 0


def test_automated_toggle_sits_under_the_chart(sample_app):
    # Oct 13 design change: the toggle and its line go right under the chart.
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    chart_column = next(column for column in at.columns if column.get("plotly_chart"))
    assert chart_column.get("toggle")
    assert any(c.value.startswith("Left out 1 automated repo") for c in chart_column.caption)


def test_time_range_opens_on_the_past_5_years(sample_app):
    # Nov 4 design change: presets like Google Trends replace the From and To dropdowns.
    at = sample_app.run()
    assert [box.label for box in at.selectbox] == ["Time range"]
    assert at.selectbox(key="range_preset").value == "Past 5 years"
    assert (at.session_state["start"], at.session_state["end"]) == (
        date(2021, 6, 1), date(2026, 5, 1))
    assert any(c.value == "Jun 2021 – May 2026" for c in at.caption)


def test_a_preset_sets_the_range(sample_app):
    at = sample_app.run()
    at.selectbox(key="range_preset").set_value("Past year (chart only)").run()
    assert (at.session_state["start"], at.session_state["end"]) == (
        date(2025, 6, 1), date(2026, 5, 1))
    at.selectbox(key="range_preset").set_value("All (since 2015)").run()
    assert at.session_state["start"] == date(2015, 1, 1)


def test_custom_opens_a_dialog_that_sets_the_range(sample_app):
    at = sample_app.run()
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


def test_custom_dialog_blocks_a_range_under_6_months(sample_app):
    at = sample_app.run()
    at.selectbox(key="range_preset").set_value("Custom…").run()
    at.selectbox[1].set_value(JAN)
    at.selectbox[2].set_value(MAR).run()
    assert next(b for b in at.button if b.label == "Apply").disabled
    assert any(c.value == "Pick a range of at least 6 months." for c in at.caption)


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


def test_results_offer_the_data_as_csv(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    buttons = at.get("download_button")
    assert len(buttons) == 1
    assert buttons[0].proto.label == "Download data (CSV)"
    # Clicking it doesn't rerun the page (and so doesn't log the search again).
    assert buttons[0].proto.ignore_rerun is True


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
    assert "✦ Suggest terms" not in [b.label for b in at.button]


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
    assert at.checkbox[0].help == r"the \*core\* term"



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
    assert entries[0]["start"] == "2021-06" and entries[0]["end"] == "2026-05"


def test_chip_and_invalid_searches_are_logged_with_their_source(sample_app):
    at = sample_app.run()
    at.button[1].click().run()                    # the Python chip
    at.text_input[0].input("-ros").run()          # not a valid search
    assert [(e["terms"], e["source"], e["view"]) for e in logged()] == [
        ("python", "chip", "normal"), ("-ros", "typed", "invalid")]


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


def test_server_warms_the_try_chips_without_logging_them(sample_app, monkeypatch, capsys):
    monkeypatch.setenv("BUZZ_VS_BUILD_WARM_CHIPS", "1")
    at = sample_app.run()
    for thread in warm_threads():
        thread.join(timeout=30)
    assert not at.exception
    assert not warm_threads()
    assert "Warmed 3 Try chips" in capsys.readouterr().out
    assert logged() == []                       # a warm-up isn't a visitor's search
    at.button[1].click().run()                  # the Python chip, now from the cache
    assert not at.exception
    assert [base_label(m) for m in at.metric] == ["Hacker News growth", "GitHub growth",
                                            "Talk vs. building"]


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
                   "No IP addresses", "Download data (CSV)", "87 everyday tech",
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
    assert "--bvb-page: #FAF9F6" in css and "prefers-color-scheme: dark" in css
    assert "/app/static/fonts/Inter-Variable.ttf" in css and "Fraunces" in css
    assert logos and logos[0][0] == "app/static/logo.svg"


def test_charts_use_inter_and_transparent_backgrounds(sample_app):
    import json
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    for chart in at.get("plotly_chart"):
        layout = json.loads(chart.proto.spec)["layout"]
        assert layout["paper_bgcolor"] == "rgba(0,0,0,0)" and layout["plot_bgcolor"] == "rgba(0,0,0,0)"
        assert layout["font"]["family"].startswith("Inter")


def write_categories(folder, rows):
    """A hand-made category file in the sample folder, stamped with its build IDs."""
    from core.browse import TopicRow
    from core.momentum import Cuts
    from core.search import open_data
    from pipeline.build_categories import write_category_file
    full = [TopicRow(category=c, label=label, terms=terms, talk=talk, build=build,
                     talk_pct=pcts[0] if pcts else 0.5, build_pct=pcts[1] if pcts else 0.5,
                     stories_12m=200, repos_12m=200, signal=signal, best_preset=preset,
                     talk_series=(0.1,) * 24, build_series=(0.2,) * 24)
            for c, label, terms, talk, build, signal, preset, *pcts in rows]
    cuts = Cuts(-0.43, -0.17, 0.19)
    write_category_file(open_data(folder), folder / "category_topics.parquet", full, cuts, cuts)


FEATURED = [("Agentic AI", "ROS", "ros", -0.42, 2.24, "Building outpacing", "Past 2 years (chart only)"),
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


def test_landing_shows_tagline_story_and_gaps(browse_app):
    at = browse_app.run()
    assert not at.exception
    page = html_text(at)
    assert "Hype is noise." in page and "Code is signal." in page
    assert "This year's sharpest split" in page and "ROS" in page and "−42%" in page
    assert "data:image/svg+xml;base64," in page                     # the story's chart
    assert all(label in page for label in ("SLAM", "Nav", "Lidar"))
    assert "Blockchain" not in [b.label for b in at.button]          # gap cards replace Try chips


def test_story_click_runs_its_search_with_its_best_preset(browse_app):
    at = browse_app.run()
    set_range(at, JAN, JUN)                                          # a Custom range first
    at.button(key="story_open").click().run()
    assert not at.exception
    assert at.text_input[0].value == "ros"
    assert at.selectbox(key="range_preset").value == "Past 2 years (chart only)"
    assert at.session_state["start"] == date(2024, 6, 1)
    assert logged()[-1]["source"] == "featured"
    assert "Hype is noise." not in html_text(at)                     # the landing view stepped aside


def test_gap_card_click_logs_featured(browse_app):
    at = browse_app.run()
    at.button(key="gap_open_0").click().run()
    assert at.text_input[0].value == "slam" and logged()[-1]["source"] == "featured"


def test_no_category_file_falls_back_to_try_chips(sample_app):
    at = sample_app.run()
    assert "Hype is noise." in html_text(at)
    assert "This year's sharpest split" not in html_text(at)
    assert [b.label for b in at.button] == ["Blockchain", "Python", "LLM"]


TABLE = [("Data & databases", "Mild", "ros", 0.1, 0.0, "Typical", "Past 5 years", 0.6, 0.5),
         ("Data & databases", "Thin", "slam", 0.9, 0.9, "Thin data", "Past year (chart only)", 1.0, 1.0),
         ("Data & databases", "Strong", "navigation", -0.4, 2.0, "Building outpacing", "Past 3 years",
          0.2, 1.0)]


@pytest.fixture
def table_app(sample_app):
    """The sample page with a category file holding a three-row Data & databases table."""
    import os
    write_categories(Path(os.environ["BUZZ_VS_BUILD_DATA_DIR"]), FEATURED + TABLE)
    return sample_app


def test_choosing_a_category_shows_its_table_in_strength_order(table_app):
    at = table_app.run()
    assert at.button_group(key="category").value is None
    at.button_group(key="category").set_value("Data & databases").run()
    assert not at.exception
    page = html_text(at)
    assert page.index("Strong") < page.index("Mild") < page.index(">Thin<")
    assert "bvb-row-thin" in page                                  # Thin data rows are muted
    assert "SLAM" not in page.split("Change in share")[1]          # gap cards gave way


def test_table_caption_names_the_window_and_typical(table_app):
    at = table_app.run()
    at.button_group(key="category").set_value("Data & databases").run()
    assert ("Change in share over 12 months (Mar–May 2026 vs a year earlier). "
            "Typical topic: talk −17%, building −17%.") in html_text(at)
    assert 'href="/our-data"' in html_text(at)


def test_row_click_searches_and_logs_category(table_app):
    at = table_app.run()
    at.button_group(key="category").set_value("Data & databases").run()
    at.button(key="row_open_0").click().run()                      # Strong, the top row
    assert at.text_input[0].value == "navigation"
    assert at.selectbox(key="range_preset").value == "Past 3 years"
    assert logged()[-1]["source"] == "category"


def test_typing_a_search_hides_the_table(table_app):
    at = table_app.run()
    at.button_group(key="category").set_value("Data & databases").run()
    at.text_input[0].input("ros").run()
    assert "Change in share" not in html_text(at)


def _slot_holding(at, button_key: str) -> int | None:
    """The top-level page slot whose content holds the button with this key."""
    from streamlit.testing.v1.element_tree import Block
    for index, child in at.main.children.items():
        if isinstance(child, Block) and any(b.key == button_key for b in child.button):
            return index
    return None


def test_search_empties_the_landing_slot(table_app):
    # Nov 10 bug: while a new search ran (15 s on the server), the category table's
    # leftover rows showed faded and piled up inside the result's side-by-side row.
    # The landing content and the result never share a slot: a search sends an empty
    # element to the landing slot first, which wipes the old table at once.
    from streamlit.testing.v1.element_tree import Block
    at = table_app.run()
    at.button_group(key="category").set_value("Data & databases").run()
    slot = _slot_holding(at, "row_open_0")
    assert slot is not None
    at.text_input[0].input("ros").run()
    assert not isinstance(at.main.children[slot], Block)
    at.button(key="back_home").click().run()                      # and back: the result slot empties
    assert _slot_holding(at, "gap_open_0") == slot or _slot_holding(at, "row_open_0") == slot


def test_choosing_a_chip_clears_the_search(table_app):
    at = table_app.run()
    at.text_input[0].input("ros").run()
    at.button_group(key="category").set_value("Data & databases").run()
    assert at.text_input[0].value == ""
    assert "Change in share" in html_text(at)


def test_search_hides_the_hero(sample_app):
    # Nov 5 redesign: a search steps the landing view aside; the result takes the page.
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    assert "Hype is noise." not in html_text(at)
    assert not at.title                                     # no big page title above results


def test_back_link_clears_the_search(sample_app):
    at = sample_app.run()
    at.text_input[0].input("ros").run()
    at.button(key="back_home").click().run()
    assert not at.exception
    assert at.text_input[0].value == ""
    assert "Hype is noise." in html_text(at)


def test_no_back_link_on_the_landing_view(sample_app):
    at = sample_app.run()
    assert "back_home" not in [b.key for b in at.button]


def test_how_this_works_stays_with_a_result(browse_app):
    # Final review: the redesign keeps "How this works" folded, not gone, after a search.
    at = browse_app.run()
    at.text_input[0].input("ros").run()
    assert [e.label for e in at.expander] == ["How this works"]


def test_quiet_row_reads_Quiet():
    # Taxonomy v2: a building-only topic's Talk cell says Quiet, not a percentage.
    from core.browse import TopicRow
    from app.landing import _row_html
    quiet = TopicRow(category="Chips & Accelerators", label="Zephyr", terms="zephyr", talk=-0.6,
                     build=0.3, talk_pct=0.1, build_pct=0.9, stories_12m=15, repos_12m=856,
                     signal="Building outpacing", best_preset="Past 5 years",
                     talk_series=(0.0,) * 24, build_series=(0.1,) * 24, quiet=True)
    html = _row_html(quiet)
    assert '<span class="bvb-talk">Quiet</span>' in html
    assert "−60%" not in html and "+30%" in html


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
    return AppTest.from_file(APP, default_timeout=30)


RATIO_TITLE = "**Talk vs. building, compared with the typical topic**"   # the old quarterly chart
VS_TYPICAL_TITLE = "**Talk vs. building, against the typical topic**"
NEW_TITLES = (VS_TYPICAL_TITLE, "**How many projects are building it**", "**Who's building it**")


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
    assert [trace["name"] for trace in buzz["data"]] == ["GitHub"]
    captions = [c.value for c in at.caption]
    assert ("Too little Hacker News talk to compare (6 stories in this range), so this topic is "
            "rated on GitHub building.") in captions
    gh_tile = next(m for m in at.metric if base_label(m) == "GitHub growth")
    assert any(c.value.endswith("Typical topic, same dates: +95%.") for c in at.caption), gh_tile
    assert [base_label(m) for m in at.metric] == ["GitHub growth", "Active repos", "Hacker News stories"]
    assert [m.value for m in at.metric][1:] == ["35 → 35", "6"]
    assert RATIO_TITLE not in [md.value for md in at.markdown]


def test_normal_search_unchanged(quiet_app):
    at = quiet_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("busy").run()
    assert not at.exception
    assert len(charts(at)[0]["data"]) == 2
    assert [base_label(m) for m in at.metric] == ["Hacker News growth", "GitHub growth",
                                            "Talk vs. building"]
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
    assert "**How many projects are building it**" in md and "**Who's building it**" in md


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
    assert "**How many projects are building it**" in markdown_text(at)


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
    assert VS_TYPICAL_TITLE not in md and "**Who's building it**" in md


def test_tiles_show_flags(sample_app):
    at = sample_app.run()
    set_range(at, JAN, JUN)
    at.text_input[0].input("ros").run()
    assert all("Thin data" in m.label for m in at.metric)   # the raw label carries the badge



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
