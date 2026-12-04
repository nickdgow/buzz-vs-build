"""Search log: one JSON line per new search, with no IP addresses or personal data.

Decided Oct 15 (docs/BUILD_PLAN.md, Week 4, search logging): each line holds the
search text, the UTC minute, and how the search ran (source, dates, the automated
toggle, the view shown: normal, building_only, or invalid). Nov 11: "who" says whether
the site's owner ran it (app/owner.py) or a visitor. Writing the log never breaks a search.
"""

from __future__ import annotations

import json
import threading
from datetime import date, datetime
from pathlib import Path

LOG_FILE = "search_log.jsonl"     # in the data folder, which Git ignores
FIELDS = ("time", "terms", "source", "start", "end", "automated", "view", "who")


def log_line(terms: str, source: str, start: date, end: date, automated: bool,
             view: str, now: datetime, who: str = "visitor") -> dict:
    """One log record. `now` is UTC; only its minute is kept. who: "owner" or "visitor"."""
    return {"time": now.strftime("%Y-%m-%dT%H:%MZ"), "terms": terms, "source": source,
            "start": start.strftime("%Y-%m"), "end": end.strftime("%Y-%m"),
            "automated": automated, "view": view, "who": who}


def append(path: Path, record: dict, lock: threading.Lock) -> bool:
    """Add one JSON line to the log; False (never an error) if it can't be written."""
    try:
        with lock, open(path, "a", encoding="utf-8") as log:
            log.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False
