"""
test_execution_proof.py — query execution metadata.

WHY THIS MATTERS:
A reviewer cannot verify from a screenshot whether an application really
queries a data warehouse. A BigQuery job ID, byte count and server-side
duration can only exist if a query actually ran.

These tests make sure that metadata is captured faithfully, and — just as
importantly — that a local DuckDB query is never mistaken for a warehouse one.
"""
from __future__ import annotations

import pytest

from backend.data_platform.connection import QueryMetadata
from backend.tests.conftest import butuh_tabel

needs_db = butuh_tabel("dim_employee")


# ------------------------------------------------------------- structure
def test_local_query_is_not_marked_as_warehouse():
    """A DuckDB query must never be presented as proof of BigQuery usage."""
    m = QueryMetadata(backend="duckdb", duration_ms=12.3, rows=1)
    assert not m.is_warehouse_query


def test_warehouse_query_requires_a_job_id():
    """Backend alone is not proof — a real job ID must be present."""
    tanpa_job = QueryMetadata(backend="bigquery", duration_ms=5, rows=1)
    assert not tanpa_job.is_warehouse_query

    dengan_job = QueryMetadata(backend="bigquery", duration_ms=5, rows=1,
                               job_id="bquxjob_1a2b3c")
    assert dengan_job.is_warehouse_query


def test_metadata_serialises_all_proof_fields():
    m = QueryMetadata(backend="bigquery", duration_ms=847.2, rows=17,
                      job_id="bquxjob_5f2a1c", bytes_processed=505_856,
                      bytes_billed=10_485_760, cache_hit=False, location="EU")
    d = m.as_dict()
    for field in ("job_id", "bytes_processed", "bytes_billed",
                  "cache_hit", "location", "duration_ms", "executed_at"):
        assert field in d, f"missing proof field: {field}"
    assert d["duration_ms"] == 847.2


# --------------------------------------------------------------- capture
@needs_db
def test_query_returns_metadata():
    import os
    from pathlib import Path
    DB = Path(__file__).resolve().parents[2] / "helios.duckdb"
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    ConnectionManager.reset()

    conn = get_connection()
    rows, meta = conn.query_with_metadata(
        "SELECT COUNT(*) AS n FROM dim_employee WHERE is_active")
    assert rows[0]["n"] == 3360
    assert meta.rows == 1
    assert meta.duration_ms > 0
    assert meta.executed_at


@needs_db
def test_history_is_recorded_and_bounded():
    import os
    from pathlib import Path
    DB = Path(__file__).resolve().parents[2] / "helios.duckdb"
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    ConnectionManager.reset()

    conn = get_connection()
    for _ in range(25):
        conn.query("SELECT 1 AS x")
    assert len(conn.query_history(100)) <= 20, "history must stay bounded"
    assert conn.last_query is not None


@needs_db
def test_execution_proof_reports_zero_warehouse_queries_locally():
    """
    Running locally must report zero warehouse queries — the platform should
    never overstate what it did.
    """
    import os
    from pathlib import Path
    DB = Path(__file__).resolve().parents[2] / "helios.duckdb"
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    ConnectionManager.reset()

    conn = get_connection()
    conn.query("SELECT 1 AS x")
    proof = conn.execution_proof()
    assert proof["backend"] == "duckdb"
    assert proof["warehouse_queries"] == 0
    assert proof["queries_recorded"] >= 1
