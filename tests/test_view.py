"""Tests for the app's display helpers (no Streamlit needed)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime

import pytest

from app.view import (AI_TERMS_NOTE, ahead_runs, lead_segments, tile_key, Tile, ASSIST_DAILY_LIMIT, ASSIST_VISITOR_LIMIT, CHART_CAPTION,
                      DASH, GH, HN, fair_start, start_label, term_check,
                      NO_MATCHES, TRY_CHIPS, about_text, count_label, limit_message,
                      suggestion_query, suggestion_summary, topic_key,
                      automated_note,
                      chart_data, escape_markdown, format_growth, format_ratio, format_share,
                      month_label, repo_list, story_list,
                      talk_vs_building, tiles)
from core.metrics import month_range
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
    assert (hn.label, hn.value) == ("Hacker News (HN) stories", "+50%")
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
                 "**Talk vs. building.**", "**Thin data.**", "**The typical topic.**",
                 "**What's left out.**",
                 "**Blind spots.**", "**Sources.**"):
        assert lead in text
    assert "Up to 87 everyday tech topics" in text


def test_chart_caption():
    assert CHART_CAPTION == ("Both lines start at 100. A line at 150 means that share is "
                             "50% higher than at the start.")


def test_about_text_claims_no_fixed_typical_value():
    # Found by the final review: the typical ratio is 1.49 from 2020 but 0.93 from 2015.
    text = " ".join(about_text(87).split())       # as rendered: line breaks read as spaces
    assert "near 1.5" not in text
    assert "compare it with the typical topic for the same dates" in text


def test_about_text_explains_thin_data_and_the_typical_topic():
    # Result page redesign (Nov 6): the verdict paragraph became these two.
    text = " ".join(about_text(87).split())       # as rendered: line breaks read as spaces
    assert "rests on fewer than 30 stories or 30 repos in the first or last 3 months" in text
    assert "Up to 87 everyday tech topics with enough data for your dates." in text


def test_try_chips_each_carry_a_time_range():
    # Chosen Oct 13; ranges Nov 4 (LLM over 5 years grew from almost nothing).
    assert TRY_CHIPS == (("Blockchain", "blockchain", "Past 5 years"),
                         ("Python", "python", "Past 5 years"),
                         ("LLM", "llm, large language model", "Past 3 years"))
    from app.view import RANGE_PRESETS
    assert all(preset in RANGE_PRESETS for _, _, preset in TRY_CHIPS)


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


def test_preset_names_carry_no_verdict_notes():
    # Nov 11: the verdict is gone (Nov 6), so no preset says "(chart only)" any more.
    from app.view import RANGE_PRESETS
    assert list(RANGE_PRESETS) == ["Past year", "Past 2 years", "Past 3 years", "Past 5 years",
                                   "Past 10 years", "All (since 2015)"]


def test_preset_ranges_are_year_over_year():
    from app.view import preset_range
    first, last = date(2015, 1, 1), date(2026, 5, 1)
    assert preset_range("Past year", first, last) == (date(2025, 5, 1), last)
    assert preset_range("Past 3 years", first, last) == (date(2023, 5, 1), last)
    assert preset_range("Past 5 years", first, last) == (date(2021, 5, 1), last)
    assert preset_range("All (since 2015)", first, last) == (first, last)
    # Never before the first month of data.
    assert preset_range("Past 10 years", date(2018, 1, 1), last) == (date(2018, 1, 1), last)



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
    from app.style import LIGHT                           # an <img> can't read CSS vars
    assert f'stroke="{LIGHT["talk"]}"' in svg and f'stroke="{LIGHT["build"]}"' in svg
    assert 'points="0,96 150,50 300,4"' in svg            # talk reaches the top at its peak
    assert 'points="0,96 150,96 300,96"' in svg           # a flat zero line stays at the bottom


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
    assert (gh.label, gh.value) == ("GitHub (GH) pushes", "+20%")
    assert gh.caption.endswith("in the last 3. Typical topic, same dates: −39%.")
    assert (repos.label, repos.value) == ("Active repos", "40 → 50")
    assert repos.caption == "Repos with pushes in the first 3 months and the last 3."
    assert (stories.label, stories.value, stories.flags) == ("Hacker News (HN) stories", "2", ("Thin data",))
    assert stories.caption == ("Matched stories in this range: too few to compare with building, "
                               "so this topic is rated on GitHub building.")
    assert "Typical topic" not in building_only_tiles(replace(BASE, hn_start_stories=5), None)[0].caption


def test_our_data_explains_cleansing_and_quiet_topics():
    from app.view import our_data_text
    text = our_data_text(87)
    for phrase in ("Data cleansing", "rated on GitHub building", "168 topics", "13 domains",
                   "Quiet", "200 repos"):
        assert phrase in text, phrase
    assert "nine domains" not in text


def test_our_data_describes_the_current_site():
    # Dec 3: the Nov 10 split retired the category chips and the Search page's cards; topics
    # open on Past 5 years; and GH Archive's gaps are a recording problem, not a decline.
    from app.view import our_data_text
    text = our_data_text(87)
    for gone in ("Browse by category", "Search page", "under each chart", "longest range",
                 "a fix that counts contributors from pushes alone is planned"):
        assert gone not in text, gone
    for phrase in ("**Categories** tab", "Biggest gap", "sorted by talk, building, or stories",
                   "past 5 years", "Include automated repos", "a gap in the recording",
                   "most pushes too"):
        assert phrase in text, phrase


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


def test_overview_html_has_more_only_for_descriptions():
    from datetime import date as d
    from app.view import overview_html
    from core.overview import AI_SOURCE, Overview, about_this_search
    assert "More" in overview_html(Overview("Rust", "One. Two. Three.", AI_SOURCE))
    fallback = about_this_search("rust", 5, 5, d(2021, 6, 1), d(2026, 5, 1))
    assert "More" not in overview_html(fallback) and "bvb-ov-toggle" not in overview_html(fallback)


def test_one_repo_caption_escapes_markdown_in_the_name():
    # Final review (Nov 6): st.caption renders Markdown, so zero_trust_project lost its underscores.
    result = replace(BASE, top_repo_share=0.62,
                     top_repos=(RepoMatch(name="acme/zero_trust_project", pushes=62,
                                          url="https://github.com/acme/zero_trust_project"),))
    assert r"acme/zero\_trust\_project" in tiles(result)[1].caption


# Home / Categories / topic page split (Nov 10): the address carries the search.

FIRST, LAST = date(2015, 1, 1), date(2026, 5, 1)


@pytest.mark.parametrize("preset", ["Past year", "Past 2 years",
                                    "Past 3 years", "Past 5 years", "Past 10 years",
                                    "All (since 2015)"])
def test_presets_round_trip_through_the_address(preset):
    from app.view import preset_range, range_from_params, range_params
    start, end = preset_range(preset, FIRST, LAST)
    params = range_params(start, end, FIRST, LAST)
    assert set(params) == {"range"}
    assert range_from_params(params, FIRST, LAST) == (preset, start, end)


def test_custom_range_round_trips_as_months():
    from app.view import CUSTOM, range_from_params, range_params
    params = range_params(date(2020, 1, 1), date(2020, 6, 1), FIRST, LAST)
    assert params == {"start": "2020-01", "end": "2020-06"}
    assert range_from_params(params, FIRST, LAST) == (CUSTOM, date(2020, 1, 1), date(2020, 6, 1))


@pytest.mark.parametrize("params", [{}, {"range": "zz"}, {"start": "2020-13", "end": "2020-06"},
                                    {"start": "2020-01"}, {"start": "2010-01", "end": "2011-01"},
                                    {"start": "2020-06", "end": "2020-01"},
                                    {"start": "2020-01", "end": "2020-03"}])
def test_malformed_address_falls_back_to_5_years(params):
    from app.view import preset_range, range_from_params
    assert range_from_params(params, FIRST, LAST) == ("Past 5 years",
                                                      *preset_range("Past 5 years", FIRST, LAST))


def test_preset_for_names_the_matching_preset():
    from app.view import CUSTOM, preset_for
    assert preset_for(date(2021, 5, 1), LAST, FIRST, LAST) == "Past 5 years"
    assert preset_for(date(2020, 1, 1), date(2020, 6, 1), FIRST, LAST) == CUSTOM


def test_topic_title():
    from app.view import topic_title
    labels = {parse_query("c++, cpp"): "C++"}
    assert topic_title("C++, CPP", labels) == "C++"               # same parsed terms
    assert topic_title("zephyr, zephyrproject", labels) == "Zephyr"
    assert topic_title("-ros", labels) == "-ros"                   # can't parse: as typed


def test_back_line():
    from app.view import back_line
    assert back_line("home", None) == [("← Home", "home", None)]
    assert back_line(None, None) == [("← Home", "home", None)]
    assert back_line("category", "Databases") == [("← Categories", "categories", None),
                                                  ("Databases", "categories", "Databases")]
    assert back_line("all", None) == [("← Categories", "categories", None),
                                      ("All topics", "categories", "all")]
    assert back_line("category", None) == [("← Categories", "categories", None)]


# Nov 10 feedback: the main chart names what it shows and its units.

def test_chart_units_name_the_start_month():
    from app.view import chart_units
    months = (date(2021, 7, 1), date(2021, 8, 1))
    assert chart_units(months[0], False) == ("Index (Jul 2021 = 100) · 3-month average share of all "
                                             "Hacker News stories and all GitHub pushes")
    assert chart_units(months[0], True) == ("Index (Jul 2021 = 100) · 3-month average share of all "
                                            "GitHub pushes")


def test_match_lists_show_the_top_10():
    from app.view import repo_list, story_list
    stories = tuple(StoryMatch(i, f"Story {i}", datetime(2020, 1, 2), 10, 0, "", f"https://h/{i}")
                    for i in range(15))
    repos = tuple(RepoMatch(f"acme/r{i}", 5, f"https://g/{i}") for i in range(15))
    assert story_list(stories).count("\n") == 9 and "Story 9" in story_list(stories)
    assert "Story 10" not in story_list(stories)
    assert repo_list(repos).count("\n") == 9 and "acme/r10" not in repo_list(repos)


# Repos that stuck (docs/specs/2026-12-11-repos-that-stuck-design.md).
from core.search import Cohort   # noqa: E402

FIVE_YEARS = replace(BASE, start=date(2021, 6, 1), end=date(2026, 5, 1),
                     cohorts=(Cohort(2020, 900, 300), Cohort(2021, 1644, 730), Cohort(2022, 1700, 646),
                              Cohort(2023, 1651, 641), Cohort(2024, 1500, 300)))
TYPICAL = {2021: 0.29, 2022: 0.24, 2023: 0.226}


@pytest.mark.parametrize("start, end, years", [
    (date(2021, 6, 1), date(2026, 5, 1), [2021, 2022, 2023, 2024, 2025]),   # Past 5 years
    (date(2015, 1, 1), date(2026, 5, 1), list(range(2016, 2026))),          # All: from 2016
    (date(2024, 6, 1), date(2025, 12, 1), [2024, 2025]),                    # ends in December
    (date(2026, 1, 1), date(2026, 6, 1), []),                               # one partial year
])
def test_stuck_years_are_the_start_years_in_the_range(start, end, years):
    from app.view import stuck_years
    assert stuck_years(replace(BASE, start=start, end=end)) == years


def test_stuck_tile_shows_the_newest_judged_year_against_the_typical_topic():
    from app.view import stuck_tile
    tile = stuck_tile(FIVE_YEARS, TYPICAL, last_judged=2023)
    assert tile.value == "39%"
    assert tile.caption == ("of new repos started in 2023 were still active a year later. "
                            "Typical topic: 23%.")
    assert [(c.year, c.status) for c in tile.columns] == [
        (2021, "ok"), (2022, "ok"), (2023, "ok"), (2024, "early"), (2025, "early")]
    assert tile.columns[0].share == pytest.approx(730 / 1644) and tile.columns[0].typical == 0.29


def test_stuck_tile_without_a_typical_topic_leaves_the_comparison_out():
    from app.view import stuck_tile
    tile = stuck_tile(FIVE_YEARS, {}, last_judged=2023)
    assert tile.caption == "of new repos started in 2023 were still active a year later."
    assert tile.columns[0].typical is None


def test_stuck_tile_marks_years_with_under_50_new_repos():
    from app.view import stuck_tile
    result = replace(FIVE_YEARS, cohorts=(Cohort(2021, 900, 300), Cohort(2022, 49, 49)))
    tile = stuck_tile(result, TYPICAL, last_judged=2023)
    assert [c.status for c in tile.columns] == ["ok", "few", "few", "early", "early"]
    assert tile.value == "33%" and "started in 2021" in tile.caption


def test_stuck_tile_says_too_early_when_no_year_in_the_range_can_be_judged():
    from app.view import stuck_tile
    tile = stuck_tile(replace(FIVE_YEARS, start=date(2024, 6, 1)), TYPICAL, last_judged=2023)
    assert tile.value == "Too early"
    assert tile.caption == ("A repo can only be judged a full year after it starts. "
                            "In this range, every start year is too recent.")
    assert tile.columns == ()


def test_stuck_tile_says_too_few_when_every_judged_year_is_small():
    from app.view import stuck_tile
    tile = stuck_tile(replace(FIVE_YEARS, cohorts=(Cohort(2021, 10, 5),)), TYPICAL, last_judged=2023)
    assert tile.value == DASH
    assert tile.caption == "Too few new repos started in this range to judge (under 50 a year)."
    assert tile.columns == ()


def test_stuck_html_draws_columns_with_hover_text_years_and_one_too_early_label():
    from app.view import stuck_html, stuck_tile
    html_text = stuck_html(stuck_tile(FIVE_YEARS, TYPICAL, last_judged=2023))
    assert html_text.count('class="bvb-stuck-col"') == 5
    # Dec 19: the on-line tags: the share on the bar, the typical beside its mark.
    assert '<span class="bvb-stuck-chip" aria-hidden="true" style="bottom:' in html_text
    assert ">44%</span>" in html_text and ">29% typical</span>" in html_text
    assert "2021</div>" in html_text and "2025</div>" in html_text
    assert html_text.count("too early</span>") == 1 and "Too early to judge" in html_text
    assert 'aria-label="2021: 44% still active a year later, typical topic 29%"' in html_text


def test_stuck_html_shortens_years_past_seven_columns_and_marks_small_years():
    from app.view import stuck_html, stuck_tile
    result = replace(FIVE_YEARS, start=date(2016, 6, 1),
                     cohorts=(Cohort(2016, 10, 5), Cohort(2017, 100, 40)))
    html_text = stuck_html(stuck_tile(result, {}, last_judged=2023))
    assert "&#x27;16</div>" in html_text and "2016</div>" not in html_text
    assert "Too few new repos to judge" in html_text


def test_stuck_legend_escapes_the_topic_name_and_skips_typical_without_it():
    from app.view import stuck_legend_html, stuck_tile
    tile = stuck_tile(FIVE_YEARS, TYPICAL, last_judged=2023)
    assert "C&lt;script&gt;" in stuck_legend_html(tile, "C<script>")
    assert "Typical topic" in stuck_legend_html(tile, "Rust")
    assert "Typical topic" not in stuck_legend_html(stuck_tile(FIVE_YEARS, {}, last_judged=2023), "Rust")


def test_help_and_our_data_explain_repos_that_stuck_and_drop_the_download():
    # Dec 11: the new tile, the switch's new place, and no CSV button.
    from app.view import about_text, our_data_text
    data, about = our_data_text(87), about_text(87)
    for text in (data, about):
        assert "Repo retention" in text and "12 to 23 months" in text
    assert "Download data (CSV)" not in data and "under the main chart" not in data
    assert "in the main chart's corner" in data


# Dec 17: the main chart shades the gap in the color of whichever side is ahead.
def test_ahead_runs_switch_at_each_crossing():
    talk = [100, 110, 105, 90, 80, 95]
    build = [100, 100, 108, 95, 85, 90]
    assert ahead_runs(talk, build) == [(0, 1, HN), (1, 4, GH), (4, 5, HN)]


def test_ahead_runs_one_side_ahead_throughout():
    assert ahead_runs([1, 2, 3], [0, 1, 2]) == [(0, 2, HN)]


def test_ahead_runs_empty_without_both_lines():
    assert ahead_runs([], [1.0, 2.0]) == [] and ahead_runs([1.0], [1.0, 2.0]) == []


def test_ahead_runs_ties_follow_the_previous_leader():
    assert ahead_runs([1, 3, 3, 1], [2, 2, 3, 2]) == [(0, 0, GH), (0, 2, HN), (2, 3, GH)]
    assert ahead_runs([5, 5], [5, 5]) == []


def test_lead_segments_split_at_the_crossing_point_not_the_month_before():
    # Review fix: a run must not start a whole month early (that painted a wedge in the
    # wrong side's color before each crossing). Talk 10→0, building 0→10 cross halfway.
    import pandas as pd
    months = [pd.Timestamp("2025-10-01"), pd.Timestamp("2025-11-01")]
    mid = months[0] + (months[1] - months[0]) * 0.5
    (x1, t1, b1, lead1), (x2, t2, b2, lead2) = lead_segments(months, [10.0, 0.0], [0.0, 10.0])
    assert lead1 == HN and x1 == [months[0], mid] and t1 == [10.0, 5.0] and b1 == [0.0, 5.0]
    assert lead2 == GH and x2 == [mid, months[1]] and t2 == [5.0, 0.0] and b2 == [5.0, 10.0]


def test_lead_segments_follow_ahead_runs_without_crossings():
    months = [1, 2, 3]
    assert lead_segments(months, [3.0, 4.0, 5.0], [1.0, 2.0, 3.0]) == [
        ([1, 2, 3], [3.0, 4.0, 5.0], [1.0, 2.0, 3.0], HN)]
    assert lead_segments(months, [5.0, 5.0, 5.0], [5.0, 5.0, 5.0]) == []


def test_growth_tiles_are_keyed_by_side_not_position():
    # Review fix: building-only topics put GitHub (GH) pushes first; its number must stay indigo.
    assert tile_key(Tile("GitHub (GH) pushes", "+5%", ""), 0) == "bvbcard-build"
    assert tile_key(Tile("Hacker News (HN) stories", "+5%", ""), 0) == "bvbcard-talk"
    assert tile_key(Tile("Active repos", "1 → 2", ""), 1) == "bvbcard-tile-1"


# Source lines (Dec 17), kept in direction A under every chart card.

def test_source_lines_name_what_each_exhibit_draws_on():
    from app.view import source_line
    both = ("Source: Hacker News (Algolia) · GitHub pushes (GH Archive) · automated repos "
            "left out · Buzz vs. Build analysis")
    assert source_line(BASE, "bvb-ex-trend") == both
    assert source_line(replace(BASE, include_automated=True), "bvb-ex-trend") == both.replace(
        "left out", "included")
    github = "Source: GitHub pushes (GH Archive) · automated repos left out · Buzz vs. Build analysis"
    for exhibit in ("bvb-ex-stick", "bvb-ex-who", "bvb-ex-projects"):
        assert source_line(BASE, exhibit) == github
    assert source_line(BASE, "bvb-ex-typical") == (
        "Source: Hacker News (Algolia) · GitHub pushes (GH Archive) · automated repos left out · "
        "typical topic: 87 everyday tech terms · Buzz vs. Build analysis")
    # A building-only page's trend chart draws GitHub alone.
    assert source_line(replace(BASE, hn_start_stories=5), "bvb-ex-trend") == github


def test_market_size_in_the_source_line_matches_the_reference_terms():
    from app.view import MARKET_TERMS
    from pipeline.build_reference import REFERENCE_TERMS
    assert MARKET_TERMS == len(REFERENCE_TERMS) == 87


# Direction A (Dec 18, docs/specs/2026-12-18-prototype-a-design.md): the side column and
# Home's finding cells. No rail, takeaways, exhibit labels, callouts or standfirst.

def test_report_only_helpers_are_gone():
    import app.view as view
    for name in ("sections", "exhibit_pairs", "rail_html", "exhibit_label_html", "takeaways_html",
                 "standfirst_html", "callout_annotation"):
        assert not hasattr(view, name), name


def test_overview_is_labeled_overview_and_escaped():
    from app.view import overview_html, overview_loading_html
    from core.overview import AI_SOURCE, Overview
    card = overview_html(Overview("Rust", "Rust is a <language>.", AI_SOURCE))
    assert ">Overview</div>" in card and "About</div>" not in card
    assert "&lt;language&gt;" in card and "<language>" not in card
    assert ">Overview</div>" in overview_loading_html()
    assert "loads after the charts" in overview_loading_html()


def side_stories(n: int):
    return tuple(StoryMatch(id=i, title=f"Story {i}", created_at=datetime(2021, 11, 3),
                            points=1500 + i, num_comments=0, url="",
                            hn_url=f"https://news.ycombinator.com/item?id={i}") for i in range(n))


def test_side_stories_show_the_top_four_with_month_points_and_link():
    from app.view import side_stories_html
    html_text = side_stories_html(side_stories(10))
    assert "Most-discussed stories" in html_text
    assert html_text.count("<li>") == 4 and "Story 3" in html_text and "Story 4" not in html_text
    assert "Nov 2021 · 1,500 points" in html_text
    assert ('<a href="https://news.ycombinator.com/item?id=0" target="_blank" rel="noopener">'
            "Story 0</a>") in html_text
    assert html_text.index("Nov 2021 · 1,500 points") < html_text.index("Story 0</a>")


def test_side_stories_escape_titles_and_close_up_when_none():
    from app.view import side_stories_html
    evil = (replace(side_stories(1)[0], title="<script>x</script>"),)
    html_text = side_stories_html(evil)
    assert "<script>" not in html_text and "&lt;script&gt;x&lt;/script&gt;" in html_text
    assert side_stories_html(()) == ""


def finding(label="Vibe coding", talk=-0.42, build=2.24,
            phrase="building grew faster than for 9 in 10 everyday tech topics"):
    from core.browse import Finding, TopicRow
    row = TopicRow(category="Agentic AI", label=label, terms=label.lower(), talk=talk, build=build,
                   talk_pct=0.5, build_pct=0.99, stories_12m=300, repos_12m=900,
                   signal="Building outpacing", best_preset="Past 2 years",
                   talk_series=tuple(range(24)), build_series=tuple(range(24, 0, -1)),
                   build_pattern="high")
    return Finding(row, phrase)


def test_finding_cell_has_name_lines_and_numbers():
    from app.view import finding_html
    html_text = finding_html(finding())
    assert '<div class="bvb-fcell-name">Vibe coding</div>' in html_text
    assert "data:image/svg+xml;base64," in html_text                 # the 24-month lines
    assert ('<span class="bvb-talk">HN stories −42%</span><span class="bvb-build">GH pushes +224%</span>'
            in html_text)
    assert "building grew faster" not in html_text                   # mockup A: numbers, no phrase
    assert "bvb-no" not in html_text                                 # no number badges


def test_finding_numbers_match_the_tiles_and_text_is_escaped():
    from app.view import finding_html
    big = finding_html(finding(label="<i>A</i>", build=12.346))
    assert "GH pushes +1,235%" in big                                    # the tile's format, not "> +999%"
    assert "<i>A</i>" not in big and "&lt;i&gt;A&lt;/i&gt;" in big


# Direction A (Dec 18): each tile shows one short note, like mockup A; the long caption
# stays as the tile's hover help.
def test_tiles_have_one_line_notes():
    hn, gh, talk = tiles(BASE, typical=1.49)
    assert hn.note == "40 → 60 stories (3-mo)"
    assert gh.note == "40 → 50 repos (3-mo)"
    assert talk.note == "Typical topic, same dates: 1.49×"
    assert tiles(BASE)[2].note == "Talk grew 1.25× as fast as building"
    assert tiles(replace(BASE, signal_to_code_now=None))[2].note == "Needs talk and building at the start"


def test_building_only_tiles_have_one_line_notes():
    from app.view import building_only_tiles
    gh, repos, stories = building_only_tiles(replace(BASE, hn_start_stories=5), -0.39)
    assert gh.note == "Typical topic, same dates: −39%"
    assert building_only_tiles(replace(BASE, hn_start_stories=5), None)[0].note == "40 → 50 repos (3-mo)"
    assert repos.note == "Pushing in the first and last 3 months"
    assert stories.note == "Too few to compare with building"


def test_stuck_tile_has_one_line_notes():
    from app.view import stuck_tile
    assert stuck_tile(FIVE_YEARS, TYPICAL, last_judged=2023).note == "Started 2023 · typical topic: 23%"
    assert stuck_tile(FIVE_YEARS, {}, last_judged=2023).note == "Started 2023, active a year later"
    early = stuck_tile(replace(FIVE_YEARS, start=date(2024, 6, 1)), TYPICAL, last_judged=2023)
    assert early.note == "Judged a year after a repo starts"
    few = stuck_tile(replace(FIVE_YEARS, cohorts=(Cohort(2021, 10, 5),)), TYPICAL, last_judged=2023)
    assert few.note == "Under 50 new repos a year"


# Direction A (Dec 18): flags leave the label for a quiet neutral tag at the foot of the tile.
def test_tile_label_is_the_plain_label_and_flags_render_as_quiet_tags():
    from app.view import flags_html, tile_label
    tile = tiles(replace(BASE, hn_start_stories=5))[0]
    assert tile.flags == ("Thin data",) and tile_label(tile) == "Hacker News (HN) stories"
    assert flags_html(tile) == '<div class="bvb-flags"><span class="bvb-flag">Thin data</span></div>'
    assert flags_html(tiles(BASE)[0]) == ""
    assert "&lt;b&gt;" in flags_html(replace(tile, flags=("<b>",)))


def test_status_panel_escapes_its_words_and_has_a_counter_and_bar():
    """Dec 19, "Ruled bar": the site's status while a search or suggestion runs."""
    from app.view import status_html
    panel = status_html("Searching <b>")
    assert 'role="status"' in panel and "Searching &lt;b&gt;" in panel
    assert 'class="bvb-status-time"' in panel and 'class="bvb-status-track"' in panel


