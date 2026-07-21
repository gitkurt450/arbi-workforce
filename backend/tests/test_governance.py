"""
test_governance.py — pengujian Lineage & Data Quality.

Menjaga tiga hal:
  1. Silsilah menelusuri sampai berkas asal, bukan berhenti di tabel mart.
  2. Status kualitas dibaca dari artefak dbt, bukan dipelihara terpisah.
  3. Ketiadaan artefak tidak menggagalkan perakitan bukti.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.governance.lineage import Lineage, SimpulSilsilah
from backend.governance.quality import DataQuality, KualitasTabel

TARGET = Path(__file__).resolve().parents[2] / "target"

butuh_artefak = pytest.mark.skipif(
    not (TARGET / "manifest.json").exists(),
    reason="artefak dbt belum ada. Jalankan `dbt build` lebih dulu.",
)


# ------------------------------------------------------------- struktur
def test_ekstraksi_tabel_dari_sql_metrik():
    tabel = Lineage.tabel_dari_metrik("voluntary_attrition")
    assert "fact_attrition" in tabel
    assert "dim_employee" in tabel


def test_metrik_tidak_dikenal_mengembalikan_kosong():
    assert Lineage.tabel_dari_metrik("metrik_yang_tidak_ada") == []


def test_simpul_mengumpulkan_berkas_asal():
    akar = SimpulSilsilah(nama="m", jenis="metrik", anak=[
        SimpulSilsilah(nama="fact_x", jenis="mart", anak=[
            SimpulSilsilah(nama="data/a.csv", jenis="file"),
            SimpulSilsilah(nama="data/b.csv", jenis="file"),
        ])
    ])
    assert akar.berkas_asal() == ["data/a.csv", "data/b.csv"]


def test_penamaan_berkas_mengikuti_konvensi():
    assert Lineage._berkas_untuk("raw_employees") == "data/employees.csv"
    assert Lineage._berkas_untuk("raw_latent_factors") == "data/latent_factors.csv"


def test_artefak_hilang_memberi_pesan_yang_jelas(tmp_path):
    L = Lineage(target_dir=tmp_path)
    assert not L.tersedia
    with pytest.raises(FileNotFoundError, match="dbt build"):
        _ = L.manifest


def test_kualitas_tabel_menilai_kesehatan():
    sehat = KualitasTabel(tabel="x", tes_lulus=5, dibangun=True, ada_di_run=True)
    assert sehat.sehat and "5 checks passed" in sehat.status

    gagal = KualitasTabel(tabel="y", tes_lulus=3, tes_gagal=1,
                          dibangun=True, ada_di_run=True)
    assert not gagal.sehat and "FAILED" in gagal.status

    # Present in the run but never produced — a genuine build failure.
    belum = KualitasTabel(tabel="z", ada_di_run=True)
    assert belum.status == "not built"


def test_tabel_tanpa_tes_ditandai():
    k = KualitasTabel(tabel="x", dibangun=True, ada_di_run=True)
    assert k.status == "no checks"


# ------------------------------------------------------- artefak nyata
@butuh_artefak
def test_silsilah_menelusuri_sampai_berkas():
    L = Lineage()
    akar = L.untuk_metrik("voluntary_attrition")
    berkas = akar.berkas_asal()
    assert berkas, "silsilah harus berakhir di berkas asal"
    assert "data/employees.csv" in berkas
    assert all(b.endswith(".csv") for b in berkas)


@butuh_artefak
def test_silsilah_mengenali_seed_sebagai_asumsi():
    """Metrik payroll menyentuh seed kurs — harus terlihat di silsilah."""
    L = Lineage()
    datar = L.untuk_metrik("total_payroll_eur").datar()
    jenis = {n.jenis for _, n in datar}
    assert "seed" in jenis, "the exchange-rate seed must appear in payroll lineage"
    assert any("kurs" in n.nama for _, n in datar)


@butuh_artefak
def test_silsilah_tidak_terjebak_siklus():
    """Model yang dirujuk beberapa kali tidak boleh membuat penelusuran hang."""
    L = Lineage()
    akar = L.untuk_metrik("voluntary_attrition")
    assert len(akar.datar()) < 200


@butuh_artefak
def test_analisis_dampak_hilir():
    L = Lineage()
    hilir = L.hilir_dari("stg_employees")
    assert hilir, "stg_employees pasti punya model hilir"
    assert any(h.startswith(("dim_", "fact_", "int_")) for h in hilir)


@butuh_artefak
def test_metrik_yang_memakai_sebuah_tabel():
    L = Lineage()
    metrik = L.metrik_yang_memakai("fact_attrition")
    assert "voluntary_attrition" in metrik


@butuh_artefak
def test_kualitas_dibaca_dari_artefak():
    Q = DataQuality()
    r = Q.ringkasan()
    assert r.model_sukses > 0
    assert r.tes_lulus > 0
    assert 0 <= r.cakupan_tes <= 1
    assert r.waktu_build


@butuh_artefak
def test_kualitas_per_metrik():
    Q = DataQuality()
    tabel = Q.untuk_metrik("voluntary_attrition")
    assert tabel, "metrik harus punya tabel sumber"
    assert all(isinstance(t, KualitasTabel) for t in tabel)


@butuh_artefak
def test_build_sehat_tidak_menyisakan_tabel_bermasalah():
    Q = DataQuality()
    if Q.ringkasan().sehat:
        assert not [t for t in Q.tabel_bermasalah() if t.tes_gagal], \
            "build sehat seharusnya tidak menyisakan tabel dengan tes gagal"


# ------------------------------------------------- ketahanan Evidence
def test_evidence_tetap_dirakit_tanpa_artefak(monkeypatch):
    """Ketiadaan folder target/ tidak boleh menggagalkan perakitan bukti."""
    import backend.evidence.engine as eng

    def gagal(*a, **kw):
        raise FileNotFoundError("artefak tidak ada")

    monkeypatch.setattr("backend.governance.lineage.get_lineage", gagal)
    monkeypatch.setattr("backend.governance.quality.get_quality", gagal)

    hasil = eng._provenance("voluntary_attrition")
    assert hasil["berkas_asal"] == ()
    assert hasil["kualitas"] == ""
    # drill-down tetap terdeteksi karena dibaca dari METRICS, bukan artefak
    assert hasil["punya_rincian"] is True


# ================================================= partial builds and honesty
#
# A page about trust cannot contradict itself. These tests came from a screen
# showing "0 checks failed · last build passed every check" directly above a
# table listing several failures.

def test_skipped_is_not_counted_as_failed():
    """
    Regression: a skipped test was counted as a failure per-table but excluded
    from the summary, so the two disagreed on the same screen.
    """
    k = KualitasTabel(tabel="x", tes_lulus=3, tes_dilewati=4,
                      dibangun=True, ada_di_run=True)
    assert k.tes_gagal == 0
    assert k.sehat
    assert "FAILED" not in k.status


def test_table_outside_the_run_says_so():
    """
    'not built' and 'not part of this run' are different claims. A partial
    build makes the second true for most of the project, and reporting it as
    the first invites a search for a problem that does not exist.
    """
    di_luar = KualitasTabel(tabel="x", ada_di_run=False)
    assert di_luar.status == "not in last run"

    gagal_dibangun = KualitasTabel(tabel="y", ada_di_run=True, dibangun=False)
    assert gagal_dibangun.status == "not built"


def test_failure_outranks_every_other_status():
    """A real failure must never be hidden behind a softer label."""
    k = KualitasTabel(tabel="x", tes_gagal=2, ada_di_run=False, dibangun=False)
    assert "FAILED" in k.status


def test_problem_list_holds_only_real_failures():
    """Skipped tables are not problems, and listing them as such is noise."""
    class QualityPalsu(DataQuality):
        def per_tabel(self):
            return {
                "a": KualitasTabel(tabel="a", tes_gagal=2, ada_di_run=True, dibangun=True),
                "b": KualitasTabel(tabel="b", tes_dilewati=5, ada_di_run=False),
                "c": KualitasTabel(tabel="c", tes_lulus=4, ada_di_run=True, dibangun=True),
            }

    bermasalah = [t.tabel for t in QualityPalsu().tabel_bermasalah()]
    assert bermasalah == ["a"]


@butuh_artefak
def test_summary_and_table_agree():
    """
    The core guarantee: what the headline says must match what the detail says.
    """
    q = DataQuality()
    r = q.ringkasan()
    gagal_per_tabel = sum(t.tes_gagal for t in q.per_tabel().values())

    assert (r.tes_gagal == 0) == (gagal_per_tabel == 0), (
        f"summary reports {r.tes_gagal} failures while the per-table view "
        f"reports {gagal_per_tabel}"
    )
    if r.sehat:
        assert not q.tabel_bermasalah(), (
            "a healthy build must not list problem tables"
        )


@butuh_artefak
def test_partial_build_is_labelled():
    q = DataQuality()
    d = q.ringkasan().as_dict()
    assert "build_parsial" in d
    assert "tabel_dilewati" in d
