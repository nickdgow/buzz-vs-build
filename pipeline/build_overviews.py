"""Draft the topic overview for every category topic (one-time, paid: about $1.35).

Spec: docs/specs/2026-11-06-result-page-redesign-design.md, "Topic overview card".
For each topic in pipeline/categories.py, run its search over the past 5 years
locally, then ask Claude (core.overview.describe) for 2 to 4 sentences grounded in
the matched story titles and repo names. Writes app/topic_overviews.json, which is
reviewed by hand and committed. Re-running keeps existing entries and fills only the
missing ones (pass --redo to start over). Needs ANTHROPIC_API_KEY in the environment.

Usage:
    python -m pipeline.build_overviews [--redo]
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import anthropic

from core.overview import OVERVIEW_FILE, describe
from core.search import LAST_MONTH, open_data, search
from pipeline.categories import CATEGORIES

START = date(2021, 6, 1)       # Past 5 years, the site's default range
WORKERS = 4


def matches(terms: str, con) -> tuple[list[str], list[str]]:
    """The search's top story titles and repo names over the past 5 years."""
    result = search(terms, START, LAST_MONTH, con)
    return [s.title for s in result.top_stories], [r.name for r in result.top_repos]


def main(redo: bool = False) -> None:
    """Fill app/topic_overviews.json with a description per category topic."""
    existing = {} if redo or not OVERVIEW_FILE.exists() else json.loads(OVERVIEW_FILE.read_text())
    todo = [(label, terms) for _, topics in CATEGORIES for label, terms in topics
            if label not in existing]
    print(f"{len(existing)} already written, {len(todo)} to draft", flush=True)
    con = open_data()
    grounded = [(label, terms, *matches(terms, con)) for label, terms in todo]
    client = anthropic.Anthropic(max_retries=2, timeout=60.0)

    def draft(item):
        label, terms, stories, repos = item
        return label, terms, describe(terms, stories, repos, client)

    missing = []
    with ThreadPoolExecutor(WORKERS) as pool:
        for label, terms, text in pool.map(draft, grounded):
            if not text:                 # failed or unusable: list it, write nothing
                missing.append(label)
                print(f"  {label}: no description", flush=True)
            else:
                existing[label] = {"terms": terms, "text": text}
                print(f"  {label}: ok", flush=True)
    order = [label for _, topics in CATEGORIES for label, _ in topics]
    ordered = {label: existing[label] for label in order if label in existing}
    OVERVIEW_FILE.write_text(json.dumps(ordered, indent=2, ensure_ascii=False) + "\n")
    print(f"{OVERVIEW_FILE}: {len(ordered)} descriptions; {len(grounded)} calls made")
    if missing:
        print("No description (run again, or write by hand):", ", ".join(missing))


if __name__ == "__main__":
    main(redo="--redo" in sys.argv)
