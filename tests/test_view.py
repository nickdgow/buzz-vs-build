"""Tests for the app's display helpers (no Streamlit needed)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pytest

from app.view import (AI_TERMS_NOTE, ASSIST_DAILY_LIMIT, ASSIST_VISITOR_LIMIT, CHART_CAPTION,
                      DASH, GH, HN, fair_start, start_label, term_check,
                      NO_MATCHES, TRY_CHIPS, about_text, count_label, limit_message,
                      suggestion_query, suggestion_summary, topic_key,
                      automated_note,
                      chart_data, escape_markdown, format_growth, format_ratio, format_share,
                      month_label, quarter_ends, ratio_bars, repo_list, story_list,
                      talk_vs_building, tiles, verdict_block, verdict_line, volume_bars)
from core.metrics import month_range
from core.query import parse_query
from core.search import MonthRow, RepoMatch, SearchResult, StoryMatch
from core.verdict import Verdict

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
    gh_start_repos=40, gh_end_repos=50, top_stories=(), top_repos=(), top_repo_share=None,
    include_automated=False, automated_repos=0, automated_share=None, automated_names=())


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
    hn, gh, talk = tiles(BASE, typical=1.49)
    assert (hn.label, hn.value) == ("Hacker News growth", "+50%")
    assert hn.caption == ("Share of all HN stories: 10% → 10% "
                          "(3-month average, Jan 2020 – Jun 2020). Based on 40 stories in "
                          "the first 3 months and 60 in the last 3.")
    assert gh.caption.startswith("Share of all GitHub pushes: 10% → 10%")
    assert gh.caption.endswith("Based on 40 repos in the first 3 months and 50 in the last 3.")
    assert hn.flags == gh.flags == talk.flags == ()
    assert (talk.label, talk.value) == ("Talk vs. building", "1.25×")
    assert talk.caption == ("Talk grew 1.25× as fast as building · "
                            "Typical topic, same dates: 1.49×")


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


def test_automated_note_left_out():
    result = replace(BASE, automated_repos=5, automated_share=0.54,
                     automated_names=("rust-lang/crates.io-index", "acme/a_b", "x/y"))
    assert automated_note(result) == (
        r"Left out 5 automated repos (54% of matched pushes), such as "
        r"rust\-lang/crates\.io\-index, acme/a\_b, x/y. These are pushed by scripts, not people.")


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


JAN21 = date(2021, 1, 1)


def test_verdict_block_talk_ahead():
    v = Verdict("talk_ahead", effect=2.1, talk_rank=0.94, building_rank=0.04, ahead=41,
                usable=41, first_start=JAN, last_start=JAN21, compared=87)
    block = verdict_block(v)
    assert block.headline == "Talk is outpacing building"
    assert block.detail == ("Talk has grown faster relative to building than for 94% of typical "
                            "tech topics (across 41 start months, Jan 2020 – Jan 2021).")
    assert block.meaning.startswith("Interest is running ahead of real work more than usual.")
    assert block.caveat.startswith("Past activity compared with 87 everyday tech topics;")
    assert block.caveat.endswith("mature tools appear less often in new repo names.")


def test_verdict_block_building_ahead():
    v = Verdict("building_ahead", effect=0.26, talk_rank=0.0, building_rank=0.98, usable=41,
                first_start=JAN, last_start=JAN21, compared=87)
    block = verdict_block(v)
    assert block.headline == "Building is outpacing talk"
    assert "than for 98% of typical tech topics" in block.detail
    assert block.meaning == ("Developers are adopting this faster than the conversation "
                             "suggests. That can be an early sign of real adoption.")


@pytest.mark.parametrize("kind", ["typical", "not_enough_evidence", "not_enough_history",
                                  "short_range", "no_market"])
def test_no_block_without_a_verdict(kind):
    assert verdict_block(Verdict(kind)) is None


@pytest.mark.parametrize("kind, line", [
    ("typical", "Talk and building are moving like a typical tech topic."),
    ("not_enough_history", "No verdict. Too few months have both talk and building to "
                           "compare. Try a later start month."),
    ("short_range", "Pick a range of at least 3 years to see a verdict."),
    ("no_market", None),
    ("talk_ahead", None),
])
def test_verdict_line(kind, line):
    assert verdict_line(Verdict(kind), BASE) == line


def test_verdict_line_not_enough_evidence_lists_reasons():
    result = replace(BASE, top_repo_share=0.56,
                     top_repos=(RepoMatch(name="microsoft/onnx_runtime", pushes=9,
                                          url="https://github.com/microsoft/onnx_runtime"),))
    v = Verdict("not_enough_evidence", reasons=("thin_hn", "concentrated"), gh_growth=0.34)
    assert verdict_line(v, result) == (
        "No verdict. Too little Hacker News talk (fewer than 30 stories at the start or end "
        r"of the range). One repo makes up 56% of matched GitHub pushes (microsoft/onnx\_runtime).")


def test_verdict_line_adds_github_growth_when_only_talk_is_thin():
    v = Verdict("not_enough_evidence", reasons=("thin_hn",), gh_growth=0.34)
    assert verdict_line(v, BASE).endswith("of the range). GitHub building changed +34%.")


def test_verdict_line_other_reasons():
    v = Verdict("not_enough_evidence", reasons=("missing_index", "thin_repos"))
    assert verdict_line(v, BASE) == (
        "No verdict. Talk or building is missing at the start of the range. Too few GitHub "
        "repos (fewer than 30 at the start or end of the range).")


@pytest.mark.parametrize("share, shown", [
    (0.0, "0%"), (0.154, "15%"), (0.0996, "10%"), (0.0105, "1.1%"), (0.00996, "1.0%"),
    (0.0051, "0.51%"), (0.00087, "0.087%"), (0.0000406, "0.0041%")])
def test_format_share(share, shown):
    assert format_share(share) == shown


def test_talk_vs_building_both_directions():
    assert talk_vs_building(2.379, None) == "Talk grew 2.38× as fast as building"
    assert talk_vs_building(0.6, 1.49) == ("Building grew 1.67× as fast as talk · "
                                           "Typical topic, same dates: 1.49×")


def test_talk_vs_building_when_talk_stopped():
    assert talk_vs_building(0.0, None) == "Talk has stopped while building continues"


def test_talk_vs_building_without_a_ratio():
    assert talk_vs_building(None, 1.49) == "Needs talk and building at the start of the range."


def test_about_text_has_every_section_and_the_market_size():
    text = about_text(87)
    for lead in ("**The question.**", "**What a match means.**", "**Why shares, not counts.**",
                 "**Talk vs. building.**", "**The verdict.**", "**What's left out.**",
                 "**Blind spots.**", "**Sources.**"):
        assert lead in text
    assert "up to 87 everyday tech topics" in text


def test_chart_caption():
    assert CHART_CAPTION == ("Both lines start at 100. A line at 150 means that share is "
                             "50% higher than at the start.")


def test_about_text_claims_no_fixed_typical_value():
    # Found by the final review: the typical ratio is 1.49 from 2020 but 0.93 from 2015.
    text = " ".join(about_text(87).split())       # as rendered: line breaks read as spaces
    assert "near 1.5" not in text
    assert "compare it with the typical topic for the same dates" in text


def test_about_text_explains_why_tile_and_verdict_can_differ():
    # Found by the final review: Rust's tile shows 2.38x vs 1.49x while the verdict reads typical.
    text = " ".join(about_text(87).split())       # as rendered: line breaks read as spaces
    assert "The tile looks at one start month; the verdict looks at all of them" in text
    assert "(those with enough data for your dates)" in text
    assert "A talk-ahead or building-ahead verdict is shown only when" in text


def test_try_chips_each_carry_a_time_range():
    # Chosen Oct 13; ranges Nov 4 (LLM over 5 years grew from almost nothing).
    assert TRY_CHIPS == (("Blockchain", "blockchain", "Past 5 years"),
                         ("Python", "python", "Past 5 years"),
                         ("LLM", "llm, large language model", "Past 3 years"))
    from app.view import RANGE_PRESETS
    assert all(preset in RANGE_PRESETS for _, _, preset in TRY_CHIPS)


def quarterly(start: date, end: date, ratios=None) -> SearchResult:
    """BASE over start..end: 2 HN stories and 10 pushes a month, ratio 2.0 unless given."""
    rows = tuple(replace(row(m), hn_stories=2, gh_pushes=10,
                         signal_to_code=(ratios or {}).get(m, 2.0))
                 for m in month_range(start, end))
    return replace(BASE, start=start, end=end, months=rows)


def test_quarter_ends_after_the_start_plus_the_last_month():
    result = quarterly(date(2020, 1, 1), date(2020, 11, 1))
    assert quarter_ends(result) == [date(2020, 3, 1), date(2020, 6, 1), date(2020, 9, 1),
                                    date(2020, 11, 1)]
    assert quarter_ends(quarterly(date(2020, 3, 1), date(2020, 12, 1))) == [
        date(2020, 6, 1), date(2020, 9, 1), date(2020, 12, 1)]


def test_ratio_bars_mark_each_quarter_against_the_typical_topic():
    result = quarterly(date(2020, 1, 1), date(2020, 9, 1), {date(2020, 6, 1): 1.2})
    typical = {date(2020, 3, 1): 1.5, date(2020, 6, 1): 1.5, date(2020, 9, 1): 1.5}
    data = ratio_bars(result, typical)
    assert list(data.columns) == ["quarter", "vs_typical", "ratio", "typical", "side"]
    assert data.values.tolist() == [
        [date(2020, 3, 1), pytest.approx(2.0 / 1.5), 2.0, 1.5, "Talk ahead of typical"],
        [date(2020, 6, 1), pytest.approx(1.2 / 1.5), 1.2, 1.5, "Building ahead of typical"],
        [date(2020, 9, 1), pytest.approx(2.0 / 1.5), 2.0, 1.5, "Talk ahead of typical"]]


def test_ratio_bars_skip_quarters_without_a_typical_value_or_a_ratio():
    result = quarterly(date(2020, 1, 1), date(2020, 9, 1), {date(2020, 3, 1): None})
    data = ratio_bars(result, {date(2020, 3, 1): 1.5, date(2020, 9, 1): 1.5})
    assert data["quarter"].tolist() == [date(2020, 9, 1)]
    assert ratio_bars(result, {}) is None


def test_volume_bars_sum_each_quarter():
    data = volume_bars(quarterly(date(2020, 2, 1), date(2020, 7, 1)))
    assert data.values.tolist() == [[date(2020, 3, 1), 4, 20],    # Feb–Mar
                                    [date(2020, 6, 1), 6, 30],    # Apr–Jun
                                    [date(2020, 7, 1), 2, 10]]    # Jul (range ends)


def test_no_volume_bars_when_nothing_matched():
    empty = replace(quarterly(date(2020, 2, 1), date(2020, 7, 1)),
                    months=tuple(replace(r, hn_stories=0, gh_pushes=0)
                                 for r in quarterly(date(2020, 2, 1), date(2020, 7, 1)).months))
    assert volume_bars(empty) is None


def test_topic_key_normalizes_case_and_spaces():
    assert topic_key("  Small   Robots that SEE ") == "small robots that see"


def test_count_label_and_summary():
    assert count_label(310, 1200) == "310 stories · 1,200 repos"
    assert count_label(1, 1) == "1 story · 1 repo"
    assert suggestion_summary(4, 390, 2600) == "4 terms · ~390 HN stories · ~2,600 repos"
    assert suggestion_summary(1, 1, 1) == "1 term · ~1 HN story · ~1 repo"


def test_suggestion_query_joins_includes_and_minus_excludes():
    assert suggestion_query(["a", "b c"], ["d"]) == "a, b c, -d"
    assert suggestion_query(["a"], []) == "a"


@pytest.mark.parametrize("stamps, used_today, expected", [
    ([], 0, None),
    ([1000.0 + i for i in range(9)], 9, None),                  # 9 in the last hour
    ([1000.0 + i for i in range(10)], 10, ASSIST_VISITOR_LIMIT),  # the 11th
    ([1000.0 - 3600 - i for i in range(10)], 10, None),          # all over an hour old
    ([], 19, None),
    ([], 20, ASSIST_DAILY_LIMIT)])         # 20/day fits the $5 cap at Sonnet's ~$0.008
def test_limit_message(stamps, used_today, expected):
    assert limit_message(stamps, 1100.0, used_today) == expected



CHECK_START = date(2020, 1, 1)


@pytest.mark.parametrize("since, hn_first, gh_first, stories, repos, expected", [
    (2010, date(2012, 1, 1), date(2013, 1, 1), 50, 80, (True, None, None)),
    (2021, date(2023, 1, 1), date(2021, 4, 1), 50, 80,       # pgvector: coined after the start
     (False, "New since Jan 2023: counting it would turn its arrival into growth.", None)),
    (2021, date(2017, 2, 1), date(2014, 10, 1), 179, 243,    # pinecone: an older meaning
     (False, "Matches since 2014, but the term dates from ~2021; older matches may mean "
             "something else.", None)),
    (2000, date(2010, 1, 1), None, 500, 0, (True, None, "HN titles only")),       # c++
    (2000, None, date(2013, 1, 1), 0, 900, (True, None, "GitHub repos only")),
    (None, date(2012, 1, 1), date(2013, 1, 1), 50, 80, (True, None, None)),       # no year given
    (2020, None, None, 0, 0, (False, "No matches in our data", None)),
    # Found in the Oct 15 paid re-check: an old word used more is real growth in talk...
    (1980, date(2023, 4, 1), date(2015, 1, 1), 38, 15, (True, None, None)),      # humanoids
    # ...and a term too rare to show steady use is judged by the model's year.
    (2023, None, None, 24, 10,                                                   # unitree h1
     (False, "New since ~2023: counting it would turn its arrival into growth.", None)),
    (2016, None, None, 5, 0, (True, None, "HN titles only")),                    # apptronik
])
def test_term_check(since, hn_first, gh_first, stories, repos, expected):
    check = term_check(since, hn_first, gh_first, stories, repos, CHECK_START)
    assert (check.checked, check.note, check.side) == expected
    assert check.first == max((d for d in (hn_first, gh_first) if d), default=None)


@pytest.mark.parametrize("since, hn_first, gh_first, new_since", [
    (2021, date(2023, 1, 1), date(2021, 4, 1), date(2023, 1, 1)),    # by our data
    (2023, None, None, date(2023, 1, 1)),                            # by the model's year
    (2010, date(2012, 1, 1), date(2013, 1, 1), None)])               # not new
def test_term_check_new_since_feeds_the_fair_start(since, hn_first, gh_first, new_since):
    assert term_check(since, hn_first, gh_first, 10, 10, CHECK_START).new_since == new_since


def test_fair_start_is_when_the_last_new_term_appears_if_6_months_remain():
    end = date(2026, 5, 1)
    assert fair_start([date(2021, 4, 1), date(2023, 1, 1)], end) == date(2023, 1, 1)
    assert fair_start([date(2026, 3, 1)], end) is None
    assert fair_start([], end) is None
    assert start_label(date(2023, 1, 1)) == "Start from Jan 2023 so every term exists"


def test_about_text_explains_ai_terms():
    assert "**AI-suggested terms.**" in about_text(87)
    assert AI_TERMS_NOTE.startswith("Terms suggested by AI and chosen by you.")



def test_about_text_says_searches_are_logged_anonymously():
    assert "logged without IP addresses or personal data" in " ".join(about_text(87).split())


def test_presets_count_back_from_the_last_month():
    from app.view import preset_range
    first, last = date(2015, 1, 1), date(2026, 5, 1)
    assert preset_range("Past year (chart only)", first, last) == (date(2025, 6, 1), last)
    assert preset_range("Past 3 years", first, last) == (date(2023, 6, 1), last)
    assert preset_range("Past 5 years", first, last) == (date(2021, 6, 1), last)
    assert preset_range("All (since 2015)", first, last) == (first, last)
    # Never before the first month of data.
    assert preset_range("Past 10 years", date(2018, 1, 1), last) == (date(2018, 1, 1), last)


def test_every_verdict_preset_is_long_enough_for_a_verdict():
    # The verdict needs 3 years (core.verdict); only presets marked "chart only" are shorter.
    from app.view import RANGE_PRESETS
    for label, months in RANGE_PRESETS.items():
        assert (months is None or months >= 36) != ("chart only" in label)


def test_range_problem_catches_backwards_and_short_ranges():
    from app.view import range_label, range_problem
    assert range_problem(date(2020, 6, 1), date(2020, 1, 1)) == (
        "The end month comes before the start month.")
    assert range_problem(date(2020, 1, 1), date(2020, 5, 1)) == "Pick a range of at least 6 months."
    assert range_problem(date(2020, 1, 1), date(2020, 6, 1)) is None
    assert range_label(date(2021, 6, 1), date(2026, 5, 1)) == "Jun 2021 – May 2026"


def test_csv_has_one_labeled_row_per_month():
    import csv
    import io
    from app.view import csv_data
    result = replace(BASE, months=(replace(row(JAN), hn_share=0.000041, gh_share=0.0123,
                                           signal_to_code=1.0),
                                   replace(row(FEB, 150.0, 120.0), hn_stories=7,
                                           signal_to_code=1.25),
                                   row(date(2020, 3, 1), None, None)))
    rows = list(csv.reader(io.StringIO(csv_data(result))))
    assert rows[0] == ["Month", "Hacker News stories", "GitHub pushes",
                       "Hacker News share of all stories (%)", "GitHub share of all pushes (%)",
                       "Hacker News index (start = 100)", "GitHub index (start = 100)",
                       "Talk vs. building (HN index / GitHub index)"]
    assert rows[1] == ["2020-01", "1", "1", "0.0041", "1.23", "100.0", "100.0", "1.0"]
    assert rows[2] == ["2020-02", "7", "1", "10", "10", "150.0", "120.0", "1.25"]
    assert rows[3][5:] == ["", "", ""]                # no index: empty cells, not "None"


def test_csv_file_name_says_what_was_searched():
    from app.view import csv_file_name
    assert csv_file_name("LLM, large language model", JAN, JUN, False) == (
        "buzz-vs-build_llm-large-language-model_2020-01_to_2020-06.csv")
    assert csv_file_name("ros, -minecraft", JAN, JUN, True) == (
        "buzz-vs-build_ros-minecraft_2020-01_to_2020-06_with-automated.csv")
    assert csv_file_name("c++ / Rust!!" + "x" * 80, JAN, JUN, False).startswith(
        "buzz-vs-build_c-rust")
    assert len(csv_file_name("x" * 200, JAN, JUN, False)) < 80


def test_format_momentum():
    from app.view import format_momentum
    assert [format_momentum(v) for v in (0.5, -0.42, 12.0, None, 0.0)] == [
        "+50%", "−42%", "> +999%", "New", "+0%"]


def test_sparkline_svg_has_two_lines_scaled_to_their_own_peaks():
    from app.view import sparkline_svg
    svg = sparkline_svg((0.0, 0.5, 1.0), (0.0, 0.0, 0.0), 300, 100)
    assert svg.startswith("<svg") and svg.count("<polyline") == 2
    assert 'stroke="#EB6834"' in svg and 'stroke="#2A78D6"' in svg   # an <img> can't read CSS vars
    assert 'points="0,96 150,50 300,4"' in svg            # talk reaches the top at its peak
    assert 'points="0,96 150,96 300,96"' in svg           # a flat zero line stays at the bottom


def test_story_sentences():
    from app.view import story_sentence
    assert story_sentence(-0.42, 2.24) == "The talk cooled while developers kept building."
    assert story_sentence(0.29, -0.47) == "The buzz grew while building slowed."
    assert story_sentence(4.9, 19.9) == "Building is growing even faster than the talk."
    assert story_sentence(7.4, 1.2) == "The talk is running ahead of the building."
    assert story_sentence(-0.3, -0.4) == "Both talk and building are cooling."


def test_window_label():
    from app.view import window_label
    assert window_label(date(2026, 5, 1)) == "Mar–May 2026 vs a year earlier"
    assert window_label(date(2026, 1, 1)) == "Nov 2025–Jan 2026 vs a year earlier"


def test_sparkline_goes_in_an_img_tag():
    # st.html strips inline <svg> (found Nov 5), so the chart is an image.
    import base64
    from app.view import sparkline_img
    tag = sparkline_img((0.0, 1.0), (1.0, 0.0), 300, 100, "Vibe coding")
    assert tag.startswith('<img class="bvb-spark" src="data:image/svg+xml;base64,')
    encoded = tag.split("base64,")[1].split('"')[0]
    assert base64.b64decode(encoded).decode().startswith("<svg")
    assert 'alt="Vibe coding: talk and building over two years"' in tag


def test_building_only_when_talk_is_thin_but_building_is_not():
    from app.view import building_only
    assert not building_only(BASE)                                          # enough of both
    quiet = replace(BASE, hn_start_stories=5)
    assert building_only(quiet)
    assert not building_only(replace(quiet, gh_end_repos=5))                # building thin too
    assert not building_only(replace(quiet, months=(row(JAN, 100.0, None), row(FEB, 150.0, None))))
    no_talk = replace(quiet, months=(row(JAN, None, 100.0), row(FEB, None, 120.0)))
    assert building_only(no_talk)                                           # zero talk at start


def test_building_only_note_counts_stories_in_the_range():
    from app.view import building_only_note
    assert building_only_note(replace(BASE, hn_start_stories=5)) == (
        "Too little Hacker News talk to compare (2 stories in this range), so this topic is "
        "rated on GitHub building.")


def test_building_only_tiles_show_typical_growth_and_flag_stories():
    from app.view import building_only_tiles
    gh, repos, stories = building_only_tiles(replace(BASE, hn_start_stories=5), -0.39)
    assert (gh.label, gh.value) == ("GitHub growth", "+20%")
    assert gh.caption.endswith("in the last 3. Typical topic, same dates: −39%.")
    assert (repos.label, repos.value) == ("Active repos", "40 → 50")
    assert repos.caption == "Repos with pushes in the first 3 months and the last 3."
    assert (stories.label, stories.value, stories.flags) == ("Hacker News stories", "2", ("Thin data",))
    assert stories.caption == ("Matched stories in this range: too few to compare with building, "
                               "so this topic is rated on GitHub building.")
    assert "Typical topic" not in building_only_tiles(replace(BASE, hn_start_stories=5), None)[0].caption


def test_building_only_verdict_text():
    from app.view import building_only_verdict
    quiet = replace(BASE, hn_start_stories=5)
    assert building_only_verdict(quiet, -0.1) == (
        "Building only: too little Hacker News talk for a talk-vs-building verdict. "
        "Building +20% over these dates; the typical topic −10%.")
    assert building_only_verdict(quiet, None) == (
        "Building only: too little Hacker News talk for a talk-vs-building verdict. "
        "Building +20% over these dates.")


def test_our_data_explains_cleansing_and_quiet_topics():
    from app.view import our_data_text
    text = our_data_text(87)
    for phrase in ("Data cleansing", "rated on GitHub building", "168 topics", "13 domains",
                   "Quiet", "200 repos"):
        assert phrase in text, phrase
    assert "nine domains" not in text


def year_of(stories_per_month: int) -> tuple[MonthRow, ...]:
    """Twelve months, each with the same number of matched stories."""
    return tuple(replace(row(m), hn_stories=stories_per_month) for m in month_range(JAN, date(2020, 12, 1)))


def test_building_only_needs_under_50_stories_in_the_last_year():
    # Final review: thin_hn alone (under 30 stories in a 3-month window) caught Django.
    from app.view import building_only
    thin_window = replace(BASE, hn_start_stories=5)
    assert not building_only(replace(thin_window, months=year_of(5)))   # 60 a year: not quiet
    assert building_only(replace(thin_window, months=year_of(4)))       # 48 a year: quiet


def test_building_only_not_when_one_repo_dominates():
    from app.view import building_only
    quiet = replace(BASE, hn_start_stories=5)
    assert not building_only(replace(quiet, top_repo_share=0.6))
    assert building_only(replace(quiet, top_repo_share=0.4))


# Result page redesign (Nov 6): counted tiles, Thin data flags, and the new charts' rows.

def test_thin_data_flag_under_30_at_either_end():
    hn, gh, _ = tiles(replace(BASE, hn_end_stories=29, gh_start_repos=30))
    assert hn.flags == ("Thin data",) and gh.flags == ()
    assert tiles(replace(BASE, gh_end_repos=29))[1].flags == ("Thin data",)


def test_ratio_tile_flagged_when_either_side_is_thin():
    assert tiles(replace(BASE, gh_start_repos=3))[2].flags == ("Thin data",)
    assert tiles(replace(BASE, hn_start_stories=3))[2].flags == ("Thin data",)


def test_one_repo_flag_shows_the_share():
    result = replace(BASE, top_repo_share=0.62, gh_start_repos=3,
                     top_repos=(RepoMatch(name="acme/big", pushes=62, url="https://github.com/acme/big"),))
    gh = tiles(result)[1]
    assert gh.flags == ("Thin data", "One repo: 62%")
    assert "One repo, acme/big, holds 62% of matched pushes." in gh.caption


def months_with(values, field):
    return tuple(replace(row(date(2020, i + 1, 1)), **{field: v}) for i, v in enumerate(values))


def test_vs_typical_rows_gap_where_no_ratio():
    from app.view import vs_typical_rows
    months = tuple(replace(r, signal_to_code=s) for r, s in zip(months_with([0] * 3, "gh_repos"), (2.0, None, 1.0)))
    typical = {date(2020, 1, 1): 1.0, date(2020, 2, 1): 1.0, date(2020, 3, 1): 4.0}
    data = vs_typical_rows(replace(BASE, months=months), typical)
    values = list(data["vs_typical"])
    assert values[0] == 2.0 and values[1] != values[1] and values[2] == 0.25   # NaN: a gap
    assert vs_typical_rows(replace(BASE, months=months), {}) is None


def test_projects_rows_none_without_github_index():
    from app.view import projects_rows
    months = months_with([3, 5, 54], "gh_repos")
    assert list(projects_rows(replace(BASE, months=months))["repos"]) == [3, 5, 54]
    no_gh = tuple(replace(r, gh_index=None) for r in months)
    assert projects_rows(replace(BASE, months=no_gh)) is None


def test_projects_caption_names_first_and_last():
    from app.view import projects_caption
    months = months_with([3, 5, 54], "gh_repos")
    assert projects_caption(replace(BASE, months=months)) == (
        "Repos with pushes in the past 3 months, month by month: 3 → 54.")


def who_result(n_repos=10):
    repos = tuple(RepoMatch(name=f"acme/r{i}", pushes=p, url=f"https://github.com/acme/r{i}")
                  for i, p in enumerate((40, 20, 10, 5, 5, 5, 5)))
    months = tuple(replace(r, gh_pushes=50) for r in months_with([0, 0], "gh_repos"))   # 100 pushes in range
    return replace(BASE, top_repos=repos, months=months, gh_range_repos=n_repos)


def test_whos_building_adds_everyone_else():
    from app.view import WhoRow, whos_building, who_caption
    rows = whos_building(who_result())
    assert [r.name for r in rows] == ["acme/r0", "acme/r1", "acme/r2", "acme/r3", "acme/r4",
                                      "acme/r5", "Everyone else (4 repos)"]
    assert rows[0] == WhoRow("acme/r0", "https://github.com/acme/r0", 0.4)
    assert rows[-1].url is None and abs(rows[-1].share - 0.15) < 1e-9
    assert who_caption(who_result(), rows) == (
        "Share of matched GitHub pushes, Jan 2020 – Jun 2020. The top 6 of 10 repos hold 85%.")
    assert whos_building(replace(BASE, top_repos=())) == ()


def test_whos_building_has_no_everyone_else_when_all_are_shown():
    from app.view import whos_building
    assert whos_building(who_result(n_repos=6))[-1].name == "acme/r5"


def test_whos_building_html_escapes_names():
    from app.view import WhoRow, whos_building_html
    html = whos_building_html((WhoRow("<script>/x", "https://github.com/<script>/x", 0.5),
                               WhoRow("Everyone else (3 repos)", None, 0.5)))
    assert "<script>" not in html and "&lt;script&gt;/x" in html
    assert 'href="https://github.com/%3Cscript%3E/x"' in html
