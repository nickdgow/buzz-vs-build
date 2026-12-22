"""At most two new searches run at once; the rest wait their turn (Dec 21)."""

from __future__ import annotations

import threading
import time

import pytest

from app import slots


def test_never_more_than_two_at_once_and_everyone_finishes():
    running, most, done, lock = 0, 0, 0, threading.Lock()

    def visitor():
        nonlocal running, most, done
        with slots.search_slot():
            with lock:
                running += 1
                most = max(most, running)
            time.sleep(0.03)
            with lock:
                running -= 1
                done += 1

    threads = [threading.Thread(target=visitor) for _ in range(7)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)
    assert (most, done) == (slots.MAX_SEARCHES, 7) == (2, 7)


def test_a_failed_search_gives_its_slot_back():
    for _ in range(slots.MAX_SEARCHES + 1):      # one more than the slots there are
        with pytest.raises(ValueError):
            with slots.search_slot():
                raise ValueError("search failed")
    with slots.search_slot():
        pass
