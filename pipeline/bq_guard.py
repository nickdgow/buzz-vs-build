"""Cost guard for BigQuery: dry-run first, cap bytes billed, require approval.

Every BigQuery query in this project goes through `run_query` (CLAUDE.md rule 2).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from google.cloud import bigquery

PROJECT_ID = "hn-github-chatter-tracker"
PRICE_PER_TIB_USD = 6.25
GIB = 2**30
TIB = 2**40
# Default cap of 100 GiB (about $0.61). Bigger jobs must raise it on purpose.
DEFAULT_MAX_BYTES_BILLED = 100 * GIB


class CostLimitError(RuntimeError):
    """Raised when a query would scan more bytes than its cap allows."""


class NotApprovedError(RuntimeError):
    """Raised when a query is run without explicit approval."""


@dataclass(frozen=True)
class Estimate:
    """Bytes a query would scan, and what that would cost on demand."""

    bytes_processed: int

    @property
    def cost_usd(self) -> float:
        """Cost in US dollars at the on-demand price per TiB."""
        return self.bytes_processed / TIB * PRICE_PER_TIB_USD

    def __str__(self) -> str:
        return f"{self.bytes_processed / GIB:,.2f} GiB (~${self.cost_usd:,.2f})"


def get_client() -> bigquery.Client:
    """Return a BigQuery client signed in with your gcloud login (no key files)."""
    return bigquery.Client(project=PROJECT_ID)


def dry_run(
    sql: str,
    params: list[Any] | None = None,
    client: bigquery.Client | None = None,
) -> Estimate:
    """Ask BigQuery how much a query would scan, without running it. Free."""
    client = client or get_client()
    config = bigquery.QueryJobConfig(
        dry_run=True,
        use_query_cache=False,
        query_parameters=params or [],
    )
    job = client.query(sql, job_config=config)
    return Estimate(job.total_bytes_processed)


def run_query(
    sql: str,
    *,
    approved: bool = False,
    max_bytes_billed: int = DEFAULT_MAX_BYTES_BILLED,
    params: list[Any] | None = None,
    destination: str | None = None,
    client: bigquery.Client | None = None,
) -> bigquery.table.RowIterator:
    """Dry-run a query, check it against the cap, then run it only if approved.

    If `destination` ("project.dataset.table") is given, results are saved to
    that table. It must not exist yet, so paid results are never overwritten.

    Raises CostLimitError if the estimate is over `max_bytes_billed`, and
    NotApprovedError if `approved` is False. In both cases nothing is billed.
    """
    client = client or get_client()
    estimate = dry_run(sql, params, client)
    cap = Estimate(max_bytes_billed)
    if estimate.bytes_processed > max_bytes_billed:
        raise CostLimitError(
            f"Query would scan {estimate}, over the cap of {cap}. Nothing was run."
        )
    if not approved:
        raise NotApprovedError(
            f"Query would scan {estimate} (cap {cap}). "
            "Re-run with approved=True once the owner has signed off."
        )
    config = bigquery.QueryJobConfig(
        maximum_bytes_billed=max_bytes_billed,
        query_parameters=params or [],
    )
    if destination:
        config.destination = destination
        config.write_disposition = bigquery.WriteDisposition.WRITE_EMPTY
    return client.query(sql, job_config=config).result()
