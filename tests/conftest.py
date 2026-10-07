"""Shared pytest fixtures."""

from __future__ import annotations

import duckdb
import pytest


@pytest.fixture
def write_parquet():
    """Write rows to a Parquet file with an explicit schema, via DuckDB."""

    def _write(path, schema: str, rows, select: str = "*", build_id: str | None = None) -> None:
        con = duckdb.connect()
        con.execute(f"CREATE TABLE t ({schema})")
        rows = list(rows)
        if rows:
            placeholders = ", ".join(["?"] * len(rows[0]))
            con.executemany(f"INSERT INTO t VALUES ({placeholders})", rows)
        kv = f", KV_METADATA {{build_id: '{build_id}'}}" if build_id else ""
        con.execute(f"COPY (SELECT {select} FROM t) TO '{path}' (FORMAT parquet{kv})")

    return _write
