"""Shared pytest fixtures."""

from __future__ import annotations

import duckdb
import pytest


@pytest.fixture
def write_parquet():
    """Write rows to a Parquet file with an explicit schema, via DuckDB."""

    def _write(path, schema: str, rows) -> None:
        con = duckdb.connect()
        con.execute(f"CREATE TABLE t ({schema})")
        rows = list(rows)
        if rows:
            placeholders = ", ".join(["?"] * len(rows[0]))
            con.executemany(f"INSERT INTO t VALUES ({placeholders})", rows)
        con.execute(f"COPY t TO '{path}' (FORMAT parquet)")

    return _write
