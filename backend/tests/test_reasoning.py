"""
test_reasoning.py — pengujian LLM Gateway & validator jawaban.

Inti pengujiannya: membuktikan bahwa halusinasi TERDETEKSI, bukan berharap
model tidak berhalusinasi.
"""
from __future__ import annotations

import pytest

from backend.evidence.evidence import Evidence, EvidencePackage
from backend.reasoning.gateway import (
    INSTRUKSI,
    LLMGateway,
    PenyediaMock,
    buat_penyedia,
)
from backend.reasoning.validator import _normalkan, validasi_jawaban


@pytest.fixture
def paket():
    p = EvidencePackage(pertanyaan="Berapa yang berisiko keluar?", maksud="retensi")
    p.tambah(Evidence(id="E1", pernyataan="Attrition sukarela", nilai=0.131,
                      sumber="voluntary_attrition", lapisan="mart",
                      jenis="skalar", grain="organisasi",
                      aditivitas="non-additive",
                      catatan="JANGAN dirata-ratakan antar departemen"))
    p.tambah(Evidence(id="E2", pernyataan="Karyawan berisiko tinggi", nilai=153,
                      sumber="high_risk_count", lapisan="mart",
                      jenis="skalar", grain="organisasi"))
    p.tambah(Evidence(id="E3", pernyataan="Attrition per departemen",
                      nilai=[("IT Internal", 0.157), ("Sales", 0.112)],
                      sumber="attrition_by_department", lapisan="mart",
                      jenis="seri", grain="departemen"))
    return p


# -------------------------------------------------------- normalisasi angka
@pytest.mark.parametrize("teks, harapan", [
    ("13,1", 13.1),           # koma desimal
    ("0.157", 0.157),         # REGRESI: pernah salah dibaca 157
    ("3.360", 3360.0),        # titik ribuan
    ("46.900.318", 46900318.0),
    ("0,110", 0.11),
])
def test_normalisasi_angka(teks, harapan):
    assert _normalkan(teks) == pytest.approx(harapan)


# ------------------------------------------------------------- validasi
def test_jawaban_jujur_diterima(paket):
    h = validasi_jawaban(
        "Attrition sukarela 13,1% [E1] dengan 153 karyawan berisiko [E2].", paket)
    assert h.layak
    assert h.sitasi_dipakai == ["E1", "E2"]


def test_angka_karangan_ditolak(paket):
    h = validasi_jawaban(
        "Attrition kita 24,7% [E1] dengan 892 karyawan berisiko [E2].", paket)
    assert not h.layak
    assert "24,7%" in h.angka_tak_terlacak
    assert "892" in h.angka_tak_terlacak


def test_sitasi_palsu_ditolak(paket):
    h = validasi_jawaban("Attrition 13,1% [E1] dan hal lain [E99].", paket)
    assert not h.layak
    assert any("E99" in t.pesan for t in h.galat)


def test_jawaban_tanpa_sitasi_ditolak(paket):
    """Ketertelusuran adalah syarat, bukan hiasan."""
    h = validasi_jawaban("Attrition sukarela mencapai 13,1%.", paket)
    assert not h.layak
    assert any("sitasi" in t.pesan for t in h.galat)


def test_nilai_dari_seri_dikenali(paket):
    """0,157 ada di dalam seri E3 — harus diterima."""
    h = validasi_jawaban("Tertinggi IT Internal dengan 0.157 [E3].", paket)
    assert h.layak, h.ringkas()


def test_rasio_boleh_disebut_sebagai_persen(paket):
    """0,131 di bukti sah disebut 13,1% di jawaban."""
    h = validasi_jawaban("Attrition 13,1% [E1].", paket)
    assert h.layak


def test_bilangan_kecil_dan_tahun_diabaikan(paket):
    h = validasi_jawaban("Ada 3 opsi yang disiapkan pada 2025 [E1].", paket)
    assert h.layak, h.ringkas()


def test_bagian_peringatan_tidak_divalidasi(paket):
    """Kutipan metadata bukan klaim — angkanya tidak boleh dianggap halusinasi."""
    jawaban = ("Attrition 13,1% [E1].\n\n"
               "Perlu diperhatikan:\n"
               "- memakai seluruh 4.000 karyawan menghasilkan 0,110")
    h = validasi_jawaban(jawaban, paket)
    assert h.layak, h.ringkas()


def test_peringatan_non_additive_muncul(paket):
    h = validasi_jawaban("Rata-rata voluntary_attrition 13,1% [E1].", paket)
    assert any(t.jenis == "larangan" for t in h.peringatan)


# --------------------------------------------------------------- gateway
def test_prompt_memuat_instruksi_dan_bukti(paket):
    prompt = LLMGateway.bangun_prompt(paket)
    assert "do not invent" in prompt.lower()
    assert "[E1:" in prompt
    assert "USAGE WARNINGS" in prompt


def test_prompt_tidak_memuat_sql(paket):
    """LLM tidak boleh melihat SQL sama sekali."""
    prompt = LLMGateway.bangun_prompt(paket).upper()
    for kata in ("SELECT ", "FROM DIM_", "FROM FACT_", "JOIN "):
        assert kata not in prompt, f"prompt bocor SQL: {kata}"


def test_mock_menghasilkan_jawaban_bersitasi(paket):
    g = LLMGateway(penyedia=PenyediaMock())
    j = g.jawab(paket)
    assert j.penyedia == "mock"
    assert "[E1:" in j.teks
    assert j.layak, j.validasi.ringkas()


def test_mock_tidak_pernah_berhalusinasi(paket):
    """Karena menyalin langsung dari bukti, mock selalu lolos validasi."""
    j = LLMGateway(penyedia=PenyediaMock()).jawab(paket)
    assert not j.validasi.angka_tak_terlacak


def test_paket_kosong_ditangani(paket):
    kosong = EvidencePackage(pertanyaan="?", maksud="ikhtisar")
    j = LLMGateway(penyedia=PenyediaMock()).jawab(kosong)
    assert "could not be assembled" in j.teks.lower()
    assert "evidence package is empty" in j.catatan


def test_penyedia_gagal_turun_kelas_ke_mock(paket):
    """Kegagalan penyedia tidak boleh menggagalkan seluruh permintaan."""
    class PenyediaRusak:
        nama = "rusak"
        def hasilkan(self, prompt):          # noqa: ARG002
            raise RuntimeError("koneksi ditolak")

    j = LLMGateway(penyedia=PenyediaRusak()).jawab(paket)
    assert j.penyedia == "mock (cadangan)"
    assert any("gagal" in c for c in j.catatan)
    assert "[E1:" in j.teks                  # jawaban tetap berguna


def test_pemilihan_penyedia_dari_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert buat_penyedia().nama == "mock"
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    assert buat_penyedia().nama == "ollama"


def test_penyedia_tak_dikenal_ditolak():
    with pytest.raises(ValueError, match="tidak dikenal"):
        buat_penyedia("penyedia_asing")


def test_instruksi_menegaskan_aturan_kunci():
    for frasa in ("ONLY", "citation", "non-additive", "invent"):
        assert frasa.lower() in INSTRUKSI.lower()
