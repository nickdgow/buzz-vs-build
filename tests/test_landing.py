"""Tests for the Home, Categories grid, and table HTML (Nov 10 split)."""

from __future__ import annotations

from core.browse import CategoryTile, TopicRow

from app import landing


def topic(label="Zig", category="Languages & Runtimes", talk=0.57, build=-0.3, quiet=False,
          signal="Talk outpacing") -> TopicRow:
    return TopicRow(category=category, label=label, terms=label.lower(), talk=talk, build=build,
                    talk_pct=0.9, build_pct=0.2, stories_12m=411, repos_12m=900, signal=signal,
                    best_preset="Past 5 years", talk_series=tuple(range(24)),
                    build_series=tuple(range(24, 0, -1)), quiet=quiet)


def test_home_hero_has_channels_tagline_and_one_sentence():
    # Dec 17 instrument look: channel line, a question for the tagline, one plain sentence.
    html = landing.tagline_html()
    assert "CH1 · Talk · Hacker News stories" in html and "CH2 · Build · GitHub pushes" in html
    assert '<h1 class="bvb-tagline">Is anyone actually building it?</h1>' in html
    assert ("Type a technology. We measure how much Hacker News talks about it against how much "
            "GitHub builds it, every month since 2015.") in html
    assert "Hype is noise" not in html and "Hacker News shows" not in html


def test_category_tile_shows_name_count_lines_and_biggest_gap():
    html = landing.category_tile_html(CategoryTile("Languages & Runtimes", 13, topic()))
    assert "Languages &amp; Runtimes" in html and "13 topics" in html
    assert "data:image/svg+xml;base64," in html                        # the gap topic's lines
    assert "Biggest gap:" in html and "Zig" in html and "+57%" in html and "−30%" in html


def test_tile_without_a_gap_has_no_gap_line():
    html = landing.category_tile_html(CategoryTile("Quiet things", 2, None))
    assert "2 topics" in html and "Biggest gap" not in html and "<img" not in html


def test_tile_text_is_escaped():
    html = landing.category_tile_html(CategoryTile("<b>A</b>", 1, topic(label="<i>x</i>")))
    assert "<b>A</b>" not in html and "&lt;b&gt;A&lt;/b&gt;" in html and "<i>x</i>" not in html


def test_all_topics_tile_counts_topics():
    html = landing.all_topics_tile_html(168)
    assert "Browse all 168 topics →" in html and "sortable by talk, building, or stories" in html


def test_row_has_lines_and_reads_quiet():
    html = landing.row_html(topic(quiet=True, talk=-0.6, build=0.3))
    assert "data:image/svg+xml;base64," in html
    assert '<span class="bvb-talk">Quiet</span>' in html and "+30%" in html and "−60%" not in html


def test_all_topics_row_names_its_category():
    assert "Languages &amp; Runtimes" in landing.row_html(topic(), show_category=True)
    assert "Languages &amp; Runtimes" not in landing.row_html(topic())


def test_thin_rows_are_muted():
    assert "bvb-row-thin" in landing.row_html(topic(signal="Thin data"))


# Dec 17 report structure: Home's findings panel.

def test_findings_title_names_the_two_months():
    from datetime import date
    assert landing.findings_title(date(2026, 5, 1)) == "Findings · May 2026 vs. May 2025"
    assert landing.findings_title(date(2026, 1, 1)) == "Findings · Jan 2026 vs. Jan 2025"


def test_findings_link_counts_every_topic():
    assert landing.findings_link(168) == "All 168 topics →"
    assert landing.findings_link(7) == "All 7 topics →"


def test_findings_foot_gives_the_typical_topic_and_the_rule():
    foot = landing.findings_foot_html(-0.17, -0.22)
    assert ('Typical topic, same months: talk <span class="bvb-talk">−17%</span>, building '
            '<span class="bvb-build">−22%</span>.') in foot
    assert ("A finding is shown only when it beats 9 in 10 everyday tech topics for three "
            "months running and rests on enough data.") in foot
