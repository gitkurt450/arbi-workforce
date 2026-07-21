"""
connection.py — lapisan koneksi. SATU-SATUNYA tempat query dieksekusi.

Backend dipilih otomatis:
    BQ_ENABLED=1  -> BigQuery  (produksi)
    selain itu    -> DuckDB    (lokal, gratis)

Lapisan di atasnya (semantic, repository, service, UI) tidak perlu tahu
mesin mana yang sedang dipakai.
"""
from __future__ import annotations

import functools
import logging
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from backend.config.settings import get_settings

log = logging.getLogger("helios.connection")


@dataclass
class QueryMetadata:
    """
    Proof-of-execution metadata for a single query.

    WHY THIS EXISTS:
    A screenshot or a "Connected to BigQuery" label can be faked. A BigQuery
    job ID, byte count and server-side duration cannot — they only exist if a
    query actually ran against the warehouse.

    Surfacing these lets a reviewer verify the architecture themselves instead
    of taking our word for it.
    """
    backend: str
    duration_ms: float
    rows: int
    job_id: str | None = None
    bytes_processed: int | None = None
    bytes_billed: int | None = None
    cache_hit: bool | None = None
    location: str | None = None
    executed_at: str = ""

    def as_dict(self) -> dict:
        return {
            "backend": self.backend,
            "job_id": self.job_id,
            "bytes_processed": self.bytes_processed,
            "bytes_billed": self.bytes_billed,
            "cache_hit": self.cache_hit,
            "location": self.location,
            "duration_ms": round(self.duration_ms, 1),
            "rows": self.rows,
            "executed_at": self.executed_at,
        }

    @property
    def is_warehouse_query(self) -> bool:
        """True only when the query ran against BigQuery, not a local file."""
        return self.backend == "bigquery" and self.job_id is not None


def retry(times: int = 3, backoff: float = 0.2):
    """Ulangi pemanggilan bila gagal — jaringan cloud kadang putus sesaat."""
    def deco(fn):
        @functools.wraps(fn)
        def wrap(*a, **kw):
            terakhir = None
            for percobaan in range(times):
                try:
                    return fn(*a, **kw)
                except Exception as e:               # noqa: BLE001
                    terakhir = e
                    if percobaan < times - 1:
                        time.sleep(backoff * (2 ** percobaan))
            raise terakhir
        return wrap
    return deco


class ConnectionManager:
    """Singleton: satu koneksi dipakai bersama seluruh aplikasi."""

    _instance: "ConnectionManager | None" = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init()
        return cls._instance

    def _init(self) -> None:
        self.settings = get_settings()
        self.backend = "bigquery" if self.settings.bigquery.enabled else "duckdb"
        self._bq = None
        self._duck = None
        # riwayat eksekusi terakhir — dipakai halaman Data Trust
        self._history: deque[QueryMetadata] = deque(maxlen=20)

    # ---------------------------------------------------------------
    def authenticate(self):
        if self.backend == "bigquery":
            from google.cloud import bigquery
            s = self.settings.bigquery
            self._bq = bigquery.Client(project=s.project, location=s.location)
            log.info("terhubung ke BigQuery %s.%s (%s)", s.project, s.dataset, s.location)
            return self._bq

        import duckdb
        path = self.settings.duckdb.path
        if path != ":memory:" and not Path(path).exists():
            raise FileNotFoundError(
                f"{path} belum ada. Jalankan dulu:\n"
                f"  python scripts/load_raw.py && dbt build"
            )
        self._duck = duckdb.connect(path, read_only=True)
        log.info("terhubung ke DuckDB %s", path)
        return self._duck

    @property
    def connection(self):
        if self.backend == "bigquery":
            return self._bq or self.authenticate()
        return self._duck or self.authenticate()

    # ---------------------------------------------------------------
    @retry(times=3, backoff=0.2)
    def query(self, sql: str) -> list[dict]:
        """Jalankan query baca, kembalikan list[dict]."""
        rows, _ = self.query_with_metadata(sql)
        return rows

    @retry(times=3, backoff=0.2)
    def query_with_metadata(self, sql: str) -> tuple[list[dict], QueryMetadata]:
        """
        Jalankan query dan kembalikan hasilnya BESERTA bukti eksekusinya.

        Untuk BigQuery, metadata memuat job ID, byte terpindai, dan status
        cache — nilai yang hanya ada bila kueri benar-benar dijalankan di
        gudang data.
        """
        t0 = time.time()
        conn = self.connection
        meta = QueryMetadata(
            backend=self.backend, duration_ms=0.0, rows=0,
            executed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )

        if self.backend == "bigquery":
            job = conn.query(sql)
            rows = [dict(r) for r in job.result()]
            meta.job_id = job.job_id
            meta.bytes_processed = job.total_bytes_processed
            meta.bytes_billed = job.total_bytes_billed
            meta.cache_hit = job.cache_hit
            meta.location = job.location or self.settings.bigquery.location
        else:
            cur = conn.execute(sql)
            kolom = [d[0] for d in cur.description]
            rows = [dict(zip(kolom, r)) for r in cur.fetchall()]

        meta.rows = len(rows)
        meta.duration_ms = (time.time() - t0) * 1000
        self._history.append(meta)

        log.info("query ok · %d baris · %.1f ms%s",
                 meta.rows, meta.duration_ms,
                 f" · job {meta.job_id}" if meta.job_id else "")
        return rows, meta

    # ---------------------------------------------------------------
    @property
    def last_query(self) -> QueryMetadata | None:
        return self._history[-1] if self._history else None

    def query_history(self, limit: int = 10) -> list[QueryMetadata]:
        return list(self._history)[-limit:][::-1]

    def execution_proof(self) -> dict:
        """
        Ringkasan bukti eksekusi untuk halaman Data Trust.

        Bila backend BigQuery, memuat job ID yang dapat diperiksa reviewer.
        """
        riwayat = self.query_history(10)
        dari_gudang = [m for m in riwayat if m.is_warehouse_query]
        return {
            "backend": self.backend,
            "queries_recorded": len(riwayat),
            "warehouse_queries": len(dari_gudang),
            "total_bytes_processed": sum(m.bytes_processed or 0 for m in dari_gudang),
            "last": self.last_query.as_dict() if self.last_query else None,
            "recent": [m.as_dict() for m in riwayat],
        }

    def health(self) -> dict:
        try:
            self.connection
            terhubung = True
        except Exception as e:                        # noqa: BLE001
            terhubung = False
            log.warning("koneksi gagal: %s", e)
        info = {"backend": self.backend, "terhubung": terhubung}
        if self.backend == "bigquery":
            s = self.settings.bigquery
            info |= {"project": s.project, "dataset": s.dataset, "location": s.location}
        else:
            info |= {"path": self.settings.duckdb.path}
        return info

    @classmethod
    def reset(cls) -> None:
        """Dipakai pengujian."""
        cls._instance = None


def get_connection() -> ConnectionManager:
    return ConnectionManager()
