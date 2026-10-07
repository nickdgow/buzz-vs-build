"""Tests for reading the search box.

Patterns are checked with DuckDB, because that is the regex engine search()
uses, and it differs from Python's re module.
"""

from __future__ import annotations

import duckdb
import pytest

from core.query import build_pattern, parse_query


def matches(pattern: str, text: str) -> bool:
    """Run a pattern the way search() will: DuckDB regex on lowercased text."""
    return duckdb.execute("SELECT regexp_matches(?, ?)", [text, pattern]).fetchone()[0]


@pytest.mark.parametrize("terms, text, expected", [
    # Flexible joins: space, hyphen, underscore, or nothing between words
    (["digital twin"], "digital twin", True),
    (["digital twin"], "siemens/digital-twin", True),
    (["digital twin"], "acme/digital_twin_demo", True),
    (["digital twin"], "acme/digitaltwin", True),
    # Whole words: underscore, hyphen, slash, and text edges are boundaries
    (["ros"], "acme/ros_tutorials", True),
    (["ros"], "ros-planning/navigation2", True),
    (["ros"], "across the universe", False),
    (["ros"], "acme/rosetta", False),
    (["ros"], "acme/ros2", False),
    # Non-ASCII letters are letters, not boundaries
    (["caf"], "le café noir", False),
    (["café"], "le café noir", True),
    # Special characters match literally
    (["c++"], "c++ tips", True),
    (["c++"], "c tips", False),
    (["node.js"], "acme/node.js-starter", True),
    (["node.js"], "acme/nodexjs", False),
    (["c#"], "c# 12 is out", True),
    (["a|b"], "a", False),
    (["a|b"], "a|b", True),
    (["what?"], "what", False),
    (["(x)"], "(x)", True),
    (["(x)"], "x", False),
    # Several terms mean OR
    (["slam", "lidar"], "cheap lidar", True),
    (["slam", "lidar"], "cheap radar", False),
])
def test_build_pattern_matching_rules(terms, text, expected):
    assert matches(build_pattern(terms), text) is expected


def test_commas_separate_terms():
    assert parse_query("ros, slam").include == ("ros", "slam")


def test_leading_minus_excludes():
    q = parse_query("ros, -rosbag, - gazebo")
    assert q.include == ("ros",)
    assert q.exclude == ("rosbag", "gazebo")


def test_terms_are_lowercased_and_separators_normalized():
    assert parse_query("Digital-Twin, ROS_Tutorials").include == ("digital twin", "ros tutorials")


def test_hyphen_inside_a_term_is_a_separator_not_an_exclusion():
    q = parse_query("state-of-the-art")
    assert q.include == ("state of the art",)
    assert q.exclude == ()


def test_blank_pieces_and_whitespace_are_ignored():
    assert parse_query(" ros ,, ,\n\tslam, ").include == ("ros", "slam")


def test_duplicate_terms_collapse():
    assert parse_query("ros, ROS, Ros").include == ("ros",)


def test_patterns_match_included_and_excluded_terms():
    q = parse_query("ros, -rosbag")
    assert matches(q.include_pattern, "acme/ros_tutorials") is True
    assert matches(q.exclude_pattern, "rosbag tools") is True
    assert matches(q.exclude_pattern, "acme/ros_tutorials") is False


def test_no_exclusions_means_no_exclude_pattern():
    assert parse_query("ros").exclude_pattern is None


@pytest.mark.parametrize("text", ["", "  , ,", "-minecraft", "-"])
def test_input_without_an_included_term_is_rejected(text):
    with pytest.raises(ValueError, match="at least one topic"):
        parse_query(text)


def test_twenty_terms_are_allowed_and_twenty_one_are_rejected():
    twenty = ", ".join(f"term{i}" for i in range(20))
    assert len(parse_query(twenty).include) == 20
    with pytest.raises(ValueError, match="at most 20"):
        parse_query(twenty + ", -term20")


def test_sixty_character_term_is_allowed_and_sixty_one_is_rejected():
    assert parse_query("a" * 60).include == ("a" * 60,)
    with pytest.raises(ValueError, match="60 characters"):
        parse_query("a" * 61)
