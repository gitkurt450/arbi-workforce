"""
test_evidence.py — pengujian Evidence Engine (Lapisan 5).
"""
from __future__ import annotations

from pathlib import Path

import pytest

from backend.data_platform.cache import TTLCache
from backend.evidence.engine import EvidenceEngine, klasifikasi
from backend.evidence.evidence import Evidence, EvidencePackage
from backend.repositories.repositories import Repositories
from backend.services.services import Services
from backend.tests.test_services import SemanticTiruan

from backend.tests.conftest import DB, butuh_tabel

butuh_db = butuh_tabel('dim_employee', 'fact_attrition')




@pytest.fixture
def engine():
    sl = SemanticTiruan()
    return EvidenceEngine(Services.buat(Repositories.buat(sl), TTLCache()))


# ------------------------------------------------------------- klasifikasi
@pytest.mark.parametrize("pertanyaan, harapan", [
    ("Berapa karyawan yang berisiko keluar?",        "retensi"),
    ("Bagaimana tren headcount tahun depan?",         "perencanaan"),
    ("Di mana funnel rekrutmen bocor?",               "rekrutmen"),
    ("Skill apa yang paling perlu dilatih?",          "skill"),
    ("Bagaimana kesehatan organisasi kita?",          "organisasi"),
    ("Siapa pengganti untuk peran kepemimpinan?",     "suksesi"),
    ("Bagaimana struktur gaji kita?",                 "kompensasi"),
    ("Berikan ikhtisar tenaga kerja",                 "ikhtisar"),
    # A greeting is not an overview request. Treating it as one was the bug.
    ("Halo, apa kabar?",                              "tidak_dikenali"),
])
def test_klasifikasi_maksud(pertanyaan, harapan):
    assert klasifikasi(pertanyaan) == harapan


# ------------------------------------------------------------------ bukti
def test_evidence_menghasilkan_sitasi():
    e = Evidence(id="E1", pernyataan="Attrition", nilai=0.131,
                 sumber="voluntary_attrition", lapisan="mart",
                 jenis="skalar", grain="organisasi")
    assert e.sitasi == "[E1: voluntary_attrition · mart]"
    assert "0.131" in e.ringkas()


def test_paket_menaikkan_catatan_menjadi_peringatan():
    p = EvidencePackage(pertanyaan="?", maksud="retensi")
    p.tambah(Evidence(id="E1", pernyataan="x", nilai=1, sumber="m",
                      lapisan="mart", jenis="skalar", grain="g",
                      catatan="Do NOT average"))
    assert any("Do NOT average" in w for w in p.peringatan)


def test_keyakinan_turun_bila_ada_sumber_hilang():
    p = EvidencePackage(pertanyaan="?", maksud="retensi")
    p.tambah(Evidence(id="E1", pernyataan="x", nilai=1, sumber="m",
                      lapisan="mart", jenis="skalar", grain="g", keyakinan=1.0))
    penuh = p.keyakinan
    p.tandai_tidak_tersedia("metrik_ml", "belum ada")
    assert p.keyakinan < penuh, "paket pincang harus terlihat pincang"


def test_validasi_menolak_paket_kosong():
    layak, masalah = EvidencePackage(pertanyaan="?", maksud="ikhtisar").validasi()
    assert not layak
    assert any("tidak memuat bukti" in m for m in masalah)


def test_validasi_menolak_id_ganda():
    p = EvidencePackage(pertanyaan="?", maksud="ikhtisar")
    for _ in range(2):
        p.tambah(Evidence(id="E1", pernyataan="x", nilai=1, sumber="m",
                          lapisan="mart", jenis="skalar", grain="g"))
    layak, masalah = p.validasi()
    assert not layak
    assert any("ganda" in m for m in masalah)


def test_validasi_menolak_grain_kosong():
    p = EvidencePackage(pertanyaan="?", maksud="ikhtisar")
    p.tambah(Evidence(id="E1", pernyataan="x", nilai=1, sumber="m",
                      lapisan="mart", jenis="skalar", grain=""))
    layak, masalah = p.validasi()
    assert not layak
    assert any("grain" in m for m in masalah)


# ----------------------------------------------------------------- perakitan
def test_rakit_menghasilkan_bukti(engine):
    p = engine.rakit("Berapa karyawan yang berisiko keluar?")
    assert p.maksud == "retensi"
    assert len(p.bukti) >= 3
    layak, masalah = p.validasi()
    assert layak, masalah


def test_setiap_bukti_punya_id_unik(engine):
    p = engine.rakit("Bagaimana tren headcount?")
    ids = [e.id for e in p.bukti]
    assert len(ids) == len(set(ids))


def test_bukti_turunan_ditandai_lapisannya(engine):
    p = engine.rakit("Di mana funnel rekrutmen bocor?")
    turunan = [e for e in p.bukti if e.lapisan == "turunan"]
    assert turunan, "bukti turunan (konversi funnel) seharusnya ada"
    assert "drop-off" in turunan[0].pernyataan.lower()


def test_sumber_hilang_dicatat_bukan_disembunyikan():
    sl = SemanticTiruan()
    del sl.skalar["skill_gap_total"]
    del sl.seri["skill_gap_by_skill"]
    eng = EvidenceEngine(Services.buat(Repositories.buat(sl), TTLCache()))
    p = eng.rakit("Skill apa yang perlu dilatih?")
    assert p.sumber_tidak_tersedia, "sumber hilang harus tercatat"
    assert p.keyakinan < 1.0


