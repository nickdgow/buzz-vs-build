"""Tests for the two search-ready GitHub files built from the index."""

from __future__ import annotations

from datetime import date

import duckdb

from pipeline.build_gh_names import build_names

REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
JAN, FEB, MAR = date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)
ROWS = [
    (1, "acme/ROS-demo", JAN, 7, 0, 2),
    (1, "acme/ROS-demo", FEB, 3, 0, 2),   # same name again
    (1, "acme/website", MAR, 50, 0, 2),   # renamed
    (2, "acme/x", JAN, 1, 0, 2),
]


def build(tmp_path, write_parquet):
    repo_month = tmp_path / "gh_repo_month.parquet"
    write_parquet(repo_month, REPO_MONTH_SCHEMA, ROWS)
    names, name_month = tmp_path / "gh_repo_names.parquet", tmp_path / "gh_name_month.parquet"
    return build_names(repo_month, names, name_month), repo_month, names, name_month


def build_id_of(path) -> str:
    return duckdb.execute("SELECT decode(value) FROM parquet_kv_metadata(?) "
                          "WHERE decode(key) = 'build_id'", [str(path)]).fetchone()[0]


def test_name_file_has_one_row_per_repo_and_name_with_a_lowercase_copy(tmp_path, write_parquet):
    _, _, names, _ = build(tmp_path, write_parquet)
    rows = duckdb.execute("SELECT repo_id, repo_name, name_lc FROM read_parquet(?) ORDER BY ALL",
                          [str(names)]).fetchall()
    assert rows == [(1, "acme/ROS-demo", "acme/ros-demo"), (1, "acme/website", "acme/website"),
                    (2, "acme/x", "acme/x")]


def test_name_ids_link_pushes_back_to_their_repo_and_name(tmp_path, write_parquet):
    _, _, names, name_month = build(tmp_path, write_parquet)
    rows = duckdb.execute(
        "SELECT m.repo_id, n.repo_name, m.month, m.pushes FROM read_parquet(?) m "
        "JOIN read_parquet(?) n USING (name_id) ORDER BY ALL",
        [str(name_month), str(names)]).fetchall()
    assert rows == [(1, "acme/ROS-demo", JAN, 7), (1, "acme/ROS-demo", FEB, 3),
                    (1, "acme/website", MAR, 50), (2, "acme/x", JAN, 1)]


def test_all_three_files_share_a_new_build_id_each_build(tmp_path, write_parquet):
    first, repo_month, names, name_month = build(tmp_path, write_parquet)
    automated_month = tmp_path / "gh_automated_month.parquet"
    assert build_id_of(names) == build_id_of(name_month) == build_id_of(automated_month) == first
    second = build_names(repo_month, names, name_month)
    assert second != first
    assert build_id_of(names) == build_id_of(name_month) == build_id_of(automated_month) == second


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


EXCLUDED_ROWS = [
    (10, "renovate-bot/x", JAN, 40, 0, 2),        # hand-listed bot account
    (10, "renovate-bot/x", FEB, 60, 0, 2),
    (11, "Renovate-Bot/y", FEB, 5, 0, 2),          # owner match ignores case
    (12, "nautobot/nautobot", JAN, 9, 0, 2),       # a real product with "bot" in it
    (13, "acme/tool", JAN, 3, 0, 2),
    (14, "renovate-bot/fast", MAR, 900, 0, 1),     # excluded and automated: counted once
]


def build_excluded(tmp_path, write_parquet, rows=EXCLUDED_ROWS):
    repo_month = tmp_path / "gh_repo_month.parquet"
    write_parquet(repo_month, REPO_MONTH_SCHEMA, rows)
    names, name_month = tmp_path / "gh_repo_names.parquet", tmp_path / "gh_name_month.parquet"
    build_names(repo_month, names, name_month)
    return names, name_month, tmp_path / "gh_automated_month.parquet"


def test_excluded_owner_repos_leave_the_search_files(tmp_path, write_parquet):
    names, name_month, _ = build_excluded(tmp_path, write_parquet)
    kept = duckdb.execute("SELECT repo_name FROM read_parquet(?) ORDER BY ALL",
                          [str(names)]).fetchall()
    assert kept == [("acme/tool",), ("nautobot/nautobot",)]
    repo_ids = duckdb.execute("SELECT DISTINCT repo_id FROM read_parquet(?) ORDER BY ALL",
                              [str(name_month)]).fetchall()
    assert repo_ids == [(12,), (13,)]


def test_excluded_pushes_are_recorded_per_month(tmp_path, write_parquet):
    _, _, automated_month = build_excluded(tmp_path, write_parquet)
    rows = duckdb.execute("SELECT month, pushes, excluded FROM read_parquet(?) ORDER BY month",
                          [str(automated_month)]).fetchall()
    assert rows == [(JAN, 0, 40), (FEB, 0, 65), (MAR, 0, 900)]


def test_nautobot_stays(tmp_path, write_parquet):
    names, _, _ = build_excluded(tmp_path, write_parquet)
    found = duckdb.execute("SELECT count(*) FROM read_parquet(?) WHERE name_lc LIKE 'nautobot/%'",
                           [str(names)]).fetchone()
    assert found == (1,)


