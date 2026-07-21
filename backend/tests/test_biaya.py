"""
test_biaya.py — pengujian Lapisan Biaya.

Menjaga tiga hal:
  1. Konversi mata uang benar-benar dilakukan (bukan penjumlahan mentah).
  2. Seluruh asumsi biaya dinyatakan terbuka, bukan tertanam di kode.
  3. Digital Twin menghitung dampak biaya secara konsisten.
"""
from __future__ import annotations

import pytest

from backend.decision.digital_twin import DigitalTwin, KeadaanSekarang, Skenario
from backend.tests.conftest import butuh_tabel

butuh_biaya = butuh_tabel("fact_payroll", "fact_attrition_cost", "dim_kurs")


@pytest.fixture
def awal_dengan_biaya():
    return KeadaanSekarang(
        headcount=3360,
        attrition_tahunan=0.131,
        berisiko_tinggi=369,
        perekrutan_per_tahun=316,
        biaya_attrition_per_orang_eur=106_553,
        payroll_tahunan_eur=367_771_509,
    )


# ------------------------------------------------------- simulasi biaya
def test_penurunan_attrition_menghasilkan_penghematan(awal_dengan_biaya):
    h = DigitalTwin().simulasi(awal_dengan_biaya,
                               Skenario("baik", perubahan_attrition=-0.02))
    assert h.penghematan_eur > 0
    assert h.biaya_attrition_eur < awal_dengan_biaya.headcount * \
        awal_dengan_biaya.attrition_tahunan * awal_dengan_biaya.biaya_attrition_per_orang_eur


def test_kenaikan_attrition_menghasilkan_biaya_tambahan(awal_dengan_biaya):
    h = DigitalTwin().simulasi(awal_dengan_biaya,
                               Skenario("buruk", perubahan_attrition=+0.02))
    assert h.penghematan_eur < 0


def test_penghematan_simetris(awal_dengan_biaya):
    """Turun 2 poin dan naik 2 poin harus berdampak sama besar, berlawanan arah."""
    twin = DigitalTwin()
    turun = twin.simulasi(awal_dengan_biaya, Skenario("t", perubahan_attrition=-0.02))
    naik = twin.simulasi(awal_dengan_biaya, Skenario("n", perubahan_attrition=+0.02))
    assert turun.penghematan_eur == pytest.approx(-naik.penghematan_eur, rel=1e-6)


def test_tanpa_parameter_biaya_tidak_menghitung_biaya():
    """Platform harus tetap jalan bila lapisan biaya belum dibangun."""
    tanpa = KeadaanSekarang(headcount=3360, attrition_tahunan=0.131,
                            berisiko_tinggi=369, perekrutan_per_tahun=316)
    h = DigitalTwin().simulasi(tanpa, Skenario("x", perubahan_attrition=-0.02))
    assert h.biaya_attrition_eur == 0
    assert h.penghematan_eur == 0
    assert h.headcount_akhir > 0          # simulasi tetap berjalan


def test_asumsi_biaya_dinyatakan_dalam_hasil(awal_dengan_biaya):
    h = DigitalTwin().simulasi(awal_dengan_biaya,
                               Skenario("x", perubahan_attrition=-0.02))
    assert any("asumsi" in a.lower() for a in h.asumsi), \
        "biaya per pengunduran diri harus ditandai sebagai asumsi"


# ---------------------------------------------------------- data nyata
@butuh_biaya
def test_konversi_mata_uang_benar_benar_dilakukan():
    """
    Regresi: penjumlahan mentah lintas mata uang menghasilkan EUR 436jt,
    sedangkan angka yang sah setelah konversi adalah sekitar EUR 368jt.
    """
    import os
    from pathlib import Path
    DB = Path(__file__).resolve().parents[2] / "helios.duckdb"
    os.environ["DUCKDB_PATH"] = str(DB)
    import duckdb
    con = duckdb.connect(str(DB), read_only=True)

    dikonversi = con.execute(
        "SELECT SUM(total_kompensasi_eur) FROM fact_payroll").fetchone()[0]
    mentah = con.execute("""
        SELECT SUM(c.salary + c.bonus)
        FROM stg_compensation c JOIN stg_employees e USING(employee_key)
        WHERE e.is_active""").fetchone()[0]
    con.close()

    assert dikonversi < mentah, "konversi harus menghasilkan angka berbeda dari penjumlahan mentah"
    assert 300_000_000 < dikonversi < 420_000_000, f"payroll di luar rentang wajar: {dikonversi}"


@butuh_biaya
def test_seluruh_asumsi_punya_dasar():
    """Setiap parameter biaya wajib menyebutkan dasarnya."""
    import os
    from pathlib import Path
    DB = Path(__file__).resolve().parents[2] / "helios.duckdb"
    os.environ["DUCKDB_PATH"] = str(DB)
    import duckdb
    con = duckdb.connect(str(DB), read_only=True)
    baris = con.execute(
        "SELECT parameter, dasar_asumsi, keyakinan FROM stg_asumsi_biaya").fetchall()
    con.close()

    assert baris, "tabel asumsi biaya kosong"
    for parameter, dasar, keyakinan in baris:
        assert dasar and dasar.strip(), f"{parameter}: dasar asumsi kosong"
        assert "NOT present in the source data" in dasar, (
            f"{parameter}: must state that the value is not measured in the data"
        )
        assert keyakinan in ("high", "medium", "low"), f"{parameter}: invalid confidence level"


@butuh_biaya
def test_biaya_attrition_masuk_akal_terhadap_payroll():
    import os
    from pathlib import Path
    DB = Path(__file__).resolve().parents[2] / "helios.duckdb"
    os.environ["DUCKDB_PATH"] = str(DB)
    import duckdb
    con = duckdb.connect(str(DB), read_only=True)
    biaya = con.execute("SELECT SUM(total_biaya_eur) FROM fact_attrition_cost").fetchone()[0]
    payroll = con.execute("SELECT SUM(total_kompensasi_eur) FROM fact_payroll").fetchone()[0]
    con.close()

    rasio = biaya / payroll
    assert 0.05 < rasio < 0.30, (
        f"biaya attrition {rasio:.1%} dari payroll — di luar rentang yang masuk akal"
    )
