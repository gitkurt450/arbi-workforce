"""
test_semantic.py — pengujian Semantic Layer.

Dua jenis pengujian:
  1. Tanpa database  — memeriksa struktur & metadata registri metrik.
  2. Dengan database — memeriksa nilai metrik terhadap data nyata.

Jalankan:  pytest backend/tests/ -v
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from backend.data_platform.semantic import METRICS, Metric, SemanticLayer

from backend.tests.conftest import DB, butuh_semua_mart, butuh_tabel

butuh_db = butuh_tabel('dim_employee', 'fact_attrition')




# ---------------------------------------------------------------- struktur
def test_semua_metrik_punya_metadata_lengkap():
    """Setiap metrik WAJIB punya deskripsi dan grain — ini kontrak governance."""
    for nama, m in METRICS.items():
        assert isinstance(m, Metric), nama
        assert m.description.strip(), f"{nama}: deskripsi kosong"
        assert m.grain.strip(), f"{nama}: grain tidak dinyatakan"
        assert m.kind in ("scalar", "series"), nama
        assert m.additivity in ("additive", "semi-additive", "non-additive", "n/a"), nama


def test_nama_registri_cocok_dengan_field():
    for nama, m in METRICS.items():
        assert m.name == nama, f"kunci '{nama}' tidak cocok dengan m.name '{m.name}'"


def test_semua_sql_memakai_placeholder_tabel():
    """Tanpa {p}, SQL tidak akan terkualifikasi dan gagal di BigQuery."""
    for nama, m in METRICS.items():
        assert "{p}" in m.sql, f"{nama}: SQL tidak memakai placeholder {{p}}"


def test_tidak_ada_sintaks_yang_gagal_di_bigquery():
    """FILTER (WHERE ...) didukung DuckDB tetapi TIDAK oleh BigQuery."""
    for nama, m in METRICS.items():
        assert "FILTER (WHERE" not in m.sql.upper(), (
            f"{nama}: memakai FILTER (WHERE ...) — ganti dengan CASE WHEN"
        )


def test_penyebut_attrition_memakai_karyawan_aktif():
    """Regresi: penyebut yang salah menghasilkan 0,110 alih-alih 0,131."""
    sql = METRICS["voluntary_attrition"].sql
    # Checked by intent rather than by literal string: the SQL is now aliased
    # and carries a filter placeholder, but the denominator must still count
    # only active employees — the mistake this test exists to catch.
    import re
    penyebut = sql.split("NULLIF(")[1] if "NULLIF(" in sql else sql
    assert re.search(r"\bis_active\b", penyebut), (
        "the voluntary_attrition denominator must be limited to active employees"
    )
    assert "dim_employee" in penyebut, (
        "the denominator must count employees, not exits"
    )


def test_metrik_ml_ditandai_sumbernya():
    """
    Only metrics that genuinely need a trained model may be marked `ml`.

    Three deterministic calculations were once marked that way because they
    happened to be computed in the ML pipeline. That meant anyone running the
    project locally could not see them at all — the label described where the
    code lived, not what the number was.
    """
    ml = [n for n, m in METRICS.items() if m.source == "ml"]
    assert len(ml) >= 4, "metrik dari prediction store belum terdaftar"
    for nama in ml:
        assert "prediction_" in METRICS[nama].sql, (
            f"{nama} is marked `ml` but does not read a prediction store"
        )


def test_deterministic_metrics_are_not_marked_ml():
    """
    A rule is not a prediction. Marking one as such both misleads the reader
    and makes it unavailable without BigQuery ML.
    """
    for nama in ("skill_gap_total", "skill_gap_by_skill",
                 "org_risk_by_department", "skill_shortfall_ratio"):
        m = METRICS[nama]
        assert m.source == "mart", (
            f"{nama} is deterministic and must be a mart metric, not `ml`"
        )
        assert "prediction_" not in m.sql


def test_local_coverage_is_most_of_the_catalogue():
    """
    Someone cloning this repository should be able to see most of it without
    a cloud account. Only genuinely trained models may be out of reach.
    """
    mart = [n for n, m in METRICS.items() if m.source == "mart"]
    proporsi = len(mart) / len(METRICS)
    assert proporsi >= 0.85, (
        f"only {proporsi:.0%} of metrics work without BigQuery ML — "
        f"check whether any of them are deterministic and misfiled"
    )


def test_prefiks_bigquery_terbentuk_benar():
    class SettingsPalsu:
        class bigquery:
            project = "helios-workforce"
            dataset = "analytics_hr"

    class KoneksiPalsu:
        backend = "bigquery"
        settings = SettingsPalsu()

    sl = SemanticLayer(KoneksiPalsu())
    assert sl.prefix == "`helios-workforce.analytics_hr`."
    sql = sl._sql("headcount")
    assert "`helios-workforce.analytics_hr`.dim_employee" in sql


def test_metrik_tidak_dikenal_ditolak():
    from backend.exceptions import NotFoundError
    sl = SemanticLayer(connection=object(), prefix="")
    with pytest.raises(NotFoundError):
        sl._sql("metrik_yang_tidak_ada")


# ---------------------------------------------------------------- nilai
@pytest.fixture(scope="module")
def sl():
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    ConnectionManager.reset()
    return SemanticLayer(get_connection(), prefix="")


@butuh_db
def test_headcount_sesuai_data(sl):
    assert sl.scalar("headcount") == 3360


@butuh_db
def test_voluntary_attrition_sesuai_angka_headline(sl):
    """441 pengunduran diri sukarela / 3.360 karyawan aktif = 0,131."""
    assert sl.scalar("voluntary_attrition") == pytest.approx(0.131, abs=0.001)


@butuh_semua_mart()
def test_semua_metrik_mart_berjalan(sl):
    gagal = []
    for nama in sl.by_source("mart"):
        try:
            sl.metric(nama)
        except Exception as e:                       # noqa: BLE001
            gagal.append(f"{nama}: {e}")
    assert not gagal, "metrik gagal: " + " | ".join(gagal)


@butuh_db
def test_rasio_berada_di_rentang_wajar(sl):
    for nama in ("voluntary_attrition", "succession_coverage"):
        nilai = sl.scalar(nama)
        assert 0 <= nilai <= 1, f"{nama} di luar rentang [0,1]: {nilai}"


@butuh_db
def test_seri_mengembalikan_pasangan_label_nilai(sl):
    baris = sl.series("headcount_by_department")
    assert len(baris) == 17
    for label, nilai in baris:
        assert isinstance(label, str) and label
        assert nilai is not None


@butuh_db
def test_katalog_lengkap(sl):
    detail = sl.catalogue_detail()
    assert len(detail) == len(METRICS)
    assert all(d["grain"] and d["description"] for d in detail)