def test_few_matches_note_names_only_the_thin_sides():
    from app.view import few_matches_note
    from core.search import MIN_REPOS, MIN_STORIES
    solid = replace(BASE, hn_start_stories=MIN_STORIES, hn_end_stories=MIN_STORIES,
                    gh_start_repos=MIN_REPOS, gh_end_repos=MIN_REPOS)
    assert few_matches_note(solid) is None
    assert few_matches_note(replace(solid, gh_end_repos=MIN_REPOS - 1)) == (
        "Few matches on GitHub. Suggested terms can widen the search.")
    assert few_matches_note(replace(solid, hn_start_stories=0, gh_start_repos=0)) == (
        "Few matches on Hacker News and GitHub. Suggested terms can widen the search.")


def test_suggestion_header_escapes_the_topic_and_counts_terms():
    from app.view import suggestion_header
    assert suggestion_header("c*", 1) == (r"**Claude suggested 1 term for *c\**.** We counted "
                                          "each one in our data. Untick any that don't fit.")
    assert "6 terms" in suggestion_header("rust", 6)


def test_an_old_category_name_maps_to_its_new_one():
    from app.view import renamed_category
    from pipeline.categories import CATEGORIES
    assert renamed_category("Robotics & Physical Operations") == "Robotics & Autonomy"
    assert "Robotics & Autonomy" in [name for name, _ in CATEGORIES]
    assert renamed_category("Databases") is None and renamed_category(None) is None


def test_our_data_explains_how_its_built():
    from app.view import our_data_text
    text = our_data_text(87)
    built = text[text.index("### How it's built"):text.index("### Privacy")]
    assert "https://github.com/nickdgow/buzz-vs-build" in built
    for part in ("Data pipeline", "Search engine", "Data quality", "Measurement",
                 "AI where it helps", "Shipping"):
        assert part in built
    assert "87 everyday tech topics" in built              # the baseline count follows the data
    assert "never from AI" in built


def test_our_data_dollar_amounts_are_not_read_as_math():
    # Streamlit reads text between two bare "$" signs as a formula.
    import re
    from app.view import our_data_text
    assert not re.search(r"(?<!\\)\$\d", our_data_text(87))
