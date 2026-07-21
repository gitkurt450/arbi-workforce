"""
test_portabilitas.py — mencegah sintaks yang gagal di BigQuery masuk ke model dbt.

LATAR BELAKANG:
Semantic layer sudah punya tes yang melarang `FILTER (WHERE ...)`. Namun model
dbt tidak dijaga apa pun — dan tiga model baru sempat lolos memakainya,
sehingga `dbt build --target prod` gagal padahal lokal (DuckDB) berhasil.

Tes ini memindai seluruh file .sql di models/ dan menolak sintaks yang hanya
didukung DuckDB. Ini mengubah aturan portabilitas dari niat baik menjadi
batasan yang ditegakkan mesin.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "models"
TESTS_SQL = ROOT / "tests"        # tes kustom dbt — sempat luput dari pemindaian

# pola -> (penjelasan, pengganti yang portabel)
TERLARANG = {
    r"filter\s*\(\s*where":      ("FILTER (WHERE ...) tidak didukung BigQuery",
                                  "countif(x) atau count(distinct case when ... end)"),
    r"\btry_cast\s*\(":          ("try_cast khas DuckDB",
                                  "macro {{ cast_aman(kolom, tipe) }}"),
    r"\bas\s+varchar\s*\)":     ("tipe VARCHAR tidak dikenal BigQuery",
                                  "cast(x as string)"),
    r"\bapprox_quantile\s*\(":   ("approx_quantile khas DuckDB",
                                  "macro {{ kuartil_bawah(kolom) }} atau {{ median_dari(kolom) }}"),
    r"\bmedian\s*\(":            ("median() tidak ada di BigQuery",
                                  "macro {{ median_dari(kolom) }}"),
    r"as\s+double\s*\)":         ("tipe DOUBLE khas DuckDB",
                                  "{{ tipe_pecahan() }}"),
    r"date_diff\s*\(\s*'":       ("urutan argumen date_diff berbeda antar mesin",
                                  "macro {{ selisih_hari(awal, akhir) }}"),
    r"date_trunc\s*\(\s*'":      ("urutan argumen date_trunc berbeda antar mesin",
                                  "macro {{ awal_kuartal(t) }} atau {{ awal_bulan(t) }}"),
    r"unnest\s*\(\s*generate_series": ("generate_series khas DuckDB",
                                       "macro {{ deret_kuartal(...) }}"),
}


def _berkas_sql() -> list[Path]:
    """
    Pindai model DAN tes kustom.

    Versi pertama hanya memindai models/. Akibatnya dua tes kustom memakai
    sintaks khas DuckDB (`varchar`, alias agregat) dan baru ketahuan saat
    `dbt build --target prod` gagal di produksi.
    """
    return sorted(MODELS.rglob("*.sql")) + sorted(TESTS_SQL.rglob("*.sql"))


def _tanpa_komentar(teks: str) -> str:
    """Buang baris komentar agar contoh di dokumentasi tidak ikut tertangkap."""
    return "\n".join(b for b in teks.split("\n") if not b.strip().startswith("--"))


def test_ada_model_untuk_diperiksa():
    assert _berkas_sql(), "tidak menemukan file .sql di models/"


@pytest.mark.parametrize("pola, keterangan", list(TERLARANG.items()))
def test_tidak_ada_sintaks_khas_duckdb(pola, keterangan):
    penjelasan, pengganti = keterangan
    pelanggaran = []
    for f in _berkas_sql():
        badan = _tanpa_komentar(f.read_text(encoding="utf-8"))
        for m in re.finditer(pola, badan, re.I):
            baris = badan[: m.start()].count("\n") + 1
            pelanggaran.append(f"{f.relative_to(ROOT)}:{baris}")
    assert not pelanggaran, (
        f"{penjelasan}. Gunakan {pengganti}.\n  Ditemukan di: " + ", ".join(pelanggaran)
    )


def test_memindai_model_dan_tes():
    """Pemindaian harus mencakup models/ DAN tests/ — bukan models/ saja."""
    berkas = _berkas_sql()
    assert any("models" in str(f) for f in berkas)
    assert any(str(f).endswith(".sql") and "tests" in str(f) for f in berkas), (
        "folder tests/ tidak ikut dipindai — tes kustom bisa memuat sintaks "
        "yang gagal di BigQuery"
    )


def test_macro_portabilitas_tersedia():
    """Macro pengganti harus benar-benar ada, bukan hanya disebut di pesan error."""
    portable = ROOT / "macros" / "portable.sql"
    assert portable.exists(), "macros/portable.sql tidak ditemukan"
    isi = portable.read_text(encoding="utf-8")
    for nama in ("tipe_pecahan", "cast_aman", "selisih_hari", "awal_kuartal",
                 "awal_bulan", "median_dari", "kuartil_bawah", "deret_kuartal",
                 "persentil"):
        assert f"macro {nama}(" in isi, f"macro {nama} belum didefinisikan"


def test_having_selalu_disertai_agregasi():
    """
    BigQuery rejects HAVING unless the SELECT list aggregates, or a GROUP BY is
    present. DuckDB treats the whole result as a single group and allows it.

    This is the third custom test to fail on BigQuery for a portability reason,
    and the first two were caught by pattern scanning. This one is not
    expressible as a readable regex — a nested-quantifier attempt matched
    nothing at all — so it is checked by parsing instead.
    """
    AGREGAT = ("count(", "sum(", "min(", "max(", "avg(",
               "array_agg(", "string_agg(", "any_value(")

    import re

    pelanggaran = []
    for f in _berkas_sql():
        teks = f.read_text(encoding="utf-8").lower()
        # Comments explaining this very rule mention HAVING, and parsing them
        # as SQL flagged the fixed file as broken.
        teks = re.sub(r"--[^\n]*", " ", teks)
        teks = re.sub(r"/\*.*?\*/", " ", teks, flags=re.S)
        teks = re.sub(r"\{[#{].*?[#}]\}", " ", teks, flags=re.S)

        if not re.search(r"\bhaving\b", teks):
            continue

        # For each HAVING, look back at the SELECT block it belongs to.
        for potongan in teks.split("having")[:-1]:
            awal = potongan.rfind("select")
            if awal < 0:
                continue
            blok = potongan[awal:]
            if "group by" in blok:
                continue
            daftar_select = blok.split("from")[0]
            if not any(a in daftar_select for a in AGREGAT):
                pelanggaran.append(str(f.relative_to(ROOT)))
                break

    assert not pelanggaran, (
        "HAVING without aggregation in the SELECT list is rejected by "
        "BigQuery. Add an aggregate to the SELECT, or a GROUP BY. Found in: "
        + ", ".join(sorted(set(pelanggaran)))
    )