def test_farm_rule_excludes_an_owner_with_5000_one_month_repos(tmp_path):
    # farm: 5,000 repos with pushes in one month each. busy: 5,000 repos active
    # for two months each. small: 4,999 one-month repos, under the size bar.
    repo_month = tmp_path / "gh_repo_month.parquet"
    duckdb.execute(f"""
        COPY (
            SELECT i AS repo_id, 'farm/r' || i AS repo_name, DATE '2020-01-01' AS month,
                   1::BIGINT AS pushes, 0::BIGINT AS prs, 2::BIGINT AS contributors
            FROM range(5000) t(i)
            UNION ALL
            SELECT 10000 + i, 'busy/r' || i, m, 1, 0, 2
            FROM range(5000) t(i), (VALUES (DATE '2020-01-01'), (DATE '2020-02-01')) v(m)
            UNION ALL
            SELECT 20000 + i, 'small/r' || i, DATE '2020-01-01', 1, 0, 2 FROM range(4999) t(i)
        ) TO '{repo_month}' (FORMAT parquet)
    """)
    names = tmp_path / "gh_repo_names.parquet"
    build_names(repo_month, names, tmp_path / "gh_name_month.parquet")
    owners = duckdb.execute(
        "SELECT split_part(name_lc, '/', 1) AS owner, count(*) FROM read_parquet(?) "
        "GROUP BY owner ORDER BY owner", [str(names)]).fetchall()
    assert owners == [("busy", 5000), ("small", 4999)]
    excluded = duckdb.execute("SELECT sum(excluded) FROM read_parquet(?)",
                              [str(tmp_path / "gh_automated_month.parquet")]).fetchone()
    assert excluded == (5000,)


def test_excluded_owner_list_has_the_hand_checked_accounts():
    from pipeline.excluded_owners import EXCLUDED_OWNERS, FARM_MAX_MONTHS, FARM_MIN_REPOS
    assert len(EXCLUDED_OWNERS) == 19
    assert {"redhat-appstudio-qe", "renovate-bot", "angular-robot"} <= set(EXCLUDED_OWNERS)
    # Real products stay: dependabot is GitHub's team building Dependabot (its bot,
    # dependabot[bot], is already dropped by the index's "[bot]" filter). Nov 6.
    assert not {"nautobot", "turbot", "dependabot"} & set(EXCLUDED_OWNERS)
    assert all(owner == owner.lower() for owner in EXCLUDED_OWNERS)
    assert (FARM_MIN_REPOS, FARM_MAX_MONTHS) == (5000, 1)


# Repos that stuck (docs/specs/2026-12-11-repos-that-stuck-design.md): the cohort file.
def cohort_rows(tmp_path, write_parquet, rows):
    """Build all four files from repo-month rows; return the cohort file's rows."""
    repo_month = tmp_path / "gh_repo_month.parquet"
    write_parquet(repo_month, REPO_MONTH_SCHEMA, [(r, n, m, p, 0, 2) for r, n, m, p in rows])
    build_names(repo_month, tmp_path / "gh_repo_names.parquet", tmp_path / "gh_name_month.parquet")
    return duckdb.execute("SELECT repo_id, first_month, kept FROM read_parquet(?) ORDER BY ALL",
                          [str(tmp_path / "gh_repo_cohorts.parquet")]).fetchall()


def test_a_repo_starts_in_its_first_month_and_is_kept_if_it_pushes_12_to_23_months_later(
        tmp_path, write_parquet):
    start = date(2020, 3, 1)
    assert cohort_rows(tmp_path, write_parquet, [
        (1, "acme/kept", start, 5), (1, "acme/kept", date(2021, 3, 1), 1),        # month 12
        (2, "acme/late", start, 5), (2, "acme/late", date(2022, 2, 1), 1),        # month 23
        (3, "acme/early", start, 5), (3, "acme/early", date(2021, 2, 1), 1),      # month 11
        (4, "acme/gone", start, 5), (4, "acme/gone", date(2022, 3, 1), 1),        # month 24
    ]) == [(1, start, True), (2, start, True), (3, start, False), (4, start, False)]


def test_renamed_repos_count_once_and_zero_push_months_dont_count(tmp_path, write_parquet):
    assert cohort_rows(tmp_path, write_parquet, [
        (1, "acme/old", date(2020, 1, 1), 0),            # no pushes: not a start
        (1, "acme/old", date(2020, 2, 1), 3),
        (1, "acme/new", date(2021, 4, 1), 2),            # renamed, still active
    ]) == [(1, date(2020, 2, 1), True)]


def test_repos_first_active_before_2016_and_months_after_the_data_end_are_left_out(
        tmp_path, write_parquet):
    assert cohort_rows(tmp_path, write_parquet, [
        (1, "acme/veteran", date(2015, 12, 1), 1), (1, "acme/veteran", date(2016, 6, 1), 1),
        (2, "acme/new", date(2025, 6, 1), 1), (2, "acme/new", date(2026, 6, 1), 1),  # after May 2026
        (3, "acme/future", date(2026, 7, 1), 1),
    ]) == [(2, date(2025, 6, 1), False)]


def test_cohort_file_shares_the_build_id_and_can_be_rebuilt_alone(tmp_path, write_parquet):
    from pipeline.build_gh_names import build_cohorts
    first, _, _, name_month = build(tmp_path, write_parquet)
    cohorts = tmp_path / "gh_repo_cohorts.parquet"
    assert build_id_of(cohorts) == first
    cohorts.unlink()
    build_cohorts(name_month, cohorts)            # no build ID given: the name file's
    assert build_id_of(cohorts) == first
