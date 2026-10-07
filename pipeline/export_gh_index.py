"""Export the GitHub index from BigQuery to local Parquet (one-time, Week 1).

Run after build_gh_index. Steps, in order:
    python -m pipeline.export_gh_index export    # bucket + BigQuery export (free)
    python -m pipeline.export_gh_index download  # shards -> data/raw/
    python -m pipeline.export_gh_index merge     # shards -> data/*.parquet
    python -m pipeline.export_gh_index cleanup   # delete bucket and BigQuery tables
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import duckdb
from google.cloud import bigquery

from pipeline.bq_guard import PROJECT_ID, get_client
from pipeline.build_gh_names import build_names

BUCKET = f"gs://{PROJECT_ID}-export"
DATASET = f"{PROJECT_ID}.gh_index"
DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"

# BigQuery table -> local Parquet name (also the shard folder name)
TABLES = {"repo_month": "gh_repo_month", "totals": "gh_totals"}


def gcloud(*args: str) -> None:
    """Run a gcloud command, stopping on any error.

    Turns off sliced downloads: on macOS (Oct 2026) the slices kept failing
    and retrying, so the download hung with no error. Whole-file downloads ran
    at ~60 MiB/s.
    """
    env = {**os.environ, "CLOUDSDK_STORAGE_SLICED_OBJECT_DOWNLOAD_THRESHOLD": "0"}
    subprocess.run(["gcloud", *args], check=True, env=env)


def export() -> None:
    """Create the bucket and export each table as sharded Parquet. Free."""
    gcloud("storage", "buckets", "create", BUCKET, "--location=US")
    client = get_client()
    config = bigquery.ExtractJobConfig(
        destination_format=bigquery.DestinationFormat.PARQUET,
        compression=bigquery.Compression.ZSTD,
    )
    for table, name in TABLES.items():
        uri = f"{BUCKET}/{name}/part-*.parquet"
        client.extract_table(f"{DATASET}.{table}", uri, job_config=config).result()
        print(f"Exported {table} -> {uri}")


def download() -> None:
    """Copy every shard from the bucket into data/raw/."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name in TABLES.values():
        gcloud("storage", "cp", "-r", f"{BUCKET}/{name}", str(RAW_DIR))


def merge() -> None:
    """Merge each table's shards into one Parquet file in data/."""
    for name in TABLES.values():
        out = DATA_DIR / f"{name}.parquet"
        duckdb.sql(
            f"COPY (SELECT * FROM read_parquet('{RAW_DIR / name}/*.parquet') "
            f"ORDER BY month) TO '{out}' (FORMAT parquet, COMPRESSION zstd)"
        )
        rows = duckdb.sql(f"SELECT COUNT(*) FROM '{out}'").fetchone()[0]
        print(f"{out}: {rows:,} rows, {out.stat().st_size / 2**20:,.0f} MiB")
    build_names(DATA_DIR / "gh_repo_month.parquet", DATA_DIR / "gh_repo_names.parquet",
                DATA_DIR / "gh_name_month.parquet")
    print("Rebuilt the GitHub search files")


def cleanup() -> None:
    """Delete the bucket and all BigQuery tables in the gh_index dataset."""
    gcloud("storage", "rm", "-r", BUCKET)
    client = get_client()
    for table in client.list_tables(DATASET):
        client.delete_table(table)
        print(f"Deleted {DATASET}.{table.table_id}")


STEPS = {"export": export, "download": download, "merge": merge, "cleanup": cleanup}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STEPS:
        sys.exit(f"Usage: python -m pipeline.export_gh_index {{{'|'.join(STEPS)}}}")
    STEPS[sys.argv[1]]()
