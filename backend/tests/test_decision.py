"""
test_decision.py — pengujian Decision Intelligence & Digital Twin (Lapisan 6).
"""
from __future__ import annotations

import pytest

from backend.data_platform.cache import TTLCache
from backend.decision.decision import Asumsi, DecisionEngine, Opsi
from backend.decision.digital_twin import (
    DigitalTwin,
    KeadaanSekarang,
    Skenario,
    keadaan_dari_bukti,
)
from backend.evidence.engine import EvidenceEngine
from backend.evidence.evidence import Evidence, EvidencePackage
from backend.exceptions import ValidationError
from backend.repositories.repositories import Repositories
from backend.services.services import Services
from backend.tests.test_services import SemanticTiruan


@pytest.fixture
def paket_retensi():
    sl = SemanticTiruan()
    eng = EvidenceEngine(Services.buat(Repositories.buat(sl), TTLCache()))
    return eng.rakit("Berapa karyawan yang berisiko keluar?")


@pytest.fixture
def awal():
    return KeadaanSekarang(headcount=3360, attrition_tahunan=0.131,
                           berisiko_tinggi=369, perekrutan_per_tahun=316)


# ------------------------------------------------------------------ opsi
def test_opsi_menghitung_keyakinan_dari_asumsi():
    o = Opsi(kode="A", judul="x", tindakan="y", dampak_diharapkan="z",
             dampak_tingkat="sedang", biaya_relatif="rendah", risiko="rendah",
             horizon="segera",
             asumsi=[Asumsi("a1", "dasar", 0.8), Asumsi("a2", "dasar", 0.4)])
    assert o.keyakinan == 0.6


def test_opsi_tanpa_asumsi_tidak_terlalu_percaya_diri():
    o = Opsi(kode="A", judul="x", tindakan="y", dampak_diharapkan="z",
             dampak_tingkat="sedang", biaya_relatif="rendah", risiko="rendah",
             horizon="segera")
    assert o.keyakinan == 0.5


def test_setiap_opsi_wajib_menyatakan_asumsi(paket_retensi):
    rek = DecisionEngine().susun(paket_retensi)
    assert rek.opsi
    for o in rek.opsi:
        assert o.asumsi, f"opsi {o.kode} tidak menyatakan asumsi apa pun"
        for a in o.asumsi:
            assert a.dasar.strip(), f"asumsi tanpa dasar: {a.pernyataan}"


def test_opsi_punya_kode_unik(paket_retensi):
    rek = DecisionEngine().susun(paket_retensi)
    kode = [o.kode for o in rek.opsi]
    assert len(kode) == len(set(kode))


def test_rekomendasi_mewarisi_peringatan_bukti(paket_retensi):
    rek = DecisionEngine().susun(paket_retensi)
    assert rek.peringatan, "peringatan dari paket bukti harus ikut naik"
    assert rek.keyakinan_bukti == paket_retensi.keyakinan


def test_asumsi_lemah_menurunkan_keyakinan_opsi(paket_retensi):
    """Opsi B bersandar pada hubungan yang TIDAK terlihat di data (korelasi 0,006)."""
    rek = DecisionEngine().susun(paket_retensi)
    b = next(o for o in rek.opsi if o.kode == "B")
    a = next(o for o in rek.opsi if o.kode == "A")
    assert b.keyakinan < a.keyakinan, "opsi berasumsi lemah harus kurang diyakini"


def test_maksud_tak_dikenal_tetap_menghasilkan_opsi():
    p = EvidencePackage(pertanyaan="?", maksud="entah")
    p.tambah(Evidence(id="E1", pernyataan="x", nilai=1, sumber="m",
                      lapisan="mart", jenis="skalar", grain="g"))
    rek = DecisionEngine().susun(p)
    assert rek.opsi


# ------------------------------------------------------------ digital twin
def test_simulasi_tanpa_perubahan_menghasilkan_defisit(awal):
    """440 keluar vs 316 rekrut = defisit 124 per tahun."""
    hasil = DigitalTwin().simulasi(awal, Skenario("dasar"))
    assert hasil.selisih_headcount == pytest.approx(-124, abs=1)


