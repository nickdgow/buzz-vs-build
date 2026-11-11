"""Tests for the category list, the category momentum build, and its loader."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime
from pathlib import Path

import pytest

from core.browse import Browse, TopicRow, featured, load_browse, table
from core.metrics import month_range
from core.momentum import Cuts
from core.search import open_data
from pipeline import build_categories as bc
from pipeline.build_gh_names import build_names
from pipeline.categories import CATEGORIES
from pipeline.hn_combine import CLEAN_TITLE

END = date(2020, 6, 1)
MONTHS = month_range(date(2018, 5, 1), END)        # the 24-month window plus its lookback
STORY_SCHEMA = ("id BIGINT, title VARCHAR, author VARCHAR, created_at TIMESTAMP, url VARCHAR, "
                "points INTEGER, num_comments INTEGER, month DATE")
REPO_MONTH_SCHEMA = ("repo_id BIGINT, repo_name VARCHAR, month DATE, pushes BIGINT, "
                     "prs BIGINT, contributors BIGINT")
NAMES = ["Chips & Accelerators", "Industrial & IoT", "Robotics & Physical Operations",
         "Cloud & Infrastructure", "Databases", "Data & Analytics", "APIs & Integration",
         "AI & Machine Learning", "Languages & Runtimes", "App Frameworks",
         "Developer Tools & DevOps", "Security & Identity", "Blockchain & Digital Assets"]


def ros_stories(i: int) -> int:
    """ROS talk grows each month; SLAM stays flat at 40."""
    return 40 + 2 * i


def write_sample(folder, write_parquet, hn_build="hn-test") -> None:
    """Two years of ROS and SLAM stories and 35 repos each, in folder."""
    stories, n = [], 0
    for i, m in enumerate(MONTHS):
        for title, count in (("ros news", ros_stories(i)), ("slam paper", 40)):
            for _ in range(count):
                stories.append((n, title, "pg", datetime(m.year, m.month, 2), "", 10, 0, m))
                n += 1
    write_parquet(folder / "hn_stories.parquet", STORY_SCHEMA, stories,
                  select=f"*, {CLEAN_TITLE} AS title_lc", build_id=hn_build)
    write_parquet(folder / "hn_totals.parquet", "month DATE, stories BIGINT",
                  [(m, 1000) for m in MONTHS], build_id=hn_build)
    write_parquet(folder / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, [
        (base + k, f"acme/{word}-{k}", m, 5, 0, 2)
        for base, word in ((1, "ros"), (100, "slam")) for k in range(35) for m in MONTHS])
    write_parquet(folder / "gh_totals.parquet",
                  "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT",
                  [(m, 10000, 0, 0) for m in MONTHS])
    build_names(folder / "gh_repo_month.parquet", folder / "gh_repo_names.parquet",
                folder / "gh_name_month.parquet")


@pytest.fixture
def built(tmp_path, write_parquet):
    """The sample folder with its category file built."""
    write_sample(tmp_path, write_parquet)
    rows = bc.build_categories(open_data(tmp_path), tmp_path / "category_topics.parquet",
                               categories=(("Test", (("ROS", "ros"), ("SLAM", "slam"))),),
                               reference=("ros", "slam"), end=END)
    assert rows == 2
    return tmp_path


def test_categories_are_the_approved_thirteen():
    assert [name for name, _ in CATEGORIES] == NAMES
    for name, topics in CATEGORIES:
        assert 7 <= len(topics) <= 18, name
        assert all(label and terms for label, terms in topics), name
    labels = [label for _, topics in CATEGORIES for label, _ in topics]
    assert len(labels) == 168 and len(set(labels)) == 168


def test_category_terms_match_the_spec_appendix():
    # The spec's appendix table is the source of truth for labels and terms.
    spec = Path("docs/specs/2026-11-06-taxonomy-v2-design.md").read_text()
    appendix = spec.split("## Appendix")[1]
    expected = [tuple(cell.strip().strip("`") for cell in line.strip("|").split("|"))
                for line in appendix.splitlines()
                if line.startswith("| ") and not line.startswith("| Domain") and "---" not in line]
    actual = [(name, label, terms) for name, topics in CATEGORIES for label, terms in topics]
    assert actual == expected


def test_build_then_load_round_trip(built):
    browse = load_browse(open_data(built), built)
    assert browse is not None
    ros = next(r for r in browse.rows if r.label == "ROS")
    assert ros.category == "Test" and ros.terms == "ros"
    assert len(ros.talk_series) == 24 and len(ros.build_series) == 24
    assert ros.stories_12m == sum(ros_stories(i) for i in range(len(MONTHS) - 12, len(MONTHS)))
    assert ros.repos_12m == 35
    assert ros.talk is not None and ros.talk > 0        # its share grew
    assert ros.best_preset == "Past 2 years"   # data starts mid-2018
    assert isinstance(browse.talk, Cuts) and isinstance(browse.build, Cuts)


def test_stale_file_is_ignored(built, write_parquet):
    write_sample(built, write_parquet, hn_build="hn-rebuilt")
    assert load_browse(open_data(built), built) is None


def test_missing_file_is_none(tmp_path, write_parquet):
    write_sample(tmp_path, write_parquet)
    assert load_browse(open_data(tmp_path), tmp_path) is None


def row(label, category="A", talk_pct=0.5, build_pct=0.5, signal="Typical", stories=100,
        quiet=False):
    """A hand-made table row."""
    return TopicRow(category=category, label=label, terms=label.lower(), talk=0.0, build=0.0,
                    talk_pct=talk_pct, build_pct=build_pct, stories_12m=stories, repos_12m=100,
                    signal=signal, best_preset="Past 5 years", talk_series=(0.0,) * 24,
                    build_series=(0.0,) * 24, quiet=quiet)


CUTS = Cuts(-0.4, -0.2, 0.2)


def test_table_sorts_by_strength_then_new_then_thin():
    rows = (row("thin", signal="Thin data", talk_pct=1.0), row("mild", talk_pct=0.6),
            row("new", signal="New this year"), row("strong", build_pct=0.0),
            row("other", category="B", talk_pct=1.0))
    assert [r.label for r in table(Browse(rows, CUTS, CUTS), "A")] == [
        "strong", "mild", "new", "thin"]


def ranked(label, category, talk, build, stories=200, repos=200, signal="Typical"):
    """A row for the featured-card tests: momentum on both sides and its evidence."""
    return replace(row(label, category, signal=signal, stories=stories), talk=talk, build=build,
                   repos_12m=repos)


def test_featured_ranks_by_gap_size_and_prefers_different_categories():
    # Nov 5 review: the size of the split, with at least 100 stories and 100 repos.
    rows = (ranked("vibe", "A", -0.42, 2.24), ranked("cursor", "A", -0.28, 1.65),
            ranked("bun", "B", 7.44, 1.21), ranked("claude", "C", 4.91, 19.96),
            ranked("fine", "D", 0.29, -0.47), ranked("tiny", "E", -0.47, 1.41, repos=69),
            ranked("new", "F", None, 1.0, signal="New this year"),
            ranked("thin", "G", -0.9, 9.0, stories=30, signal="Thin data"))
    story, gaps = featured(Browse(rows, CUTS, CUTS))
    assert story.label == "vibe"
    assert [g.label for g in gaps] == ["bun", "claude", "fine"]


def test_featured_fills_from_any_category_when_few_are_left():
    rows = (ranked("a1", "A", -0.5, 2.0), ranked("a2", "A", -0.4, 1.5), ranked("a3", "A", 0.0, 1.0))
    story, gaps = featured(Browse(rows, CUTS, CUTS))
    assert (story.label, [g.label for g in gaps]) == ("a1", ["a2", "a3"])


def test_featured_with_no_labeled_rows_is_empty():
    assert featured(Browse((row("new", signal="New this year"),), CUTS, CUTS)) == (None, [])


def test_rows_are_frozen():
    with pytest.raises(Exception):
        replace(row("x"), label="y").label = "z"


def test_featured_survives_a_side_that_fell_to_zero():
    rows = (ranked("gone", "A", -1.0, 0.5), ranked("vibe", "B", -0.42, 2.24))
    story, _ = featured(Browse(rows, CUTS, CUTS))
    assert story.label == "gone"                         # the biggest gap, and no crash


def test_featured_never_picks_a_quiet_topic():
    rows = (replace(ranked("zephyr", "A", -0.9, 9.0, stories=200), quiet=True),
            ranked("vibe", "B", -0.42, 2.24), ranked("bun", "C", 7.44, 1.21))
    story, gaps = featured(Browse(rows, CUTS, CUTS))
    assert story.label == "vibe" and [g.label for g in gaps] == ["bun"]


def write_rules_sample(folder, write_parquet) -> None:
    """Four topics for the data rules, two years of data each.

    ros: 60 stories and 60 even repos a month (talk + building). zephyr: 1 story
    a month and 210 repos (quiet). mono: 60 stories, 60 small repos and one
    that holds most pushes (thin: concentrated). few: 1 story, 60 repos (thin).
    """
    stories, n = [], 0
    for m in MONTHS:
        for title, count in (("ros news", 60), ("zephyr news", 1), ("mono news", 60),
                             ("few news", 1)):
            for _ in range(count):
                stories.append((n, title, "pg", datetime(m.year, m.month, 2), "", 10, 0, m))
                n += 1
    write_parquet(folder / "hn_stories.parquet", STORY_SCHEMA, stories,
                  select=f"*, {CLEAN_TITLE} AS title_lc", build_id="hn-test")
    write_parquet(folder / "hn_totals.parquet", "month DATE, stories BIGINT",
                  [(m, 1000) for m in MONTHS], build_id="hn-test")
    repos = [(base + k, f"acme/{word}-{k}", pushes)
             for base, word, count, pushes in ((1, "ros", 60, 5), (1000, "zephyr", 210, 5),
                                               (2000, "mono", 60, 1), (3000, "few", 60, 5))
             for k in range(count)] + [(4000, "acme/mono-big", 500)]   # 250 per contributor: not automated
    write_parquet(folder / "gh_repo_month.parquet", REPO_MONTH_SCHEMA,
                  [(rid, name, m, pushes, 0, 2) for rid, name, pushes in repos for m in MONTHS])
    write_parquet(folder / "gh_totals.parquet",
                  "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT",
                  [(m, 100000, 0, 0) for m in MONTHS])
    build_names(folder / "gh_repo_month.parquet", folder / "gh_repo_names.parquet",
                folder / "gh_name_month.parquet")


def test_build_marks_quiet_and_thin_by_the_rules(tmp_path, write_parquet):
    write_rules_sample(tmp_path, write_parquet)
    topics = (("ROS", "ros"), ("Zephyr", "zephyr"), ("Mono", "mono"), ("Few", "few"))
    bc.build_categories(open_data(tmp_path), tmp_path / "category_topics.parquet",
                        categories=(("Test", topics),), reference=("ros", "zephyr", "few"),
                        end=END)
    rows = {r.label: r for r in load_browse(open_data(tmp_path), tmp_path).rows}
    assert (rows["ROS"].quiet, rows["ROS"].signal != "Thin data") == (False, True)
    assert rows["Zephyr"].quiet and rows["Zephyr"].signal != "Thin data"
    assert rows["Zephyr"].repos_12m == 210 and rows["Zephyr"].stories_12m == 12
    assert rows["Zephyr"].best_preset == rows["ROS"].best_preset == "Past 2 years"
    assert (rows["Mono"].quiet, rows["Mono"].signal) == (False, "Thin data")
    assert (rows["Few"].quiet, rows["Few"].signal) == (False, "Thin data")


def test_topics_open_on_five_years_unless_their_data_starts_later(tmp_path, write_parquet):
    # Nov 6 (user decision): Past 5 years for every topic, unless its data doesn't reach
    # back that far; then the longest range where its lines start. The old rule needed 30
    # stories at both ends and sent modest-talk topics like Arduino to Past year.
    months = month_range(date(2015, 1, 1), END)
    stories, n = [], 0
    for m in months:
        for _ in range(5):                                       # 15 per 3 months: thin talk
            stories.append((n, "arduino news", "pg", datetime(m.year, m.month, 2), "", 10, 0, m))
            n += 1
        if m >= date(2019, 1, 1):
            for _ in range(5):
                stories.append((n, "newtool news", "pg", datetime(m.year, m.month, 2), "", 10, 0, m))
                n += 1
    stories += [(n + i, "fewrepos news", "pg", datetime(m.year, m.month, 2), "", 10, 0, m)
                for i, m in enumerate(months)]
    write_parquet(tmp_path / "hn_stories.parquet", STORY_SCHEMA, stories,
                  select=f"*, {CLEAN_TITLE} AS title_lc", build_id="hn-test")
    write_parquet(tmp_path / "hn_totals.parquet", "month DATE, stories BIGINT",
                  [(m, 1000) for m in months], build_id="hn-test")
    repos = [(k, f"acme/arduino-{k}", m, 5, 0, 2) for k in range(40) for m in months]
    repos += [(100 + k, f"acme/newtool-{k}", m, 5, 0, 2) for k in range(40) for m in months
              if m >= date(2019, 1, 1)]
    repos += [(200 + k, f"acme/fewrepos-{k}", m, 5, 0, 2) for k in range(10) for m in months]
    write_parquet(tmp_path / "gh_repo_month.parquet", REPO_MONTH_SCHEMA, repos)
    write_parquet(tmp_path / "gh_totals.parquet",
                  "month DATE, pushes BIGINT, prs BIGINT, active_repos BIGINT",
                  [(m, 100000, 0, 0) for m in months])
    build_names(tmp_path / "gh_repo_month.parquet", tmp_path / "gh_repo_names.parquet",
                tmp_path / "gh_name_month.parquet")
    con = open_data(tmp_path)
    assert bc.best_preset(con, "arduino", END) == "Past 5 years"
    assert bc.best_preset(con, "newtool", END) == "Past year"   # starts Jan 2019
    # Thin at every range but present for years (Zero trust, htmx): the default, not Past year.
    assert bc.best_preset(con, "fewrepos", END) == "Past 5 years"


# Home / Categories / topic page split (Nov 10): the Categories grid and the tables' sorting.

def test_category_tiles_pick_the_biggest_gap_per_category():
    from core.browse import category_tiles
    rows = (ranked("mild", "A", 0.1, 0.3), ranked("big", "A", -0.4, 2.0),
            replace(ranked("quiet", "A", -0.9, 9.0), quiet=True),
            ranked("thin", "A", -0.9, 9.0, signal="Thin data"),
            ranked("only", "B", 0.5, -0.2))
    tiles = category_tiles(Browse(rows, CUTS, CUTS))
    assert [(t.category, t.topics, t.gap.label) for t in tiles] == [("A", 4, "big"), ("B", 1, "only")]


def test_category_with_no_labeled_rows_has_no_gap():
    from core.browse import category_tiles
    rows = (ranked("new", "A", None, 1.0, signal="New this year"),
            replace(ranked("quiet", "A", -0.9, 9.0), quiet=True))
    assert category_tiles(Browse(rows, CUTS, CUTS))[0].gap is None


def test_sort_rows_orders():
    from core.browse import SORTS, sort_rows
    rows = [replace(ranked("a", "A", 0.5, -0.1, stories=10), talk_pct=0.9),
            replace(ranked("b", "A", -0.2, 0.8, stories=300), build_pct=1.0),
            replace(ranked("q", "A", 3.0, 0.1, stories=50), quiet=True),
            replace(ranked("n", "A", None, 0.3, stories=5), signal="New this year")]
    labels = lambda how: [r.label for r in sort_rows(rows, how)]
    assert SORTS == ("Biggest movers", "Talk", "Building", "Stories")
    assert labels("Biggest movers") == ["b", "a", "q", "n"]
    assert labels("Talk") == ["a", "b", "q", "n"]              # quiet and missing talk go last
    assert labels("Building") == ["b", "n", "q", "a"]
    assert labels("Stories") == ["b", "q", "a", "n"]


def test_all_topics_spans_categories():
    from core.browse import all_topics
    rows = (ranked("a", "A", 0.1, 0.1), replace(ranked("b", "B", 0.1, 2.0), build_pct=1.0))
    assert [r.label for r in all_topics(Browse(rows, CUTS, CUTS))] == ["b", "a"]


def test_files_built_before_the_rename_load_with_the_new_preset_names(built):
    # Nov 11: "(chart only)" left the preset names; files built earlier still say it.
    from core.browse import CATEGORY_FILE
    path = built / CATEGORY_FILE
    con = open_data(built)
    meta = con.execute("SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)", [str(path)]).fetchall()
    kv = ", ".join(f"'{k}': '{v}'" for k, v in meta)
    con.execute(f"COPY (SELECT * REPLACE ('Past 2 years (chart only)' AS best_preset) "
                f"FROM read_parquet('{path}')) TO '{path}.tmp' (FORMAT parquet, KV_METADATA {{{kv}}})")
    Path(f"{path}.tmp").replace(path)
    assert {r.best_preset for r in load_browse(open_data(built), built).rows} == {"Past 2 years"}
