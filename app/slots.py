"""At most two new searches read the data files at once; the rest wait their turn.

The server has two CPUs, and one new search can already use both, so running more together
only makes everyone finish late. Two at a time also keeps memory well under the app's
1,500 MB limit (docs/DEPLOY.md, Dec 21). Repeat searches come from the cache and never
wait here.

A module of its own because Streamlit runs streamlit_app.py afresh on every visit, while
an imported module is shared by every visitor.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

MAX_SEARCHES = 2
_slots = threading.BoundedSemaphore(MAX_SEARCHES)


@contextmanager
def search_slot() -> Iterator[None]:
    """Hold one of the search slots, waiting for a free one; always given back."""
    with _slots:
        yield
