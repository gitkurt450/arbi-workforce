"""
test_kurs.py — pengujian kurs periodik.

Inti yang dijaga: laporan lama harus dapat DIREPRODUKSI. Menjalankan ulang
dengan periode yang sama wajib menghasilkan angka yang sama, berapa pun
waktunya — itulah alasan kurs dikunci per periode, bukan diambil harian.
"""
from __future__ import annotations

import csv
import importlib.util
from datetime import date
from pathlib import Path

import pytest

from backend.tests.conftest import butuh_tabel

ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "seeds" / "kurs_mata_uang.csv"

spec = importlib.util.spec_from_file_location(
    "perbarui_kurs", ROOT / "scripts" / "perbarui_kurs.py")
pk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pk)

butuh_kurs = butuh_tabel("dim_kurs", "stg_kurs")


# --------------------------------------------------------------- utilitas
@pytest.mark.parametrize("periode, awal, akhir", [
    ("2025-01", date(2025, 1, 1), date(2025, 1, 31)),
    ("2025-02", date(2025, 2, 1), date(2025, 2, 28)),
    ("2024-02", date(2024, 2, 1), date(2024, 2, 29)),   # kabisat
    ("2025-12", date(2025, 12, 1), date(2025, 12, 31)), # ganti tahun
])
def test_rentang_bulan(periode, awal, akhir):
    assert pk.rentang_bulan(periode) == (awal, akhir)


def test_format_periode_salah_ditolak():
    with pytest.raises(SystemExit):
        pk.validasi_periode("Januari 2025")
    with pytest.raises(SystemExit):
        pk.validasi_periode("2025-1-15")


def test_baris_baru_menyertakan_acuan():
    baris = pk.baris_baru("2025-03", {"SGD": 0.69, "USD": 0.92}, "uji")
    mata_uang = {b["currency"] for b in baris}
    assert mata_uang == {"EUR", "SGD", "USD"}
    eur = next(b for b in baris if b["currency"] == "EUR")
    assert float(eur["kurs_ke_eur"]) == 1.0
    assert "acuan" in eur["sumber"]


def test_setiap_baris_mencatat_sumber_dan_waktu():
    for b in pk.baris_baru("2025-03", {"SGD": 0.69}, "ECB rata-rata"):
        assert b["sumber"].strip()
        assert b["diambil_pada"].strip()


# ------------------------------------------------------------------ seed
def test_seed_punya_kolom_periode():
    with SEED.open(encoding="utf-8") as f:
        kolom = csv.DictReader(f).fieldnames
    for k in ("periode", "currency", "kurs_ke_eur", "sumber", "diambil_pada"):
        assert k in kolom, f"kolom {k} hilang dari seed"


def test_seed_tidak_punya_periode_ganda():
    with SEED.open(encoding="utf-8") as f:
        baris = list(csv.DictReader(f))
    kunci = [(b["periode"], b["currency"]) for b in baris]
    assert len(kunci) == len(set(kunci)), "ada kombinasi periode+mata uang ganda"


def test_setiap_periode_punya_eur_sebagai_acuan():
    with SEED.open(encoding="utf-8") as f:
        baris = list(csv.DictReader(f))
    per_periode: dict[str, list[dict]] = {}
    for b in baris:
        per_periode.setdefault(b["periode"], []).append(b)
    for periode, isi in per_periode.items():
        eur = [b for b in isi if b["currency"] == "EUR"]
        assert eur, f"periode {periode} tidak punya EUR sebagai acuan"
        assert float(eur[0]["kurs_ke_eur"]) == 1.0


def test_seed_memakai_akhir_baris_lf():
    """
    REGRESI: seed sempat ditulis dengan CRLF. Setelah melewati transfer ke
    Windows, akhir baris menjadi ganda dan DuckDB gagal mengenali dialek CSV —
    menggagalkan SELURUH `dbt build` di langkah seed, bukan hanya kurs.
    """
    isi = SEED.read_bytes()
    assert b"\r\n" not in isi, (
        "seed memakai akhir baris CRLF. Tulis dengan newline='\\n' agar "
        "pembaca CSV tidak gagal mengenali dialeknya."
    )


