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
from dataclasses import dataclass

_SEPARATORS = re.compile(r"[\s_-]+")
_JOIN = "[ _-]?"
_BEFORE = r"(^|[^\p{L}\p{N}])"
_AFTER = r"([^\p{L}\p{N}]|$)"
# HN titles switched from mostly curly to straight apostrophes in 2024, and
# phones type curly ones, so all three must match each other.
_CURLY_TO_STRAIGHT = str.maketrans("‘’", "''")
_ANY_APOSTROPHE = "['‘’]"
# "ros -slam", search-engine style; would otherwise become the phrase "ros slam".
_MINUS_AFTER_SPACE = re.compile(r"\s-\S")
MAX_TERMS = 20
MAX_TERM_LENGTH = 60


def term_pattern(term: str) -> str:
    """One term as a regex: escaped words joined by an optional separator."""
    words = [w for w in _SEPARATORS.split(term) if w]
    # re.escape leaves ' alone, so it can be widened to any apostrophe.
    return _JOIN.join(re.escape(w).replace("'", _ANY_APOSTROPHE) for w in words)


def build_pattern(terms: list[str]) -> str:
    """One RE2 pattern matching any of `terms` as whole words."""
    alternatives = "|".join(term_pattern(t) for t in terms)
    return f"{_BEFORE}({alternatives}){_AFTER}"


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
    for piece in text.lower().translate(_CURLY_TO_STRAIGHT).split(","):
        piece = piece.strip()
        target = include
        if piece.startswith("-"):
            target, piece = exclude, piece[1:]
        if _MINUS_AFTER_SPACE.search(piece):
            raise ValueError("To leave out a word, put it after a comma: ros, -slam")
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