def test_sumber_hilang_tidak_dicatat_ganda():
    sl = SemanticTiruan()
    del sl.skalar["skill_gap_total"]
    eng = EvidenceEngine(Services.buat(Repositories.buat(sl), TTLCache()))
    p = eng.rakit("Skill apa yang perlu dilatih?")
    awalan = [s.split(" ")[0] for s in p.sumber_tidak_tersedia]
    assert len(awalan) == len(set(awalan)), "sumber yang sama tercatat dua kali"


# --------------------------------------------------------------- untuk LLM
def test_prompt_llm_memuat_sitasi_dan_aturan(engine):
    teks = engine.rakit("Berapa karyawan yang berisiko keluar?").untuk_llm()
    assert "QUESTION:" in teks
    assert "EVIDENCE:" in teks
    assert "[E1:" in teks
    assert "RULES FOR ANSWERING" in teks
    assert "do not invent" in teks.lower()


def test_prompt_llm_menyertakan_peringatan_pemakaian(engine):
    teks = engine.rakit("Di mana funnel rekrutmen bocor?").untuk_llm()
    assert "USAGE WARNINGS" in teks
    assert "Do NOT sum across stages" in teks


def test_prompt_llm_tidak_memuat_sql(engine):
    """LLM tidak boleh melihat SQL sama sekali."""
    teks = engine.rakit("Berapa karyawan yang berisiko keluar?").untuk_llm().upper()
    for kata in ("SELECT ", "FROM DIM_", "JOIN ", "WHERE IS_ACTIVE"):
        assert kata not in teks, f"prompt bocor SQL: {kata}"


# ------------------------------------------------------------- data nyata
@butuh_db
def test_rakit_terhadap_data_nyata():
    import os
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    from backend.data_platform.semantic import SemanticLayer
    ConnectionManager.reset()
    sl = SemanticLayer(get_connection(), prefix="")
    eng = EvidenceEngine(Services.buat(Repositories.buat(sl), TTLCache()))

    p = eng.rakit("Berapa karyawan yang berisiko keluar?")
    layak, masalah = p.validasi()
    assert layak, masalah
    assert p.nilai("headcount") == 3360
    assert p.nilai("voluntary_attrition") == pytest.approx(0.131, abs=0.001)


# ============================================ declining what it cannot answer
#
# A platform that answers everything with a workforce summary is telling the
# reader it understood when it did not. These tests keep that line drawn.

@pytest.mark.parametrize("pertanyaan", [
    "where are you?",
    "what is the weather",
    "tell me a joke",
    "asdfgh",
    "",
])
def test_unrelated_questions_are_not_forced_into_an_intent(pertanyaan):
    from backend.evidence.engine import MAKSUD_TIDAK_DIKENALI, klasifikasi
    assert klasifikasi(pertanyaan) == MAKSUD_TIDAK_DIKENALI


@pytest.mark.parametrize("pertanyaan", [
    "give me an overview",
    "how are we doing overall?",
    "summary please",
])
def test_genuine_overview_requests_still_work(pertanyaan):
    """An overview is a real request — declining it would be over-correction."""
    from backend.evidence.engine import klasifikasi
    assert klasifikasi(pertanyaan) == "ikhtisar"


def test_unrecognised_question_yields_no_evidence(engine):
    """
    Regression: 'where are you?' produced a full workforce summary at 100%
    confidence — the platform claiming certainty about a question it had not
    understood.

    A question outside both the metrics and the policy documents must still
    produce nothing. Retrieval is the second test: if BM25 finds no section
    above threshold, the question really is out of scope.
    """
    p = engine.rakit("what is the capital of France?")
    assert p.kosong
    assert p.keyakinan == 0.0
    assert any("matched no metric" in s for s in p.sumber_tidak_tersedia)


def test_declining_explains_what_can_be_asked():
    from backend.evidence.engine import EvidenceEngine
    from backend.reasoning.gateway import LLMGateway, PenyediaMock
    from backend.repositories.repositories import Repositories
    from backend.services.services import Services
    from backend.data_platform.cache import TTLCache
    from backend.tests.test_services import SemanticTiruan

    eng = EvidenceEngine(Services.buat(Repositories.buat(SemanticTiruan()), TTLCache()))
    j = LLMGateway(penyedia=PenyediaMock()).jawab(eng.rakit("tell me a joke"))

    teks = j.teks.lower()
    assert "could not match" in teks
    assert "decline" in teks, "the reader should be told it is declining, not failing"
    for topik in ("retention", "hiring", "skills", "succession"):
        assert topik in teks, f"the reply should name what it can answer: {topik}"


def test_empty_warehouse_and_unknown_question_read_differently():
    """
    Two failures that look alike to the system are different to the reader:
    'I do not understand you' versus 'the data is not there'.
    """
    from backend.evidence.evidence import EvidencePackage
    from backend.reasoning.gateway import LLMGateway, PenyediaMock

    g = LLMGateway(penyedia=PenyediaMock())
    tak_dikenali = g.jawab(EvidencePackage(pertanyaan="?", maksud="tidak_dikenali"))
    kosong = g.jawab(EvidencePackage(pertanyaan="?", maksud="retensi"))

    assert tak_dikenali.teks != kosong.teks
    assert "warehouse" in kosong.teks.lower()
