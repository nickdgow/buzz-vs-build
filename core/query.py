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
