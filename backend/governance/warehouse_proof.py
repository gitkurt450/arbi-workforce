"""
warehouse_proof.py — evidence that the warehouse is real.

THE PROBLEM THIS SOLVES

A screenshot proves nothing. A "Connected to BigQuery" label proves nothing.
Both are as easy to fabricate as mock data — and a sceptical reviewer knows it.

What cannot be fabricated is BigQuery **describing itself**. This module asks
the warehouse for its own metadata: table storage sizes, physical row counts,
last-modified timestamps, and recent job history. None of that exists in a
static file, and none of it can be produced by a local database.

WHY THIS IS CREDIBLE EVEN THOUGH THE OUTPUT IS JUST TEXT

The code is public. A reviewer can read exactly which queries run — they are
plain `INFORMATION_SCHEMA` selects — and then run them themselves. The claim
being made is not "trust this output"; it is "here is the query, run it".

Three signals in particular are hard to fake convincingly together:

  1. Job IDs change on every execution and follow BigQuery's own format.
  2. Bytes scanned scale with actual table size — a fabricated number would
     not match the storage figures reported separately.
  3. Latency is 300-2000 ms for BigQuery versus 1-50 ms for local DuckDB.
     That gap is visible and consistent.

Running locally, this module reports honestly that no warehouse is in use.
Overstating would defeat the entire purpose.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class TableFact:
    """Physical storage facts for one table, reported by the warehouse."""
    table: str
    rows: int | None = None
    bytes_stored: int | None = None
    last_modified: str | None = None
    table_type: str | None = None

    @property
    def mb(self) -> float | None:
        return round(self.bytes_stored / 1_048_576, 3) if self.bytes_stored else None

    def as_dict(self) -> dict:
        return {"table": self.table, "rows": self.rows,
                "bytes_stored": self.bytes_stored, "mb": self.mb,
                "last_modified": self.last_modified, "table_type": self.table_type}


@dataclass
class JobFact:
    """One query job, as recorded by BigQuery itself."""
    job_id: str
    creation_time: str
    total_bytes_processed: int | None
    total_slot_ms: int | None
    cache_hit: bool | None
    statement_type: str | None = None

    def as_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "creation_time": self.creation_time,
            "bytes_processed": self.total_bytes_processed,
            "slot_ms": self.total_slot_ms,
            "cache_hit": self.cache_hit,
            "statement_type": self.statement_type,
        }


@dataclass
class WarehouseProof:
    """Everything the warehouse says about itself."""
    backend: str
    is_warehouse: bool
    project: str | None = None
    dataset: str | None = None
    location: str | None = None
    checked_at: str = ""
    tables: list[TableFact] = field(default_factory=list)
    jobs: list[JobFact] = field(default_factory=list)
    live_query: dict | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def total_rows(self) -> int:
        return sum(t.rows or 0 for t in self.tables)

    @property
    def total_mb(self) -> float:
        return round(sum(t.bytes_stored or 0 for t in self.tables) / 1_048_576, 2)

    def as_dict(self) -> dict:
        return {
            "backend": self.backend,
            "is_warehouse": self.is_warehouse,
            "project": self.project,
            "dataset": self.dataset,
            "location": self.location,
            "checked_at": self.checked_at,
            "table_count": len(self.tables),
            "total_rows": self.total_rows,
            "total_mb": self.total_mb,
            "tables": [t.as_dict() for t in self.tables],
            "jobs": [j.as_dict() for j in self.jobs],
            "live_query": self.live_query,
            "notes": self.notes,
        }

    def summary(self) -> str:
        if not self.is_warehouse:
            return (f"Running on {self.backend} (local). "
                    f"No warehouse execution to report — and none is claimed.")
        return (f"BigQuery · {self.project}.{self.dataset} · {self.location} · "
                f"{len(self.tables)} tables · {self.total_rows:,} rows · "
                f"{self.total_mb:,.1f} MB")


# ---------------------------------------------------------------------------
class ProofCollector:
    """Asks the warehouse to describe itself."""

    def __init__(self, connection=None):
        self._cm = connection

    @property
    def cm(self):
        if self._cm is None:
            from backend.data_platform.connection import get_connection
            self._cm = get_connection()
        return self._cm

    # ------------------------------------------------------------------
    def collect(self, sample_tables: int = 12,
                recent_jobs: int = 5) -> WarehouseProof:
        cm = self.cm
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if getattr(cm, "backend", "duckdb") != "bigquery":
            return WarehouseProof(
                backend=cm.backend, is_warehouse=False, checked_at=now,
                notes=[
                    "Running against local DuckDB. Job IDs, slot time and "
                    "storage metadata do not exist here.",
                    "This is reported rather than hidden: the platform should "
                    "never overstate what it did.",
                ],
            )

        s = cm.settings.bigquery
        proof = WarehouseProof(
            backend="bigquery", is_warehouse=True, project=s.project,
            dataset=s.dataset, location=s.location, checked_at=now,
        )

        self._collect_storage(proof, sample_tables)
        self._collect_jobs(proof, recent_jobs)
        self._run_live_query(proof)
        return proof

    # ------------------------------------------------------------------
    def _collect_storage(self, proof: WarehouseProof, limit: int) -> None:
        """
        Physical storage facts, straight from BigQuery's own catalogue.

        Row counts here come from storage metadata, not from a COUNT(*) — they
        are what the warehouse believes it is holding on disk.
        """
        sql = f"""
            SELECT table_name, row_count, size_bytes
            FROM `{proof.project}.{proof.dataset}.__TABLES__`
            WHERE row_count > 0
            ORDER BY size_bytes DESC
            LIMIT {int(limit)}
        """
        try:
            for r in self.cm.query(sql):
                proof.tables.append(TableFact(
                    table=r["table_name"], rows=r.get("row_count"),
                    bytes_stored=r.get("size_bytes"),
                ))
        except Exception as e:                       # noqa: BLE001
            proof.notes.append(f"storage metadata unavailable: {str(e)[:120]}")

        # last-modified timestamps come from a different view
        sql_meta = f"""
            SELECT table_name, table_type,
                   FORMAT_TIMESTAMP('%Y-%m-%d %H:%M:%S', creation_time) AS created
            FROM `{proof.project}.{proof.dataset}.INFORMATION_SCHEMA.TABLES`
        """
        try:
            meta = {r["table_name"]: r for r in self.cm.query(sql_meta)}
            for t in proof.tables:
                if t.table in meta:
                    t.table_type = meta[t.table].get("table_type")
                    t.last_modified = meta[t.table].get("created")
        except Exception as e:                       # noqa: BLE001
            proof.notes.append(f"table metadata unavailable: {str(e)[:120]}")

    # ------------------------------------------------------------------
    def _collect_jobs(self, proof: WarehouseProof, limit: int) -> None:
        """
        Recent query jobs, as recorded by BigQuery.

        This is the strongest single signal available: the warehouse reporting
        its own execution history. It requires the caller to have permission to
        read job metadata, which not every account has — hence the fallback.
        """
        sql = f"""
            SELECT job_id,
                   FORMAT_TIMESTAMP('%Y-%m-%d %H:%M:%S', creation_time) AS created,
                   total_bytes_processed, total_slot_ms, cache_hit, statement_type
            FROM `region-{proof.location.lower()}`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
            WHERE job_type = 'QUERY'
              AND state = 'DONE'
              AND creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 DAY)
            ORDER BY creation_time DESC
            LIMIT {int(limit)}
        """
        try:
            for r in self.cm.query(sql):
                proof.jobs.append(JobFact(
                    job_id=r["job_id"], creation_time=r["created"],
                    total_bytes_processed=r.get("total_bytes_processed"),
                    total_slot_ms=r.get("total_slot_ms"),
                    cache_hit=r.get("cache_hit"),
                    statement_type=r.get("statement_type"),
                ))
        except Exception as e:                       # noqa: BLE001
            proof.notes.append(
                "job history unavailable — this usually means the account "
                f"lacks bigquery.jobs.listAll. Detail: {str(e)[:100]}"
            )

    # ------------------------------------------------------------------
    def _run_live_query(self, proof: WarehouseProof) -> None:
        """
        Execute one query right now and report its metadata.

        The value here is repeatability: run it twice and the job ID changes,
        while a static fixture cannot.
        """
        sql = (f"SELECT COUNT(*) AS headcount "
               f"FROM `{proof.project}.{proof.dataset}.dim_employee` "
               f"WHERE is_active")
        try:
            rows, meta = self.cm.query_with_metadata(sql)
            proof.live_query = {
                "sql": sql,
                "result": rows[0] if rows else None,
                **meta.as_dict(),
            }
        except Exception as e:                       # noqa: BLE001
            proof.notes.append(f"live query failed: {str(e)[:120]}")


_collector: ProofCollector | None = None


def get_proof(**kwargs) -> WarehouseProof:
    global _collector
    if _collector is None:
        _collector = ProofCollector()
    return _collector.collect(**kwargs)
