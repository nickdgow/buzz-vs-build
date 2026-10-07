# Query Parser Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn search-box text such as `digital twin, simulink, -minecraft` into cleaned include/exclude terms and two regex patterns that `search()` will pass to DuckDB.

**Architecture:** A new `core/` package with one module, `core/query.py`. `build_pattern(terms)` turns a list of terms into one whole-word, flexible-join regex. `parse_query(text)` splits the box text, applies the exclude/blank/duplicate/limit rules, and returns a frozen `Query` dataclass. No database access; tests check patterns with DuckDB because that is the regex engine (RE2) `search()` uses, and RE2 differs from Python's `re`.

**Tech Stack:** Python 3 (`.venv`), DuckDB 1.5 (tests only), pytest.

**Spec:** `docs/specs/2026-10-07-search-design.md`, section 1 (build-order step 1).

## Global Constraints

- User text reaches DuckDB only as query parameters, never pasted into SQL (CLAUDE.md hard rule 3).
- Every word is regex-escaped; user text can never act as pattern syntax.
- One matching rule for both sources: patterns expect **lowercased** text (`search()` lowercases titles and repo names).
- At most 20 terms; at most 60 characters per term.
- `ValueError` messages are shown to users, so they are plain sentences.
- No new packages. Small functions with docstrings and type hints; snake_case.
- Run commands from the repo root after `source .venv/bin/activate`.

## Review Focus

Inputs the spec implies but doesn't spell out, most likely first. Each has a test in the task named.

1. **Pasted text with tabs, newlines, and stray commas** (`" ros ,, ,\n\tslam, "`) should behave like `ros, slam`. → Task 2, `test_blank_pieces_and_whitespace_are_ignored`
2. **Hyphenated phrases** (`state-of-the-art`) must be one included term, not an exclusion. Only a *leading* minus excludes. → Task 2, `test_hyphen_inside_a_term_is_a_separator_not_an_exclusion`
3. **Regex-special characters beyond `+` and `.`** (`c#`, `a|b`, `what?`, `(x)`) must match literally and never become pattern syntax. → Task 1, parametrized cases
4. **Non-ASCII letters** next to a term: `caf` must not match `café`. Boundaries are "not a letter or digit in any language" (`\p{L}`, `\p{N}`), not `[^a-z0-9]`. → Task 1, parametrized cases
5. **Repeated terms in different case** (`ros, ROS, Ros`) should collapse to one chip and count once toward the 20-term limit. → Task 2, `test_duplicate_terms_collapse`

---

### Task 1: `build_pattern`, the matching rules

**Files:**
- Create: `core/__init__.py` (empty)
- Create: `core/query.py`
- Create: `tests/test_query.py`
- Modify: `docs/specs/2026-10-07-search-design.md` (the "Whole words" bullet in section 1)

**Interfaces:**
- Consumes: nothing.
- Produces: `build_pattern(terms: list[str]) -> str`. Takes terms that are already lowercased, with words separated by single spaces, and returns one RE2 pattern that matches lowercased text containing any of the terms as whole words.

- [ ] **Step 1: Write the failing test**

Create `tests/test_query.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_query.py -q`
Expected: collection ERROR `ModuleNotFoundError: No module named 'core'`. Then create an empty `core/__init__.py` and a stub `core/query.py` containing only:

```python
def build_pattern(terms: list[str]) -> str:
    return "$^"
```

Run again. Expected: the `True` cases FAIL (the stub matches nothing), the `False` cases pass.

- [ ] **Step 3: Write minimal implementation**

Replace `core/query.py` with:

```python
"""Read the search box: turn typed terms into regex patterns for DuckDB.

Rules (docs/specs/2026-10-07-search-design.md, section 1):
- Whole words: the characters around a match must not be letters or digits
  in any language. Underscore counts as a boundary, unlike regex \\b.
- Flexible joins: between words, a space, hyphen, underscore, or nothing.
- Every word is escaped, so user text is never pattern syntax.
Patterns expect lowercased text and are passed to DuckDB as parameters.
"""

from __future__ import annotations

import re

_SEPARATORS = re.compile(r"[\s_-]+")
_JOIN = "[ _-]?"
_BEFORE = r"(^|[^\p{L}\p{N}])"
_AFTER = r"([^\p{L}\p{N}]|$)"


def term_pattern(term: str) -> str:
    """One term as a regex: escaped words joined by an optional separator."""
    words = [w for w in _SEPARATORS.split(term) if w]
    return _JOIN.join(re.escape(w) for w in words)


def build_pattern(terms: list[str]) -> str:
    """One RE2 pattern matching any of `terms` as whole words."""
    alternatives = "|".join(term_pattern(t) for t in terms)
    return f"{_BEFORE}({alternatives}){_AFTER}"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_query.py -q`
Expected: 23 passed.

- [ ] **Step 5: Update the spec's boundary rule**

In `docs/specs/2026-10-07-search-design.md`, section 1, replace the "Whole words" bullet with:

