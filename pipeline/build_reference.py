"""Build the market: monthly averages for everyday tech topics.

The verdict (docs/specs/2026-10-09-verdict-design.md) compares a topic with
these terms. This runs search() over the full window for each term, with
automated repos left out and included, and writes data/reference_month.parquet,
plus data/reference_cohort.parquet: each term's new and kept repos per start year,
the typical topic on the Repos that stuck tile. The files are stamped with the HN
and GitHub build IDs they came from, so a data rebuild makes them stale (the page
then hides what depends on them) rather than wrong.
Rebuild after any data rebuild, or after editing REFERENCE_TERMS. About 2
minutes, local only.

Usage:
    python -m pipeline.build_reference
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import duckdb

from core.search import DATA_DIR, FIRST_MONTH, LAST_MONTH, open_data, search
from core.verdict import REFERENCE_COHORT_FILE, REFERENCE_FILE
from pipeline.build_gh_names import sql_path

REFERENCE_PATH = DATA_DIR / REFERENCE_FILE
# Everyday tech topics (the spec's list). The median and ranking across many
# terms make any single choice matter little; edit freely, then rebuild.
REFERENCE_TERMS = (
    # Languages
    "python", "javascript", "typescript", "java", "golang", "rust", "ruby", "php", "kotlin",
    "scala", "haskell", "elixir", "clojure", "lua", "perl", "zig", "dart", "ocaml",
    # Web
    "react", "vue", "angular", "svelte", "django", "flask", "rails", "laravel",
    "node.js, nodejs", "next.js, nextjs", "deno", "jquery", "wordpress",
    # Infrastructure
    "docker", "kubernetes", "terraform", "ansible", "nginx", "linux", "ubuntu", "aws",
    "serverless", "git", "microservices",
    # Data
    "postgres, postgresql", "mysql", "sqlite", "redis", "mongodb", "kafka", "spark",
    "elasticsearch", "graphql", "pandas", "jupyter",
    # AI
    "tensorflow", "pytorch", "machine learning", "deep learning", "neural network",
    "computer vision", "nlp", "chatbot",
    # Hardware
    "raspberry pi", "arduino", "esp32", "fpga", "risc-v, riscv", "robotics", "drone",
    "3d printing",
    # Crypto and security
    "blockchain", "bitcoin", "ethereum", "cryptography", "malware",
    # Mobile and desktop
    "android", "ios", "flutter", "react native", "electron",
    # Tools and graphics
    "vim", "emacs", "vscode", "compiler", "webassembly, wasm", "opengl", "vulkan", "godot",
)


def build_reference(con: duckdb.DuckDBPyConnection, terms: tuple[str, ...], path: Path,
                    start: date = FIRST_MONTH, end: date = LAST_MONTH) -> int:
    """Write one row per term per month to `path`, stamped with the data's build IDs.

    Also writes each term's new and kept repos per start year to reference_cohort.parquet
    next to it (Repos that stuck). Returns the number of monthly rows written.
    """
    rows, cohorts = [], []
    for term in terms:
        left_out = search(term, start, end, con)
        included = search(term, start, end, con, include_automated=True)
        for month, month_all in zip(left_out.months, included.months):
            rows.append((term, month.month, month.hn_stories, month.hn_avg, month.gh_avg,
                         month_all.gh_avg))
        cohorts += [(term, c.year, c.new_repos, c.kept) for c in left_out.cohorts]
    builds = dict(con.execute("SELECT file_group, any_value(build_id) FROM build_ids "
                              "GROUP BY file_group").fetchall())
    out = duckdb.connect()
    out.execute("CREATE TABLE r (term VARCHAR, month DATE, hn_stories BIGINT, hn_avg DOUBLE, "
                "gh_avg DOUBLE, gh_avg_all DOUBLE)")
    out.executemany("INSERT INTO r VALUES (?, ?, ?, ?, ?, ?)", rows)
    # Build IDs come from our own files (hex IDs), never from users.
    kv = (f"KV_METADATA {{hn_build_id: '{builds['hn_stories']}', "
          f"gh_build_id: '{builds['gh_repo_names']}'}}")
    out.execute(f"COPY r TO {sql_path(path)} (FORMAT parquet, {kv})")
    out.execute("CREATE TABLE c (term VARCHAR, year INTEGER, new_repos BIGINT, kept BIGINT)")
    if cohorts:
        out.executemany("INSERT INTO c VALUES (?, ?, ?, ?)", cohorts)
    out.execute(f"COPY c TO {sql_path(path.with_name(REFERENCE_COHORT_FILE))} "
                f"(FORMAT parquet, {kv})")
    return len(rows)


def main() -> None:
    """Build the market file from the local data and report its size."""
    rows = build_reference(open_data(), REFERENCE_TERMS, REFERENCE_PATH)
    print(f"{REFERENCE_PATH}: {rows:,} rows, {len(REFERENCE_TERMS)} terms")


if __name__ == "__main__":
    main()
