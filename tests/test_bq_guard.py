"""Tests for the BigQuery cost guard. Uses a fake client, so nothing hits BigQuery."""

from __future__ import annotations

import pytest

from pipeline.bq_guard import (
    GIB,
    TIB,
    CostLimitError,
    Estimate,
    NotApprovedError,
    run_query,
)


class FakeJob:
    def __init__(self, bytes_processed: int) -> None:
        self.total_bytes_processed = bytes_processed

    def result(self) -> str:
        return "rows"


class FakeClient:
    """Records every job config it receives instead of calling BigQuery."""

    def __init__(self, bytes_processed: int) -> None:
        self.bytes_processed = bytes_processed
        self.configs = []

    def query(self, sql, job_config):
        self.configs.append(job_config)
        return FakeJob(self.bytes_processed)


def test_cost_is_6_25_per_tib():
    assert Estimate(TIB).cost_usd == pytest.approx(6.25)


def test_over_cap_is_refused_after_dry_run_only():
    client = FakeClient(bytes_processed=2 * TIB)
    with pytest.raises(CostLimitError):
        run_query("SELECT 1", approved=True, max_bytes_billed=TIB, client=client)
    assert [c.dry_run for c in client.configs] == [True]


def test_unapproved_query_is_not_run():
    client = FakeClient(bytes_processed=GIB)
    with pytest.raises(NotApprovedError):
        run_query("SELECT 1", client=client)
    assert [c.dry_run for c in client.configs] == [True]


def test_approved_query_sends_byte_cap_to_bigquery():
    client = FakeClient(bytes_processed=GIB)
    assert run_query("SELECT 1", approved=True, max_bytes_billed=10 * GIB, client=client) == "rows"
    dry, real = client.configs
    assert dry.dry_run is True
    assert not real.dry_run
    assert real.maximum_bytes_billed == 10 * GIB


def test_destination_writes_to_table_and_never_overwrites():
    client = FakeClient(bytes_processed=GIB)
    run_query(
        "SELECT 1",
        approved=True,
        destination="hn-github-chatter-tracker.gh_index.repo_month_raw",
        client=client,
    )
    real = client.configs[-1]
    assert real.destination.table_id == "repo_month_raw"
    assert real.write_disposition == "WRITE_EMPTY"
