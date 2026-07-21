"""
test_warehouse_proof.py — warehouse self-description.

The central guarantee under test: **the platform must never overstate what it
did.** Running on DuckDB has to report that plainly, because a proof mechanism
that inflates its own claims is worse than none at all.
"""
from __future__ import annotations

import pytest

from backend.governance.warehouse_proof import (
    JobFact,
    ProofCollector,
    TableFact,
    WarehouseProof,
)


class FakeSettings:
    class bigquery:
        project = "helios-workforce"
        dataset = "analytics_hr"
        location = "EU"


class FakeBigQuery:
    """Stands in for a BigQuery connection, returning plausible metadata."""
    backend = "bigquery"
    settings = FakeSettings()

    def __init__(self):
        self.queries: list[str] = []

    def query(self, sql):
        self.queries.append(sql)
        if "__TABLES__" in sql:
            return [{"table_name": "dim_employee", "row_count": 4000,
                     "size_bytes": 505_856},
                    {"table_name": "fact_skill_gap", "row_count": 19_244,
                     "size_bytes": 669_593}]
        if "INFORMATION_SCHEMA.TABLES" in sql:
            return [{"table_name": "dim_employee", "table_type": "BASE TABLE",
                     "created": "2026-07-20 19:19:11"}]
        if "JOBS_BY_PROJECT" in sql:
            return [{"job_id": "bquxjob_5f2a1c_18d9e", "created": "2026-07-20 19:20:00",
                     "total_bytes_processed": 505_856, "total_slot_ms": 1_240,
                     "cache_hit": False, "statement_type": "SELECT"}]
        return [{"headcount": 3360}]

    def query_with_metadata(self, sql):
        from backend.data_platform.connection import QueryMetadata
        self.queries.append(sql)
        meta = QueryMetadata(backend="bigquery", duration_ms=847.2, rows=1,
                             job_id="bquxjob_live_001", bytes_processed=505_856,
                             bytes_billed=10_485_760, cache_hit=False,
                             location="EU", executed_at="2026-07-20T19:20:00+00:00")
        return [{"headcount": 3360}], meta


class FakeDuckDB:
    backend = "duckdb"

    def query(self, sql):                            # pragma: no cover
        raise AssertionError("local backend must not be queried for proof")


# ------------------------------------------------------- honest reporting
def test_local_backend_claims_nothing():
    """The most important test here: no warehouse, no claim."""
    proof = ProofCollector(FakeDuckDB()).collect()
    assert proof.is_warehouse is False
    assert proof.backend == "duckdb"
    assert not proof.tables and not proof.jobs
    assert proof.live_query is None
    assert any("never overstate" in n for n in proof.notes)


def test_local_summary_says_so_plainly():
    proof = ProofCollector(FakeDuckDB()).collect()
    ringkas = proof.summary().lower()
    assert "local" in ringkas
    assert "none is claimed" in ringkas


# ---------------------------------------------------------- warehouse
def test_warehouse_reports_identity():
    proof = ProofCollector(FakeBigQuery()).collect()
    assert proof.is_warehouse
    assert proof.project == "helios-workforce"
    assert proof.dataset == "analytics_hr"
    assert proof.location == "EU"


def test_storage_facts_come_from_the_warehouse():
    proof = ProofCollector(FakeBigQuery()).collect()
    assert proof.tables
    dim = next(t for t in proof.tables if t.table == "dim_employee")
    assert dim.rows == 4000
    assert dim.bytes_stored == 505_856
    assert dim.mb == pytest.approx(0.482, abs=0.01)


def test_job_history_is_collected():
    proof = ProofCollector(FakeBigQuery()).collect()
    assert proof.jobs
    assert proof.jobs[0].job_id.startswith("bquxjob_")


def test_live_query_carries_job_id():
    """A job ID that changes per run is the single clearest signal."""
    proof = ProofCollector(FakeBigQuery()).collect()
    assert proof.live_query is not None
    assert proof.live_query["job_id"] == "bquxjob_live_001"
    assert proof.live_query["bytes_processed"] > 0
    assert proof.live_query["result"] == {"headcount": 3360}


def test_queries_target_information_schema():
    """
    The proof must come from BigQuery's own catalogue, not from our tables.
    Anything else would just be the platform quoting itself.
    """
    conn = FakeBigQuery()
    ProofCollector(conn).collect()
    gabungan = " ".join(conn.queries)
    assert "__TABLES__" in gabungan
    assert "INFORMATION_SCHEMA" in gabungan


def test_totals_are_aggregated():
    proof = ProofCollector(FakeBigQuery()).collect()
    assert proof.total_rows == 23_244
    assert proof.total_mb > 1.0


# ------------------------------------------------------------ resilience
def test_missing_job_permission_is_reported_not_hidden():
    """Not every account can read job history — say so rather than fail."""
    class TanpaIzinJob(FakeBigQuery):
        def query(self, sql):
            if "JOBS_BY_PROJECT" in sql:
                raise PermissionError("bigquery.jobs.listAll denied")
            return super().query(sql)

    proof = ProofCollector(TanpaIzinJob()).collect()
    assert proof.is_warehouse
    assert not proof.jobs
    assert any("job history unavailable" in n for n in proof.notes)
    assert proof.tables, "storage facts should still be collected"


def test_serialisation_includes_every_proof_field():
    d = ProofCollector(FakeBigQuery()).collect().as_dict()
    for field in ("backend", "is_warehouse", "project", "dataset", "location",
                  "checked_at", "tables", "jobs", "live_query", "total_rows"):
        assert field in d, f"missing field: {field}"


def test_dataclasses_serialise():
    assert TableFact(table="t", rows=10, bytes_stored=2048).mb == pytest.approx(0.002, abs=0.001)
    j = JobFact(job_id="x", creation_time="t", total_bytes_processed=1,
                total_slot_ms=2, cache_hit=True)
    assert j.as_dict()["cache_hit"] is True
    assert WarehouseProof(backend="duckdb", is_warehouse=False).total_rows == 0