```markdown
- **Whole words.** The character before and after a match must not be a
  letter or digit in any language (RE2 `\p{L}`, `\p{N}`), or must be the
  start or end of the text: `ros` matches `ros_tutorials` and
  `ros-planning/x`, but not `across`, `rosetta`, or `ros2`, and `caf` does
  not match `café`. Regex `\b` is not used because it treats `_` as part of
  a word and would miss `ros_tutorials`.
```

- [ ] **Step 6: Run the full suite and commit**

Run: `python -m pytest -q`
Expected: all pass (15 existing + 23 new = 38).

```bash
git add core/__init__.py core/query.py tests/test_query.py docs/specs/2026-10-07-search-design.md
git commit -m "Add whole-word search patterns with flexible joins"
```

---

### Task 2: `parse_query`, reading the search box

**Files:**
- Modify: `core/query.py` (add constants, `Query`, `parse_query`)
- Modify: `tests/test_query.py` (add tests below the Task 1 test)
- Modify: `CLAUDE.md` ("Current status", Week 2 bullet)

**Interfaces:**
- Consumes: `build_pattern(terms: list[str]) -> str` from Task 1.
- Produces, for build step 2 (`core/search.py`):
  - `parse_query(text: str) -> Query`, which raises `ValueError` with a user-facing message.
  - `@dataclass(frozen=True) class Query` with fields `include: tuple[str, ...]`, `exclude: tuple[str, ...]`, `include_pattern: str`, `exclude_pattern: str | None`. Terms are lowercased, words separated by single spaces, in first-seen order. `exclude_pattern` is None when there are no exclusions.

- [ ] **Step 1: Write the failing tests**

Change the import line in `tests/test_query.py` to:

```python
from core.query import build_pattern, parse_query
```

Append:

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_query.py -q`
Expected: collection ERROR `ImportError: cannot import name 'parse_query'`. Add this stub to `core/query.py`:

```python
def parse_query(text: str):
    raise NotImplementedError
```

Run again. Expected: every new test FAILs with `NotImplementedError` (the `ValueError` tests fail because a different exception is raised); the 23 Task 1 cases still pass.

- [ ] **Step 3: Write minimal implementation**

In `core/query.py`, add `from dataclasses import dataclass` after `import re`. Add the limits below the existing constants:

```python
MAX_TERMS = 20
MAX_TERM_LENGTH = 60
```

Replace the stub with this, after `build_pattern`:

```python
@dataclass(frozen=True)
class Query:
    """Search-box text, cleaned: terms for the app's chips, patterns for DuckDB."""

    include: tuple[str, ...]
    exclude: tuple[str, ...]
    include_pattern: str
    exclude_pattern: str | None


def parse_query(text: str) -> Query:
    """Split search-box text into include and exclude terms and build patterns.

    Commas separate terms; a leading minus excludes a term. Terms are
    lowercased, separators collapse to one space, and blanks and duplicates
    are dropped. Raises ValueError with a message for the user.
    """
    include: list[str] = []
    exclude: list[str] = []
    for piece in text.lower().split(","):
        piece = piece.strip()
        target = include
        if piece.startswith("-"):
            target, piece = exclude, piece[1:]
        term = " ".join(w for w in _SEPARATORS.split(piece) if w)
        if not term:
            continue
        if len(term) > MAX_TERM_LENGTH:
            raise ValueError(f"Keep each term to {MAX_TERM_LENGTH} characters or fewer.")
        if term not in target:
            target.append(term)
    if not include:
        raise ValueError("Type at least one topic to search for.")
    if len(include) + len(exclude) > MAX_TERMS:
        raise ValueError(f"Use at most {MAX_TERMS} terms.")
    return Query(
        include=tuple(include),
        exclude=tuple(exclude),
        include_pattern=build_pattern(include),
        exclude_pattern=build_pattern(exclude) if exclude else None,
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m pytest tests/test_query.py -q`
Expected: 37 passed (23 + 14; the empty-input test has 4 cases).

- [ ] **Step 5: Mutation check**

Confirm the tests catch realistic mistakes. For each mutation, edit, run `python -m pytest tests/test_query.py -q`, see at least one failure, then revert:

1. `_JOIN = "[ _-]?"` → `"[ _-]"`. Expected failure: `acme/digitaltwin`.
2. `_BEFORE`/`_AFTER` classes → `[^a-z0-9]`. Expected failure: the `caf` / `café` case.
3. Remove `re.escape`. Expected failures: the `a|b`, `what?`, `(x)` cases.
4. Remove `if term not in target:` (always append). Expected failure: `test_duplicate_terms_collapse`.

- [ ] **Step 6: Update status, run the full suite, and commit**

In `CLAUDE.md`, replace the Week 2 status bullet with:

```markdown
- **Week 2 (started early, Oct 7).** Done: HN data combined; search design
  spec (`docs/specs/2026-10-07-search-design.md`); search-box parser
  (`core/query.py`). Next: build step 2, `gh_repo_names.parquet` and
  matching in `core/search.py`.
```

Run: `python -m pytest -q`
Expected: all pass (15 existing + 37 new = 52).

```bash
git add core/query.py tests/test_query.py CLAUDE.md
git commit -m "Add search-box parser with exclusions and limits"
```
