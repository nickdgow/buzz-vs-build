"""Tests for search matching, on tiny Parquet files written per test."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import duckdb
import pytest

from core.query import parse_query
from core.search import (check_range, gh_matches, gh_monthly_matches, hn_matches,
                         hn_monthly_matches, open_data, search, term_counts,
                         term_history, topic_counts)
from pipeline.build_gh_names import build_names
from pipeline.hn_combine import CLEAN_TITLE

DEC, JAN, FEB, MAR = date(2019, 12, 1), date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)
APR, MAY, JUN, JUL, AUG = (date(2020, m, 1) for m in range(4, 9))

STORY_SCHEMA = ("id BIGINT, title VARCHAR, author VARCHAR, created_at TIMESTAMP, url VARCHAR, "
                "points INTEGER, num_comments INTEGER, month DATE")
REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
HN_TOTALS_SCHEMA = "month DATE, stories BIGINT"
GH_TOTALS_SCHEMA = "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT"


@pytest.fixture
def make_data(tmp_path, write_parquet):
    """Write stories, repo-months, and totals to tmp_path, build the name file, and open it."""

    def _make(stories=(), repo_months=(), hn_totals=(), gh_totals=()):
        write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, [
            (i, s[0], "pg", datetime(s[1].year, s[1].month, 1) + timedelta(seconds=i), "",
             s[2] if len(s) > 2 else 1, 0, s[1])
            for i, s in enumerate(stories)],
            select=f"*, {CLEAN_TITLE} AS title_lc", build_id="hn-test")
        write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
            (repo_id, name, m, pushes, 0, 2) for repo_id, name, m, pushes in repo_months])
        write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA, list(hn_totals),
                      build_id="hn-test")
        write_parquet(tmp_path / "gh_totals.parquet", GH_TOTALS_SCHEMA,
                      [(m, pushes, 0, 0) for m, pushes in gh_totals])
        build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                    tmp_path / "gh_name_month.parquet")
        return open_data(tmp_path)

    return _make


def test_hn_counts_matching_stories_per_month(make_data):
    con = make_data(stories=[("ROS 2 released", JAN), ("Across the board", JAN),
                             ("Show HN: ros tools", FEB), ("ros news", FEB)])
    assert hn_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 1, FEB: 2}


def test_hn_ignores_months_outside_the_range(make_data):
    con = make_data(stories=[("ros", DEC), ("ros", JAN), ("ros", MAR)])
    assert hn_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 1}


def test_hn_excluded_term_removes_matches(make_data):
    con = make_data(stories=[("ROS and Minecraft", JAN), ("ros tips", JAN)])
    assert hn_monthly_matches(con, parse_query("ros"), JAN, JAN) == {JAN: 2}
    assert hn_monthly_matches(con, parse_query("ros, -minecraft"), JAN, JAN) == {JAN: 1}


def test_hn_non_breaking_and_double_spaces_still_match_phrases(make_data):
    con = make_data(stories=[("Digital Twin for factories", JAN), ("Digital  Twin", JAN)])
    assert hn_monthly_matches(con, parse_query("digital twin"), JAN, JAN) == {JAN: 2}


def test_hn_hostile_text_is_just_text(make_data):
    con = make_data(stories=[("ros", JAN)])
    hostile = parse_query("robert'); drop table hn_stories;")
    assert hn_monthly_matches(con, hostile, JAN, JAN) == {}
    assert hn_monthly_matches(con, parse_query("ros"), JAN, JAN) == {JAN: 1}


def test_gh_sums_pushes_of_matching_repos_per_month(make_data):
    con = make_data(repo_months=[
        (1, "ros-planning/navigation2", JAN, 10),   # owner matches
        (1, "ros-planning/navigation2", FEB, 20),
        (2, "acme/ROS_Tutorials", JAN, 5),         # mixed case
        (3, "acme/across", JAN, 100),              # not a whole word
    ])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 15, FEB: 20}


def test_gh_renamed_repo_counts_only_in_months_its_name_matched(make_data):
    con = make_data(repo_months=[(4, "acme/ros-demo", JAN, 7), (4, "acme/website", FEB, 50)])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 7}


def test_gh_excluded_term_removes_matches(make_data):
    con = make_data(repo_months=[(5, "acme/ros-minecraft-mod", JAN, 3),
                                 (2, "acme/ros_tutorials", JAN, 5)])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, JAN) == {JAN: 8}
    assert gh_monthly_matches(con, parse_query("ros, -minecraft"), JAN, JAN) == {JAN: 5}


def test_gh_ignores_months_outside_the_range(make_data):
    con = make_data(repo_months=[(6, "acme/ros", DEC, 1000), (6, "acme/ros", JAN, 1),
                                 (6, "acme/ros", MAR, 9)])
    assert gh_monthly_matches(con, parse_query("ros"), JAN, FEB) == {JAN: 1}


def all_rows_reference(repo_month, query, start, end) -> dict:
    """The slow, obvious way: match every row against its own name that month."""
    sql = ("SELECT month, sum(pushes) FROM read_parquet(?) WHERE month BETWEEN ? AND ? "
           "AND regexp_matches(lower(repo_name), ?)")
    params = [str(repo_month), start, end, query.include_pattern]
    if query.exclude_pattern is not None:
        sql += " AND NOT regexp_matches(lower(repo_name), ?)"
        params.append(query.exclude_pattern)
    return dict(duckdb.execute(sql + " GROUP BY month", params).fetchall())


def test_gh_name_file_search_equals_all_rows_search(tmp_path, make_data):
    # Sync guard: the fast path must give exactly the slow path's answer.
    con = make_data(repo_months=[
        (1, "ros-planning/navigation2", JAN, 10), (1, "ros-planning/navigation2", FEB, 20),
        (1, "ros-planning/navigation2", MAR, 30),
        (2, "acme/ROS_Tutorials", JAN, 5), (3, "acme/across", JAN, 100),
        (4, "acme/ros-demo", JAN, 7), (4, "acme/website", FEB, 50), (4, "acme/ros-demo", MAR, 2),
        (5, "acme/ros-minecraft-mod", FEB, 3), (6, "acme/ros", DEC, 1000),
    ])
    repo_month = tmp_path / "gh_repo_month.parquet"
    for text in ["ros", "ros, -minecraft", "website", "navigation2, tutorials", "nothing here"]:
        q = parse_query(text)
        assert gh_monthly_matches(con, q, JAN, MAR) == all_rows_reference(repo_month, q, JAN, MAR), text
    assert all_rows_reference(repo_month, parse_query("ros"), JAN, MAR)   # not trivially empty


def test_open_data_exposes_totals(make_data):
    con = make_data(hn_totals=[(JAN, 100)], gh_totals=[(JAN, 1000)])
    assert con.execute("SELECT stories FROM hn_totals").fetchall() == [(100,)]
    assert con.execute("SELECT pushes FROM gh_totals").fetchall() == [(1000,)]


@pytest.mark.parametrize("start, end, message", [
    (date(2014, 12, 1), date(2015, 6, 1), "January 2015"),
    (date(2026, 1, 1), date(2026, 6, 1), "May 2026"),
    (date(2020, 3, 1), date(2020, 7, 1), "at least 6 months"),
    (date(2020, 8, 1), date(2020, 3, 1), "at least 6 months"),
    (date(2020, 3, 15), date(2020, 8, 1), "first day of a month"),
])
def test_check_range_rejects(start, end, message):
    with pytest.raises(ValueError, match=message):
        check_range(start, end)


def test_check_range_accepts_the_full_window_and_six_months():
    check_range(date(2015, 1, 1), date(2026, 5, 1))
    check_range(date(2020, 3, 1), date(2020, 8, 1))


def ros_stories(counts: dict) -> list:
    """(title, month) pairs: `n` stories titled "ros" in each month."""
    return [("ros", m) for m, n in counts.items() for _ in range(n)]


REPOS = 40   # enough repos that the code rules (thin, concentrated) don't fire by accident


def ros_pushes(counts: dict, repos: int = REPOS) -> list:
    """`repos` matching repos, each with the given pushes per month."""
    return [(i, f"acme/ros-{i}", m, n) for i in range(1, repos + 1) for m, n in counts.items()]


def flat_totals(months, n) -> list:
    return [(m, n) for m in months]


ALL_2020 = [JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG]


def test_search_metrics_match_hand_calculation(make_data):
    # HN share: 1,2,3,3,3,6,6,6 % (totals 1000). GitHub share: 1,1,1,1.5,1.5,1.5,1.5,1.5 %
    # (totals 1000). The range starts in March, so March's average uses Jan–Mar.
    con = make_data(
        stories=ros_stories({JAN: 10, FEB: 20, MAR: 30, APR: 30, MAY: 30, JUN: 60, JUL: 60,
                             AUG: 60}),
        repo_months=ros_pushes({JAN: 10, FEB: 10, MAR: 10, APR: 15, MAY: 15, JUN: 15,
                                JUL: 15, AUG: 15}),
        hn_totals=flat_totals(ALL_2020, 1000), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    result = search("ros", MAR, AUG, con)

    assert [r.month for r in result.months] == [MAR, APR, MAY, JUN, JUL, AUG]
    mar, apr, aug = result.months[0], result.months[1], result.months[-1]
    assert (mar.hn_stories, mar.gh_pushes) == (30, 10 * REPOS)
    assert (mar.hn_share, mar.gh_share) == pytest.approx((0.03, 0.01))
    assert (mar.hn_avg, mar.gh_avg) == pytest.approx((0.02, 0.01))      # (1+2+3)/3 %, 1 %
    assert (mar.hn_index, mar.gh_index, mar.signal_to_code) == pytest.approx((100, 100, 1))
    assert apr.hn_index == pytest.approx(133.3333, rel=1e-4)            # (2+3+3)/3 ÷ 2
    assert apr.gh_index == pytest.approx(116.6667, rel=1e-4)            # (1+1+1.5)/3 ÷ 1
    assert apr.signal_to_code == pytest.approx(1.142857, rel=1e-4)
    assert (aug.hn_index, aug.gh_index, aug.signal_to_code) == pytest.approx((300, 150, 2))
    assert (result.hn_growth, result.gh_growth) == pytest.approx((2.0, 0.5))
    assert result.signal_to_code_now == pytest.approx(2.0)
    assert result.notes == ()


def test_months_without_matches_are_zero_rows(make_data):
    con = make_data(stories=ros_stories({MAR: 2, AUG: 2}),
                    repo_months=ros_pushes({MAR: 5, AUG: 5}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    rows = search("ros", MAR, AUG, con).months
    assert [(r.hn_stories, r.gh_pushes) for r in rows] == [
        (2, 5 * REPOS), (0, 0), (0, 0), (0, 0), (0, 0), (2, 5 * REPOS)]
    assert rows[1].hn_share == 0.0


def test_range_starting_jan_2015_averages_only_available_months(make_data):
    d = [date(2014, 12, 1)] + [date(2015, m, 1) for m in range(1, 7)]
    con = make_data(stories=ros_stories({d[0]: 9, d[1]: 1, d[2]: 3}),   # Dec 2014 must be ignored
                    repo_months=ros_pushes({m: 10 for m in d[1:]}),
                    hn_totals=flat_totals(d, 100), gh_totals=flat_totals(d[1:], 1000 * REPOS))
    rows = search("ros", d[1], d[6], con).months
    assert rows[0].hn_avg == pytest.approx(0.01)       # Jan alone, not Dec + Jan
    assert rows[1].hn_avg == pytest.approx(0.02)       # (1 + 3) / 2 %
    assert rows[1].hn_index == pytest.approx(200)


def test_empty_start_gives_none_with_a_note(make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({MAY: 5, JUN: 5, JUL: 5, AUG: 5}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    result = search("ros", MAR, AUG, con)
    assert result.gh_growth is None and result.signal_to_code_now is None
    assert all(r.gh_index is None and r.signal_to_code is None for r in result.months)
    assert result.hn_growth == pytest.approx(0.0)
    assert result.notes == ("No GitHub matches at the start of the range. Try a later start month.",)


def test_code_vanishing_at_the_end_gives_no_signal_with_a_note(make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({JAN: 5, FEB: 5, MAR: 5, APR: 5, MAY: 5}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    result = search("ros", MAR, AUG, con)
    assert result.gh_growth == pytest.approx(-1.0)
    assert result.months[-1].gh_index == pytest.approx(0.0)
    assert result.signal_to_code_now is None
    assert result.notes == (
        "No GitHub matches at the end of the range, so talk and code can't be compared.",)


def test_search_rejects_bad_input_before_reading_data(make_data):
    con = make_data()
    with pytest.raises(ValueError, match="at least one topic"):
        search("", MAR, AUG, con)
    with pytest.raises(ValueError, match="at least 6 months"):
        search("ros", MAR, MAY, con)


def test_no_matches_anywhere_says_so_instead_of_suggesting_a_later_start(make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({m: 5 for m in ALL_2020}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    result = search("kubernetse zzqx", MAR, AUG, con)
    assert result.notes == ("No Hacker News stories match this search in the selected months.",
                            "No GitHub repos match this search in the selected months.")


def test_hn_empty_start_suggests_a_later_start(make_data):
    con = make_data(stories=ros_stories({MAY: 2, JUN: 2, JUL: 2, AUG: 2}),
                    repo_months=ros_pushes({m: 5 for m in ALL_2020}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    result = search("ros", MAR, AUG, con)
    assert result.hn_growth is None
    assert result.notes == (
        "No Hacker News matches at the start of the range. Try a later start month.",)


def test_tiles_report_the_counts_behind_the_start_and_end_averages(make_data):
    # So the app can say "+200% (60 → 180 stories)". The start window includes
    # the 2 months before the range, which aren't in result.months.
    con = make_data(
        stories=ros_stories({JAN: 10, FEB: 20, MAR: 30, APR: 30, MAY: 30, JUN: 60, JUL: 60,
                             AUG: 60}),
        repo_months=ros_pushes({JAN: 10, FEB: 10, MAR: 10, APR: 15, MAY: 15, JUN: 15,
                                JUL: 15, AUG: 15}),
        hn_totals=flat_totals(ALL_2020, 1000), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    r = search("ros", MAR, AUG, con)
    assert (r.hn_start_stories, r.hn_end_stories) == (60, 180)
    assert (r.gh_start_pushes, r.gh_end_pushes) == (30 * REPOS, 45 * REPOS)


def test_start_window_counts_never_reach_before_jan_2015(make_data):
    d = [date(2014, 12, 1)] + [date(2015, m, 1) for m in range(1, 7)]
    con = make_data(stories=ros_stories({d[0]: 9, d[1]: 1, d[2]: 3}),
                    repo_months=ros_pushes({m: 10 for m in d[1:]}),
                    hn_totals=flat_totals(d, 100), gh_totals=flat_totals(d[1:], 1000 * REPOS))
    assert search("ros", d[1], d[6], con).hn_start_stories == 1


ROUGH_TALK = ("Talk growth is rough: it rests on fewer than 30 Hacker News stories at the "
              "start or end of the range. Try a wider range or more terms.")


def test_thin_story_counts_label_talk_growth_rough(make_data):
    con = make_data(stories=ros_stories({m: 2 for m in ALL_2020}),        # 6 per window
                    repo_months=ros_pushes({m: 5 for m in ALL_2020}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    result = search("ros", MAR, AUG, con)
    assert result.hn_growth == pytest.approx(0.0)                          # still shown
    assert result.notes == (ROUGH_TALK,)


def test_thirty_stories_in_each_window_is_not_rough(make_data):
    con = make_data(stories=ros_stories({m: 10 for m in ALL_2020}),       # 30 per window
                    repo_months=ros_pushes({m: 5 for m in ALL_2020}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    assert search("ros", MAR, AUG, con).notes == ()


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


def test_gh_files_from_different_builds_are_refused(tmp_path, make_data):
    make_data(repo_months=[(1, "acme/ros", JAN, 1)])
    old_names = (tmp_path / "gh_repo_names.parquet").read_bytes()
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")                  # a newer build
    (tmp_path / "gh_repo_names.parquet").write_bytes(old_names)      # pair it with an old file
    with pytest.raises(RuntimeError, match="python -m pipeline.build_gh_names"):
        open_data(tmp_path)


def test_files_swapped_after_opening_are_refused_on_next_search(tmp_path, make_data):
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({m: 5 for m in ALL_2020}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    search("ros", MAR, AUG, con)                                     # works before the swap
    old_names = (tmp_path / "gh_repo_names.parquet").read_bytes()
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    (tmp_path / "gh_repo_names.parquet").write_bytes(old_names)
    with pytest.raises(RuntimeError, match="different builds"):
        search("ros", MAR, AUG, con)


def test_hn_files_without_build_ids_are_refused(tmp_path, make_data, write_parquet):
    make_data(hn_totals=[(JAN, 100)])
    write_parquet(tmp_path / "hn_totals.parquet", HN_TOTALS_SCHEMA, [(JAN, 100)])  # no build ID
    with pytest.raises(RuntimeError, match="python -m pipeline.hn_combine"):
        open_data(tmp_path)


def test_files_swapped_during_a_search_are_refused(tmp_path, make_data, monkeypatch):
    # A copy that finishes while a search is reading must not yield mixed numbers.
    import core.search
    con = make_data(stories=ros_stories({m: 20 for m in ALL_2020}),
                    repo_months=ros_pushes({m: 5 for m in ALL_2020}),
                    hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 1000 * REPOS))
    real_gh = core.search.gh_matches

    def gh_then_swap(*args):
        result = real_gh(*args)
        old_names = (tmp_path / "gh_repo_names.parquet").read_bytes()
        build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                    tmp_path / "gh_name_month.parquet")
        (tmp_path / "gh_repo_names.parquet").write_bytes(old_names)
        return result

    monkeypatch.setattr(core.search, "gh_matches", gh_then_swap)
    with pytest.raises(RuntimeError, match="different builds"):
        search("ros", MAR, AUG, con)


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


def test_term_counts_stories_and_repos_in_range_per_term(make_data):
    con = make_data(
        stories=[("ros news", MAR), ("slam and ros", APR), ("ros", JAN)],      # JAN out of range
        repo_months=[(1, "acme/ros-tools", MAR, 5), (2, "acme/slam", APR, 5),
                     (3, "acme/ros-old", JAN, 5),                            # out of range
                     (999, "acme/ros-bot", MAR, 4000)])                      # automated
    assert term_counts(con, ["ros", "slam", "zzz"], MAR, AUG) == {
        "ros": (2, 1), "slam": (1, 1), "zzz": (0, 0)}


def test_topic_counts_matches_the_whole_query(make_data):
    con = make_data(
        stories=[("ros news", MAR), ("slam and ros", APR), ("ros tools", APR), ("ros", JAN)],
        repo_months=[(1, "acme/ros-tools", MAR, 5), (2, "acme/ros-nav", APR, 5),
                     (2, "acme/ros-nav", MAY, 5),                            # one repo, two months
                     (3, "acme/ros-old", JAN, 5),                            # out of range
                     (999, "acme/ros-bot", MAR, 4000)])                      # automated
    assert topic_counts(con, "ros", MAR, AUG) == (3, 2)
    assert topic_counts(con, "ros, -tools", MAR, AUG) == (2, 1)
    assert topic_counts(con, "zzz", MAR, AUG) == (0, 0)


def test_term_counts_with_no_terms_is_empty(make_data):
    assert term_counts(make_data(), [], MAR, AUG) == {}



def test_term_history_gives_the_first_sustained_month_per_side(make_data):
    con = make_data(
        stories=[("tinyml", date(2008, 2, 1))] + [("tinyml news", m) for m in ALL_2020[:6]],
        repo_months=[(1, "acme/tinyml", m, 5) for m in ALL_2020[2:]])         # Mar–Aug
    assert term_history(con, ["tinyml", "zzz"]) == {"tinyml": (JAN, MAR), "zzz": (None, None)}


def test_term_history_with_no_terms_is_empty(make_data):
    assert term_history(make_data(), []) == {}


def test_monthly_totals_subtract_excluded_even_with_automated_included(make_data):
    from core.search import monthly_totals
    con = make_data(repo_months=[(1, "renovate-bot/deps", JAN, 30), (2, "acme/ros", JAN, 5)],
                    gh_totals=[(JAN, 1000)])
    _, without = monthly_totals(con, JAN, JAN)
    _, with_automated = monthly_totals(con, JAN, JAN, include_automated=True)
    assert without == {JAN: 970}
    assert with_automated == {JAN: 970}


def test_include_automated_never_brings_excluded_repos_back(make_data):
    con = make_data(repo_months=[(1, "renovate-bot/ros-deps", JAN, 30), (2, "acme/ros", JAN, 5)],
                    gh_totals=[(JAN, 1000)])
    for include in (False, True):
        gh = gh_matches(con, parse_query("ros"), JAN, JAN, JAN, include_automated=include)
        assert gh.monthly == {JAN: 5}, include


# Repos per month (result page redesign, Nov 6): distinct repos with pushes in
# each month's trailing 3-month window, the same measure as the tiles' counts.
REPO_WINDOW_ROWS = [(1, "acme/ros-a", MAR, 5), (2, "acme/ros-b", MAY, 5),
                    (3, "acme/ros-c", JAN, 5)]          # Jan sits in the lookback only


def test_gh_repos_per_month_counts_the_trailing_three_months(make_data):
    con = make_data(repo_months=REPO_WINDOW_ROWS, gh_totals=[(m, 1000) for m in (JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG)])
    result = search("ros", MAR, AUG, con)
    assert [m.gh_repos for m in result.months] == [2, 1, 2, 1, 1, 0]


def test_gh_repos_first_and_last_match_the_tile_counts(make_data):
    con = make_data(repo_months=REPO_WINDOW_ROWS, gh_totals=[(m, 1000) for m in (JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG)])
    result = search("ros", MAR, AUG, con)
    assert result.months[0].gh_repos == result.gh_start_repos
    assert result.months[-1].gh_repos == result.gh_end_repos


def test_gh_range_repos_counts_distinct_repos_with_pushes(make_data):
    con = make_data(repo_months=REPO_WINDOW_ROWS + [(1, "acme/ros-a", APR, 5)],
                    gh_totals=[(m, 1000) for m in (JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG)])
    assert search("ros", MAR, AUG, con).gh_range_repos == 2     # repo 3 pushed only before MAR


def test_gh_repos_follow_the_automated_toggle(make_data):
    rows = REPO_WINDOW_ROWS + [(4, "acme/ros-bot", MAR, 700)]   # 350 per contributor: automated
    totals = [(m, 100000) for m in (JAN, FEB, MAR, APR, MAY, JUN, JUL, AUG)]
    con = make_data(repo_months=rows, gh_totals=totals)
    assert search("ros", MAR, AUG, con).months[0].gh_repos == 2
    assert search("ros", MAR, AUG, con, include_automated=True).months[0].gh_repos == 3
    assert search("ros", MAR, AUG, con, include_automated=True).gh_range_repos == 3


# Repos that stuck (docs/specs/2026-12-11-repos-that-stuck-design.md).
def test_search_counts_new_and_kept_repos_per_start_year_whatever_the_range(make_data):
    from core.search import Cohort
    y17, y18, y19 = date(2017, 5, 1), date(2018, 5, 1), date(2019, 3, 1)
    con = make_data(
        stories=ros_stories({m: 20 for m in ALL_2020}),
        repo_months=ros_pushes({m: 10 for m in ALL_2020})           # 40 repos starting Jan 2020
        + [(101, "acme/ros-kept", y17, 1), (101, "acme/ros-kept", y18, 1),   # 2017: kept
           (102, "acme/ros-gone", y17, 1),                                  # 2017: gone
           (103, "acme/ros-new", y19, 1),
           (104, "acme/website", y17, 1), (104, "acme/website", y18, 1),   # no match
           (105, "acme/ros-minecraft", y17, 1)],                            # excluded term
        hn_totals=flat_totals(ALL_2020, 100), gh_totals=flat_totals(ALL_2020, 10_000))
    result = search("ros, -minecraft", MAR, AUG, con)
    assert result.cohorts == (Cohort(2017, 2, 1), Cohort(2019, 1, 0), Cohort(2020, REPOS, 0))


def test_cohorts_always_leave_out_automated_repos(make_data):
    for include in (False, True):
        result = search("ros", MAR, AUG, bot_data(make_data), include_automated=include)
        assert [(c.year, c.new_repos) for c in result.cohorts] == [(2020, REPOS)]


@pytest.mark.parametrize("last, year", [(date(2026, 5, 1), 2023), (date(2025, 11, 1), 2023),
                                        (date(2025, 10, 1), 2022), (date(2024, 12, 1), 2022)])
def test_last_judged_year_needs_a_december_start_plus_23_months(last, year):
    from core.search import last_judged_year
    assert last_judged_year(last) == year