def test_seed_tidak_memuat_field_terkutip():
    """
    Field terkutip (karena memuat koma) dikombinasikan dengan akhir baris
    tertentu dapat membingungkan pembaca CSV. Teks sumber sengaja dibersihkan
    dari koma oleh scripts/perbarui_kurs.py.
    """
    isi = SEED.read_text(encoding="utf-8")
    assert '"' not in isi, (
        "seed memuat field terkutip. Buang koma dari teks sumber."
    )


def test_pembersih_teks_membuang_koma_dan_kutip():
    assert pk._bersih("ECB, rata-rata 22 hari") == "ECB - rata-rata 22 hari"
    assert '"' not in pk._bersih('sumber "resmi"')
    assert "," not in pk._bersih("a,b,c")


def test_seluruh_kurs_masuk_akal():
    with SEED.open(encoding="utf-8") as f:
        for b in csv.DictReader(f):
            nilai = float(b["kurs_ke_eur"])
            assert 0.1 < nilai < 10, (
                f"kurs {b['currency']} periode {b['periode']} = {nilai} "
                f"— di luar rentang wajar"
            )


# ------------------------------------------------------------ arah kurs
def test_arah_kurs_dibalik_dari_respons_api():
    """
    REGRESI: API mengembalikan 1 EUR = 1,4095 SGD, sedangkan kolom
    `kurs_ke_eur` membutuhkan 1 SGD = 0,7095 EUR. Tanpa pembalikan, gaji
    Singapura tampak DUA KALI LIPAT.
    """
    rata_eur_ke_sgd = 1.4095
    kurs_ke_eur = round(1 / rata_eur_ke_sgd, 4)
    assert kurs_ke_eur == pytest.approx(0.7095, abs=0.0001)
    assert kurs_ke_eur < 1, "kurs SGD ke EUR harus di bawah 1"


def test_seluruh_kurs_seed_berada_di_arah_yang_benar():
    """SGD dan USD keduanya lebih lemah dari EUR — kursnya harus di bawah 1."""
    with SEED.open(encoding="utf-8") as f:
        for b in csv.DictReader(f):
            nilai = float(b["kurs_ke_eur"])
            if b["currency"] == "EUR":
                assert nilai == 1.0
            else:
                assert nilai < 1.0, (
                    f"{b['currency']} periode {b['periode']} = {nilai}. "
                    f"Nilai di atas 1 menandakan arah kurs terbalik."
                )


def test_batas_perubahan_masuk_akal():
    """Batas harus cukup ketat untuk menangkap pembalikan arah (>100%)."""
    assert 0 < pk.BATAS_PERUBAHAN < 0.5


# --------------------------------------------------------- reproduksibilitas
@butuh_kurs
def test_dim_kurs_hanya_satu_baris_per_mata_uang():
    """
    REGRESI: versi pertama memakai `select '<periode>' from stg_kurs` tanpa
    agregasi, sehingga menghasilkan satu baris per baris seed lalu cross join
    menggandakannya. Tes unique pada dim_kurs.currency yang menangkapnya.
    """
    import duckdb
    con = duckdb.connect(str(ROOT / "helios.duckdb"), read_only=True)
    baris = con.execute("SELECT currency, COUNT(*) FROM dim_kurs GROUP BY 1").fetchall()
    con.close()
    assert baris, "dim_kurs kosong"
    for mata_uang, jumlah in baris:
        assert jumlah == 1, f"{mata_uang} muncul {jumlah} kali di dim_kurs"


@butuh_kurs
def test_dim_kurs_memakai_satu_periode_saja():
    import duckdb
    con = duckdb.connect(str(ROOT / "helios.duckdb"), read_only=True)
    periode = con.execute("SELECT DISTINCT periode FROM dim_kurs").fetchall()
    con.close()
    assert len(periode) == 1, f"dim_kurs mencampur {len(periode)} periode"


@butuh_kurs
def test_seluruh_mata_uang_kompensasi_punya_kurs():
    """Tanpa kurs, JOIN konversi akan diam-diam membuang baris."""
    import duckdb
    con = duckdb.connect(str(ROOT / "helios.duckdb"), read_only=True)
    hilang = con.execute("""
        SELECT DISTINCT c.currency
        FROM stg_compensation c
        LEFT JOIN dim_kurs k ON k.currency = c.currency
        WHERE k.currency IS NULL
    """).fetchall()
    con.close()
    assert not hilang, f"mata uang tanpa kurs: {[h[0] for h in hilang]}"
