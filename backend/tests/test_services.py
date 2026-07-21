"""
test_services.py — pengujian Repository & Service (Lapisan 4).

Sebagian besar tes memakai Semantic Layer TIRUAN, sehingga berjalan cepat
tanpa database sama sekali. Tes yang membutuhkan data nyata ditandai terpisah.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.data_platform.cache import TTLCache
from backend.exceptions import ValidationError
from backend.repositories.repositories import Repositories
from backend.services.services import Services

from backend.tests.conftest import DB, butuh_tabel

butuh_db = butuh_tabel('dim_employee', 'fact_recruitment_funnel')




# ------------------------------------------------------------ semantic tiruan
class SemanticTiruan:
    """Semantic Layer palsu — mengembalikan nilai tetap, tanpa database."""

    def __init__(self, **timpa):
        self.panggilan: list[str] = []
        self.skalar = {
            "headcount": 3360,
            "voluntary_attrition": 0.131,
            "high_risk_count": 369,
            "succession_coverage": 1.0,
            "completed_hires": 316,
            "open_requisitions": 59,
            "skill_gap_total": 8798,
            "quality_of_hire_avg": 59.1,
            "attrition_risk_avg": 0.208,
        } | timpa.get("skalar", {})
        self.seri = {
            "headcount_trend": [("Q1-23", 3572), ("Q2-23", 3578)],
            "headcount_by_department": [("Engineering", 640), ("Operations", 1180)],
            "headcount_by_location": [("Germany", 736)],
            "recruitment_funnel": [("Applied", 1000), ("Screened", 500), ("Hired", 100)],
            "attrition_by_department": [("Engineering", 0.167)],
            "org_health_by_department": [("Engineering", 54.0)],
            "skill_gap_by_skill": [("Generative AI", 1059), ("Python", 534)],
            "learning_completion": [("Python", 0.71)],
            "headcount_forecast": [("2025-04-01", 3340)],
            "attrition_risk_by_department": [("Engineering", 0.31)],
            "org_risk_by_department": [("Engineering", 1.0)],
        } | timpa.get("seri", {})

    def scalar(self, nama):
        self.panggilan.append(nama)
        if nama not in self.skalar:
            raise KeyError(f"metrik tidak tersedia: {nama}")
        return self.skalar[nama]

    def series(self, nama):
        self.panggilan.append(nama)
        if nama not in self.seri:
            raise KeyError(f"metrik tidak tersedia: {nama}")
        return self.seri[nama]


@pytest.fixture
def svc():
    sl = SemanticTiruan()
    return Services.buat(Repositories.buat(sl), TTLCache(ttl_detik=300)), sl


# ------------------------------------------------------------------ komposisi
def test_ringkasan_menggabungkan_beberapa_metrik(svc):
    s, sl = svc
    r = s.workforce.ringkasan()
    assert r.headcount == 3360
    assert r.attrition == 0.131
    assert r.berisiko_tinggi == 369
    # beberapa metrik diambil dalam SATU panggilan service
    assert {"headcount", "voluntary_attrition", "high_risk_count"} <= set(sl.panggilan)


def test_wawasan_turunan_proporsi_berisiko(svc):
    s, _ = svc
    r = s.workforce.ringkasan()
    assert r.proporsi_berisiko == round(369 / 3360, 3) == 0.11


def test_funnel_menghitung_konversi(svc):
    s, _ = svc
    tahapan = s.recruitment.funnel()
    assert [t.tahap for t in tahapan] == ["Applied", "Screened", "Hired"]
    assert tahapan[0].konversi_dari_sebelumnya is None      # tahap pertama
    assert tahapan[1].konversi_dari_sebelumnya == 0.5       # 500/1000
    assert tahapan[2].konversi_dari_sebelumnya == 0.2       # 100/500
    assert tahapan[2].konversi_dari_awal == 0.1             # 100/1000


def test_kebocoran_terbesar_terdeteksi(svc):
    s, _ = svc
    kb = s.recruitment.ringkasan()["kebocoran_terbesar"]
    assert kb.tahap == "Hired"                              # konversi terendah 0.2


# --------------------------------------------------------------------- cache
def test_cache_mencegah_panggilan_berulang(svc):
    s, sl = svc
    s.workforce.ringkasan()
    jumlah_pertama = len(sl.panggilan)
    s.workforce.ringkasan()
    assert len(sl.panggilan) == jumlah_pertama, "panggilan kedua seharusnya dari cache"


def test_cache_kedaluwarsa_memicu_pengambilan_ulang():
    sl = SemanticTiruan()
    s = Services.buat(Repositories.buat(sl), TTLCache(ttl_detik=-1))  # langsung basi
    s.workforce.ringkasan()
    n1 = len(sl.panggilan)
    s.workforce.ringkasan()
    assert len(sl.panggilan) > n1, "cache basi seharusnya memicu pengambilan ulang"


# ----------------------------------------------------------------- validasi
def test_attrition_mustahil_ditolak():
    sl = SemanticTiruan(skalar={"voluntary_attrition": 1.4})
    s = Services.buat(Repositories.buat(sl), TTLCache())
    with pytest.raises(ValidationError):
        s.workforce.ringkasan()


def test_headcount_nol_ditolak():
    sl = SemanticTiruan(skalar={"headcount": 0})
    s = Services.buat(Repositories.buat(sl), TTLCache())
    with pytest.raises(ValidationError):
        s.workforce.ringkasan()


def test_seri_kosong_ditolak():
    sl = SemanticTiruan(seri={"headcount_trend": []})
    s = Services.buat(Repositories.buat(sl), TTLCache())
    with pytest.raises(ValidationError):
        s.workforce.ringkasan()


# --------------------------------------------------- tahan banting tanpa ML
def test_kpi_tetap_jalan_tanpa_prediction_store():
    """Metrik ML belum ada — platform harus tetap berjalan, bukan gagal total."""
    sl = SemanticTiruan()
    for nama in ("skill_gap_total", "quality_of_hire_avg"):
        del sl.skalar[nama]
    s = Services.buat(Repositories.buat(sl), TTLCache())
    kpi = s.executive.kpi()
    assert kpi["headcount"] == 3360             # metrik mart tetap ada
    assert kpi["total_skill_gap"] is None       # metrik ML kosong, bukan error
    assert kpi["kualitas_rekrutan"] is None


def test_talent_menandai_sumber_risiko():
    sl = SemanticTiruan()
    s = Services.buat(Repositories.buat(sl), TTLCache())
    assert s.talent.gambaran()["sumber_risiko"] == "model"

    del sl.skalar["attrition_risk_avg"]
    s2 = Services.buat(Repositories.buat(sl), TTLCache())
    assert s2.talent.gambaran()["sumber_risiko"] == "heuristik"


# ------------------------------------------------------------- data nyata
@pytest.fixture(scope="module")
def svc_nyata():
    import os
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    from backend.data_platform.semantic import SemanticLayer
    ConnectionManager.reset()
    sl = SemanticLayer(get_connection(), prefix="")
    return Services.buat(Repositories.buat(sl), TTLCache())


@butuh_db
def test_kpi_terhadap_data_nyata(svc_nyata):
    kpi = svc_nyata.executive.kpi()
    assert kpi["headcount"] == 3360
    assert kpi["attrition"] == pytest.approx(0.131, abs=0.001)
    assert 0 <= kpi["proporsi_berisiko"] <= 1


@butuh_db
def test_funnel_nyata_menurun(svc_nyata):
    tahapan = svc_nyata.recruitment.funnel()
    jumlah = [t.jumlah for t in tahapan]
    assert jumlah == sorted(jumlah, reverse=True), "funnel harus menurun"