def test_menurunkan_attrition_menaikkan_headcount(awal):
    twin = DigitalTwin()
    dasar = twin.simulasi(awal, Skenario("dasar"))
    baik = twin.simulasi(awal, Skenario("baik", perubahan_attrition=-0.02))
    assert baik.headcount_akhir > dasar.headcount_akhir
    assert baik.keluar_dicegah > 0


def test_menaikkan_attrition_menurunkan_headcount(awal):
    twin = DigitalTwin()
    buruk = twin.simulasi(awal, Skenario("buruk", perubahan_attrition=+0.02))
    assert buruk.headcount_akhir < awal.headcount
    assert buruk.keluar_dicegah < 0


def test_attrition_tidak_bisa_negatif(awal):
    hasil = DigitalTwin().simulasi(awal, Skenario("ekstrem", perubahan_attrition=-0.99))
    assert hasil.attrition_baru == 0.0


def test_simulasi_deterministik(awal):
    twin = DigitalTwin()
    s = Skenario("uji", perubahan_attrition=-0.02)
    a = twin.simulasi(awal, s).as_dict()
    b = twin.simulasi(awal, s).as_dict()
    assert a == b, "simulasi harus deterministik — input sama, hasil sama"


def test_asumsi_selalu_dinyatakan(awal):
    hasil = DigitalTwin().simulasi(awal, Skenario("x", perubahan_attrition=-0.02))
    assert hasil.asumsi
    assert any("ASSUMPTION" in a for a in hasil.asumsi), \
        "an attrition change must be marked as an assumption, not a prediction"


def test_peringatan_defisit_perekrutan(awal):
    hasil = DigitalTwin().simulasi(awal, Skenario("dasar"))
    assert any("shortfall" in p.lower() for p in hasil.peringatan)


def test_peringatan_perekrutan_nol():
    tanpa_rekrut = KeadaanSekarang(headcount=3360, attrition_tahunan=0.131,
                                   berisiko_tinggi=0, perekrutan_per_tahun=0)
    hasil = DigitalTwin().simulasi(tanpa_rekrut, Skenario("dasar"))
    assert any("ZERO" in p for p in hasil.peringatan)


def test_peringatan_horizon_terlalu_jauh(awal):
    hasil = DigitalTwin().simulasi(awal, Skenario("jauh", horizon_tahun=5))
    assert any("two years" in p for p in hasil.peringatan)


def test_peringatan_perubahan_tidak_realistis(awal):
    hasil = DigitalTwin().simulasi(awal, Skenario("ekstrem", perubahan_attrition=-0.08))
    assert any("rarely" in p for p in hasil.peringatan)


def test_sensitivitas_menghasilkan_rentang(awal):
    hasil = DigitalTwin().sensitivitas(awal, (-0.04, 0.02), 0.01)
    assert len(hasil) == 7
    nilai = [h for _, h in hasil]
    assert nilai == sorted(nilai, reverse=True), \
        "attrition lebih rendah harus menghasilkan headcount lebih tinggi"


def test_keadaan_dari_bukti(paket_retensi):
    awal = keadaan_dari_bukti(paket_retensi)
    assert awal.headcount == 3360
    assert awal.attrition_tahunan == pytest.approx(0.131)


def test_keadaan_menolak_bukti_tidak_lengkap():
    p = EvidencePackage(pertanyaan="?", maksud="retensi")
    p.tambah(Evidence(id="E1", pernyataan="x", nilai=1, sumber="lain",
                      lapisan="mart", jenis="skalar", grain="g"))
    with pytest.raises(ValidationError):
        keadaan_dari_bukti(p)


def test_bandingkan_beberapa_skenario(awal):
    hasil = DigitalTwin().bandingkan(awal, [
        Skenario("a"), Skenario("b", perubahan_attrition=-0.02),
        Skenario("c", perubahan_attrition=-0.04),
    ])
    assert len(hasil) == 3
    assert hasil[2].headcount_akhir > hasil[1].headcount_akhir > hasil[0].headcount_akhir
