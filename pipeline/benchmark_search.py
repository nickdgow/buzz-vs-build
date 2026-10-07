"""Time search() on the real data: the five taxonomies plus typical searches.

Runs each search over the full window at the machine's default thread count,
then at 2 threads to mimic the smallest server. Targets (spec section 3):
under 2 s on the laptop; about 2 s at 2 threads, with the Week 3 app caching
repeat searches.

Usage:
    python -m pipeline.benchmark_search
"""

from __future__ import annotations

import time

from core.search import FIRST_MONTH, LAST_MONTH, open_data, search

SEARCHES = [
    "digital twin, openfoam, finite element, multiphysics, cfd",
    "freertos, zephyr, esp32, stm32, micropython",
    "tinyml, jetson nano, onnxruntime, edge tpu, tflite micro",
    "ros, ros2, slam, gazebo, moveit",
    "3d printing, prusaslicer, cura, openscad, additive manufacturing",
    "rust",
    "kubernetes",
    "llm, large language model",
]


def main() -> None:
    """Print one timing line per search per thread setting."""
    con = open_data()
    for threads in (None, 2):
        if threads:
            con.execute(f"SET threads = {threads}")
        label = f"{threads} threads" if threads else "default threads"
        for terms in SEARCHES:
            start = time.perf_counter()
            search(terms, FIRST_MONTH, LAST_MONTH, con)
            print(f"{label:16} {time.perf_counter() - start:5.2f}s  {terms}")


if __name__ == "__main__":
    main()
