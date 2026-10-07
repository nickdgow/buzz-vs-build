"""Tests for reading the search box.

Patterns are checked with DuckDB, because that is the regex engine search()
uses, and it differs from Python's re module.
"""

from __future__ import annotations

import duckdb
import pytest

from core.query import build_pattern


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
