"""Back-fill Hacker News stories from the free Algolia API, one CSV per month.

Adapted from fetch_month in archive/stern_original.ipynb, with three fixes:
a crashed month leaves no file (so it is retried, not skipped), stories that
share a second across a page boundary are kept, and network errors are retried.

Usage (safe to stop and re-run; finished months are skipped):
    python -m pipeline.hn_backfill
"""

from __future__ import annotations

import csv
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import requests

API_URL = "https://hn.algolia.com/api/v1/search_by_date"
OUT_DIR = Path("data/hn_months")
FIRST_MONTH = (2006, 10)  # Hacker News launched in October 2006
HITS_PER_PAGE = 1000  # Algolia's maximum
COLUMNS = ["Object ID", "Title", "Author", "Created At", "URL", "Points",
           "Number of Comments"]

Search = Callable[[dict], list[dict]]


def algolia_search(params: dict, retries: int = 5) -> list[dict]:
    """Call the Algolia API, retrying network errors and 429/5xx responses."""
    for attempt in range(retries):
        try:
            r = requests.get(API_URL, params=params, timeout=30)
            if r.status_code != 429 and r.status_code < 500:
                r.raise_for_status()
                return r.json().get("hits", [])
        except (requests.ConnectionError, requests.Timeout):
            if attempt == retries - 1:
                raise
        time.sleep(2**attempt)
    raise RuntimeError(f"Algolia still failing after {retries} attempts")


def month_bounds(year: int, month: int) -> tuple[int, int]:
    """First and last second of a calendar month, as Unix timestamps (UTC)."""
    start = datetime(year, month, 1, tzinfo=timezone.utc)
    nxt = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=timezone.utc)
    return int(start.timestamp()), int(nxt.timestamp()) - 1


def to_row(hit: dict) -> dict:
    """Convert one Algolia hit to a CSV row with the notebook's column names."""
    created = datetime.fromtimestamp(hit["created_at_i"], timezone.utc)
    return {
        "Object ID": hit.get("objectID", ""),
        "Title": hit.get("title", ""),
        "Author": hit.get("author", ""),
        "Created At": created.strftime("%Y-%m-%d %H:%M:%S"),
        "URL": hit.get("url", ""),
        "Points": hit.get("points", 0),
        "Number of Comments": hit.get("num_comments", 0),
    }


def fetch_month(
    year: int,
    month: int,
    out_dir: Path = OUT_DIR,
    search: Search = algolia_search,
    pause: float = 0.1,
) -> Path:
    """Download one month of stories to out_dir/hn_YYYY-MM.csv.

    Pages backwards from the month's last second. The next window keeps the
    last page's final second, and IDs already seen are skipped, so stories
    sharing a second across a page boundary are not lost.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"hn_{year}-{month:02d}.csv"
    if path.exists():
        return path

    start_ts, window_end = month_bounds(year, month)
    seen: set[str] = set()
    part = path.with_suffix(".csv.part")
    try:
        with part.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS)
            writer.writeheader()
            while True:
                hits = search({
                    "tags": "story",
                    "numericFilters": f"created_at_i<={window_end},created_at_i>={start_ts}",
                    "hitsPerPage": HITS_PER_PAGE,
                })
                if not hits:
                    break
                new = [h for h in hits if h["objectID"] not in seen]
                writer.writerows(to_row(h) for h in new)
                seen.update(h["objectID"] for h in new)
                last_ts = hits[-1]["created_at_i"]
                # Nothing new means every story in last_ts is already saved.
                window_end = last_ts if new else last_ts - 1
                time.sleep(pause)
        part.rename(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def months_to_fetch(today: datetime) -> list[tuple[int, int]]:
    """Every month from FIRST_MONTH through the last complete month."""
    year, month = FIRST_MONTH
    months = []
    while (year, month) < (today.year, today.month):
        months.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def main() -> None:
    """Fetch every missing month; log failures and keep going."""
    failed = []
    for year, month in months_to_fetch(datetime.now(timezone.utc)):
        try:
            path = fetch_month(year, month)
            with path.open(encoding="utf-8") as fh:
                rows = sum(1 for _ in fh) - 1
            print(f"{year}-{month:02d}: {rows:,} stories", flush=True)
        except Exception as e:  # keep going; a re-run retries this month
            failed.append(f"{year}-{month:02d}")
            print(f"{year}-{month:02d}: FAILED ({e})", flush=True)
    print(f"Done. Failed months: {failed or 'none'}", flush=True)


if __name__ == "__main__":
    main()
