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
NAMES = ["Chips & Accelerators", "Industrial & IoT", "Robotics & Autonomy",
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
    assert SORTS == ("Biggest movers", "HN stories", "GH pushes", "Story count")
    assert labels("Biggest movers") == ["b", "a", "q", "n"]
    assert labels("HN stories") == ["a", "b", "q", "n"]              # quiet and missing talk go last
    assert labels("GH pushes") == ["b", "n", "q", "a"]
    assert labels("Story count") == ["b", "q", "a", "n"]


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


# Home findings (report structure, Dec 17): picked at category build, repeated on the
# topic page at Past year.

def finding_row(label, category, talk, build, talk_pattern=None, build_pattern=None,
                year_thin=False, **changes):
    """A labeled row with its Past-year flags for the Home findings tests."""
    return replace(ranked(label, category, talk, build), year_thin=year_thin,
                   talk_pattern=talk_pattern, build_pattern=build_pattern, **changes)


def test_home_findings_skip_thin_unlabeled_quiet_and_no_pattern():
    from core.browse import home_findings
    rows = (finding_row("vibe", "A", -0.42, 2.24, build_pattern="high"),
            finding_row("thin", "B", -0.9, 9.0, build_pattern="high", year_thin=True),
            finding_row("new", "C", -0.9, 9.0, build_pattern="high", signal="New this year"),
            finding_row("sparse", "D", -0.9, 9.0, build_pattern="high", signal="Thin data"),
            finding_row("quiet", "E", -0.9, 9.0, build_pattern="high", quiet=True),
            finding_row("plain", "F", -0.9, 9.0))
    findings = home_findings(Browse(rows, CUTS, CUTS))
    assert [f.row.label for f in findings] == ["vibe"]
    assert findings[0].phrase == "building grew faster than for 9 in 10 everyday tech topics"


def test_home_findings_one_per_category_biggest_gap_first():
    from core.browse import home_findings
    rows = (finding_row("cursor", "AI", -0.28, 1.65, build_pattern="high"),
            finding_row("vibe", "AI", -0.42, 2.24, build_pattern="high"),
            finding_row("clickhouse", "DB", 0.0, 0.8, build_pattern="high"),
            finding_row("deepseek", "AI2", -0.5, 0.3, talk_pattern="low"),
            finding_row("small", "X", 0.0, 0.1, build_pattern="high"))
    findings = home_findings(Browse(rows, CUTS, CUTS))
    assert [f.row.label for f in findings] == ["vibe", "deepseek", "clickhouse"]
    assert findings[1].phrase == "talk fell further than for 9 in 10 everyday tech topics"
    assert [f.row.label for f in home_findings(Browse(rows, CUTS, CUTS), limit=1)] == ["vibe"]


def test_home_findings_empty_when_none_qualify():
    from core.browse import home_findings
    browse_without_patterns = Browse((finding_row("a", "A", -0.5, 2.0),
                                      finding_row("b", "B", 0.1, 0.3)), CUTS, CUTS)
    assert home_findings(browse_without_patterns) == []


def test_load_browse_reads_a_file_without_the_findings_columns(built):
    # Final review: a category file from before the Home findings columns (an un-rebuilt
    # server) must still fill Categories; Home just has no findings until the rebuild.
    from core.browse import CATEGORY_FILE, home_findings
    path = built / CATEGORY_FILE
    con = open_data(built)
    assert load_browse(con, built) is not None
    meta = con.execute("SELECT decode(key), decode(value) FROM parquet_kv_metadata(?)",
                       [str(path)]).fetchall()
    kv = ", ".join(f"'{k}': '{v}'" for k, v in meta)
    con.execute(f"COPY (SELECT * EXCLUDE (year_thin, talk_pattern, build_pattern) "
                f"FROM read_parquet('{path}')) TO '{path}.tmp' (FORMAT parquet, KV_METADATA {{{kv}}})")
    Path(f"{path}.tmp").replace(path)
    old = load_browse(open_data(built), built)
    assert old is not None and [r.label for r in old.rows] == ["ROS", "SLAM"]
    assert all((r.year_thin, r.talk_pattern, r.build_pattern) == (False, None, None)
               for r in old.rows)
    assert home_findings(old) == []


def test_build_stops_without_a_current_reference_file(tmp_path, write_parquet, monkeypatch, capsys):
    # Final review: a stale reference only warned, so a deploy could ship a file with no
    # Home findings. The command now stops before writing anything.
    write_sample(tmp_path, write_parquet)                  # the sample has no reference file
    out = tmp_path / "category_topics.parquet"
    monkeypatch.setattr(bc, "CATEGORY_PATH", out)
    monkeypatch.setattr(bc, "open_data", lambda: open_data(tmp_path))
    with pytest.raises(SystemExit) as stop:
        bc.main()
    assert stop.value.code == 1 and not out.exists()
    assert "build_reference" in capsys.readouterr().err


def test_build_stores_the_past_year_flags(built):
    browse = load_browse(open_data(built), built)
    ros = next(r for r in browse.rows if r.label == "ROS")
    # No reference file in the sample folder, so no patterns; the flags still round-trip.
    assert isinstance(ros.year_thin, bool)
    assert (ros.talk_pattern, ros.build_pattern) == (None, None)


# A hand-built Past-year result and typical topic (the style of tests/test_takeaways.py).
YEAR_START = date(2025, 5, 1)
YEAR_MONTHS = [date(2025 + (4 + i) // 12, (4 + i) % 12 + 1, 1) for i in range(13)]
REF_TERMS = 25


def year_result(talk_end: float, build_end: float):
    """A Past-year result: both indexes at 100, then straight to their ends; solid data."""
    from core.query import parse_query
    from core.search import MonthRow, SearchResult
    talk = [100.0] + [talk_end] * 12
    build = [100.0] + [build_end] * 12
    rows = tuple(MonthRow(month=m, hn_stories=100, gh_pushes=1000, hn_share=0.01,
                          gh_share=0.01, hn_avg=0.01 * t / 100, gh_avg=0.01 * b / 100,
                          hn_index=t, gh_index=b, signal_to_code=t / b, gh_repos=100)
                 for m, t, b in zip(YEAR_MONTHS, talk, build))
    return SearchResult(
        query=parse_query("vibe coding"), start=YEAR_START, end=rows[-1].month, months=rows,
        hn_growth=talk[-1] / 100 - 1, gh_growth=build[-1] / 100 - 1,
        signal_to_code_now=talk[-1] / build[-1], notes=(),
        hn_start_stories=300, hn_end_stories=300, gh_start_pushes=3000, gh_end_pushes=3000,
        gh_start_repos=100, gh_end_repos=100, top_stories=(), top_repos=(),
        top_repo_share=None, include_automated=False, automated_repos=0,
        automated_share=None, automated_names=(), gh_range_repos=100)


def year_reference():
    """25 typical terms: talk −19% to −1%, building −45% to −33% after the start month."""
    from core.verdict import Reference, RefMonth
    terms = {}
    for i in range(REF_TERMS):
        spread = 0.9 + 0.2 * i / (REF_TERMS - 1)
        terms[f"term{i:02d}"] = {
            m: RefMonth(hn_stories=100, hn_avg=0.01 * (1.0 if j == 0 else 0.9 * spread),
                        gh_avg=0.01 * (1.0 if j == 0 else 0.61 * spread),
                        gh_avg_all=0.01 * (1.0 if j == 0 else 0.61 * spread))
            for j, m in enumerate(YEAR_MONTHS)}
    return Reference(terms, {})


def test_home_finding_matches_topic_page(built):
    # The hard rule: a Home finding is always repeated on its topic page at Past year.
    from app.view import building_only
    from core.browse import home_findings
    from core.search import FIRST_MONTH, search
    from core.takeaways import pattern_phrase, report, side_patterns
    ref = year_reference()
    result = year_result(60.0, 200.0)         # talk −40% (low), building +100% (high)
    building = building_only(result)
    year_thin, talk_pattern, build_pattern = bc.year_flags(result, ref)
    assert (year_thin, talk_pattern, build_pattern) == (False, "low", "high")
    row = finding_row("Vibe coding", "AI", result.hn_growth, result.gh_growth,
                      talk_pattern=talk_pattern, build_pattern=build_pattern,
                      year_thin=year_thin)
    [finding] = home_findings(Browse((row,), CUTS, CUTS))
    # (1) Home's phrase is the page's own test on the same Past-year result.
    assert finding.phrase == pattern_phrase(side_patterns(result, ref, building=building))
    # (2) Every clause of it is in the page's trend takeaway.
    page = "".join(text for text, _ in report(result, ref, building, 2023).takeaways[0]).lower()
    clauses = finding.phrase.split("; ")
    assert len(clauses) == 2
    assert all(clause in page for clause in clauses)
    # (3) The built row's talk and building changes are the Past-year result's growth.
    con = open_data(built)
    ros = next(r for r in load_browse(con, built).rows if r.label == "ROS")
    past_year = search("ros", *bc.preset_range("Past year", FIRST_MONTH, END), con)
    assert ros.talk == pytest.approx(past_year.hn_growth)
    assert ros.build == pytest.approx(past_year.gh_growth)


def test_opening_preset_walks_down_to_the_first_range_that_reaches_back():
    """Dec 19: typed searches open like category topics: the longest preset whose lines
    start and aren't thin at the start; else the longest whose lines start; else the last."""
    from types import SimpleNamespace as NS
    from core.verdict import opening_preset

    def result(hn, gh, thin=False):
        start = NS(hn_index=100.0 if hn else None, gh_index=100.0 if gh else None)
        return NS(months=[start], thin=thin)

    import core.verdict as verdict
    original = verdict.evidence_reasons
    verdict.evidence_reasons = lambda r: ("thin_repos",) if r.thin else ()
    try:
        presets = ("Past 5 years", "Past 3 years", "Past 2 years", "Past year")
        agentic = {"Past 5 years": result(False, False), "Past 3 years": result(False, False),
                   "Past 2 years": result(True, True, thin=True), "Past year": result(True, True)}
        asked = []
        def run(p):
            asked.append(p)
            return agentic[p]
        assert opening_preset(run, presets) == "Past year"
        assert asked == list(presets)
        always_thin = {p: result(True, True, thin=True) for p in presets}
        assert opening_preset(always_thin.get, presets) == "Past 5 years"   # lines start: longest
        none = {p: result(False, True) for p in presets}
        assert opening_preset(none.get, presets) == "Past year"
        assert opening_preset(none.get, presets, quiet=True) == "Past 5 years"   # GitHub only
        assert opening_preset(lambda p: None, presets) == "Past year"           # nothing ran
    finally:
        verdict.evidence_reasons = original


def test_presets_not_longer_than_the_one_in_use():
    """Dec 19: the opening range only ever steps down from the range in use."""
    from app.view import shorter_presets
    assert shorter_presets("Past 5 years") == ("Past 5 years", "Past 3 years", "Past 2 years",
                                               "Past year")
    assert shorter_presets("Past 2 years") == ("Past 2 years", "Past year")
    assert shorter_presets("Past 10 years")[0] == "Past 5 years"
    assert shorter_presets("All (since 2015)")[0] == "Past 5 years"
    assert shorter_presets("Custom…") == ()


def test_range_note_says_why_the_page_opened_shorter():
    from app.view import range_note
    assert range_note("Agentic", "Past year") == (
        "Opened on Past year: longer ranges start before Agentic had enough Hacker News "
        "stories and GitHub repos to measure.")
