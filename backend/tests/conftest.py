"""
conftest.py — utilitas bersama untuk pengujian.

MASALAH YANG DISELESAIKAN:
Tes yang membutuhkan database lokal sebelumnya hanya memeriksa apakah file
`helios.duckdb` ADA. Padahal file itu bisa ada tetapi USANG — dibangun sebelum
model baru ditambahkan. Akibatnya tes GAGAL dengan pesan membingungkan
("Table dim_skill does not exist") padahal yang benar adalah DILEWATI, karena
memang tidak ada yang bisa diuji.

Fungsi di bawah memeriksa keberadaan tabel yang dibutuhkan, bukan sekadar
keberadaan file.
"""
from __future__ import annotations

from pathlib import Path

import pytest

DB = Path(__file__).resolve().parents[2] / "helios.duckdb"


def duckdb_tersedia() -> bool:
    try:
        import duckdb  # noqa: F401
        return True
    except ImportError:
        return False


def _tabel_ada(*nama_tabel: str) -> bool:
    """Periksa apakah tabel yang dibutuhkan benar-benar ada di database lokal."""
    if not DB.exists() or not duckdb_tersedia():
        return False
    try:
        import duckdb
        con = duckdb.connect(str(DB), read_only=True)
        ada = {r[0] for r in con.execute(
            "SELECT table_name FROM information_schema.tables"
        ).fetchall()}
        con.close()
        return all(t in ada for t in nama_tabel)
    except Exception:                              # noqa: BLE001
        return False


def butuh_tabel(*nama_tabel: str):
    """
    Penanda lewati-bila-tidak-siap.

        @butuh_tabel("dim_skill", "fact_skill_gap")
        def test_sesuatu(): ...
    """
    kurang = [t for t in nama_tabel if not _tabel_ada(t)]
    return pytest.mark.skipif(
        bool(kurang) or not _tabel_ada(*nama_tabel),
        reason=(
            "database lokal belum siap. Jalankan:\n"
            "    python scripts/load_raw.py && dbt build\n"
            f"(tabel yang dibutuhkan: {', '.join(nama_tabel)})"
        ),
    )


def tabel_yang_dirujuk(*nama_metrik: str) -> set[str]:
    """
    Kumpulkan tabel yang dirujuk sekumpulan metrik, dengan membaca SQL-nya.

    Dipakai agar syarat lewati MENURUNKAN SENDIRI dari definisi metrik —
    sehingga penambahan mart baru tidak perlu memperbarui daftar tabel
    secara manual di setiap berkas tes.
    """
    import re
    from backend.data_platform.semantic import METRICS

    tabel: set[str] = set()
    for nama in (nama_metrik or METRICS):
        m = METRICS.get(nama)
        if m is not None:
            tabel |= set(re.findall(r"\{p\}(\w+)", m.sql))
    return tabel


def butuh_metrik(*nama_metrik: str):
    """
    Lewati bila tabel yang dibutuhkan metrik-metrik itu belum ada.

        @butuh_metrik("total_payroll_eur", "attrition_cost_total")
        def test_sesuatu(): ...

    Tanpa argumen: memeriksa SELURUH tabel yang dirujuk seluruh metrik.
    """
    tabel = sorted(tabel_yang_dirujuk(*nama_metrik))
    kurang = [t for t in tabel if not _tabel_ada(t)]
    return pytest.mark.skipif(
        bool(kurang),
        reason=(
            "database lokal belum lengkap. Jalankan:\n"
            "    python scripts/load_raw.py && dbt build\n"
            f"(tabel yang belum ada: {', '.join(kurang[:6])}"
            + (" ..." if len(kurang) > 6 else "") + ")"
        ),
    )


def butuh_semua_mart():
    """Lewati bila ada satu saja tabel mart yang belum dibangun."""
    from backend.data_platform.semantic import METRICS
    nama = [n for n, m in METRICS.items() if m.source == "mart"]
    return butuh_metrik(*nama)


# penanda umum: database dasar sudah dibangun
butuh_db = butuh_tabel("dim_employee", "fact_attrition")
