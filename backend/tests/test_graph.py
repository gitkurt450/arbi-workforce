"""
test_graph.py — pengujian Knowledge Graph (Lapisan 4).

Sebagian besar tes memakai graf TIRUAN kecil yang dibangun manual, sehingga
cepat dan tidak bergantung pada database.
"""
from __future__ import annotations

from pathlib import Path

import networkx as nx
import pytest

from backend.knowledge.graph import HeliosGraph

from backend.tests.conftest import DB, butuh_tabel

butuh_db = butuh_tabel('dim_skill', 'stg_employee_skills', 'stg_job_roles')




@pytest.fixture
def graf_kecil():
    """
    Graf mini yang dibangun manual:
      3 karyawan, 3 skill, 1 peran
      E1 memenuhi semua tuntutan; E2 kurang satu; E3 kurang dua.
    """
    g = HeliosGraph()
    G = g.g
    for i, (sid, nama, kr) in enumerate([("S1", "Python", 3), ("S2", "SQL", 2),
                                         ("S3", "Kepemimpinan", 1)]):
        G.add_node(f"S:{sid}", tipe="Skill", nama=nama, kritikalitas=kr)
    G.add_node("R:R1", tipe="Peran", nama="Manajer Data")
    for eid in ("E1", "E2", "E3"):
        G.add_node(f"E:{eid}", tipe="Karyawan", aktif=True)

    # peran menuntut 3 skill, level 3
    for sid in ("S1", "S2", "S3"):
        G.add_edge("R:R1", f"S:{sid}", relasi="MENUNTUT", level=3)

    G.add_edge("E:E1", "S:S1", relasi="PUNYA_SKILL", level=4)
    G.add_edge("E:E1", "S:S2", relasi="PUNYA_SKILL", level=3)
    G.add_edge("E:E1", "S:S3", relasi="PUNYA_SKILL", level=3)
    G.add_edge("E:E2", "S:S1", relasi="PUNYA_SKILL", level=4)
    G.add_edge("E:E2", "S:S2", relasi="PUNYA_SKILL", level=3)
    G.add_edge("E:E2", "S:S3", relasi="PUNYA_SKILL", level=1)   # kurang
    G.add_edge("E:E3", "S:S1", relasi="PUNYA_SKILL", level=1)   # kurang
    G.add_edge("E:E3", "S:S2", relasi="PUNYA_SKILL", level=1)   # kurang
    G.add_edge("E:E3", "S:S3", relasi="PUNYA_SKILL", level=3)

    # hierarki: E2 & E3 melapor ke E1
    G.add_edge("E:E2", "E:E1", relasi="MELAPOR_KE")
    G.add_edge("E:E3", "E:E1", relasi="MELAPOR_KE")

    g._terbangun = True
    return g


# ------------------------------------------------------------ struktur
def test_statistik_menghitung_node_dan_edge(graf_kecil):
    st = graf_kecil.statistik()
    assert st["per_tipe"]["Karyawan"] == 3
    assert st["per_tipe"]["Skill"] == 3
    assert st["per_relasi"]["MENUNTUT"] == 3
    assert st["per_relasi"]["MELAPOR_KE"] == 2


# ------------------------------------------------------ kandidat pengganti
def test_kandidat_diurutkan_menurut_kecocokan(graf_kecil):
    hasil = graf_kecil.kandidat_pengganti("R1")
    assert hasil[0].employee_key == "E1"
    assert hasil[0].kecocokan == 1.0
    assert [k.kecocokan for k in hasil] == sorted(
        [k.kecocokan for k in hasil], reverse=True
    )


def test_kandidat_melaporkan_skill_yang_kurang(graf_kecil):
    hasil = {k.employee_key: k for k in graf_kecil.kandidat_pengganti("R1")}
    assert hasil["E1"].skill_kurang == []
    assert "Kepemimpinan" in hasil["E2"].skill_kurang
    assert len(hasil["E3"].skill_kurang) == 2


def test_kandidat_menyaring_karyawan_tidak_aktif(graf_kecil):
    graf_kecil.g.nodes["E:E1"]["aktif"] = False
    hasil = [k.employee_key for k in graf_kecil.kandidat_pengganti("R1")]
    assert "E1" not in hasil


def test_peran_tidak_dikenal_mengembalikan_kosong(graf_kecil):
    assert graf_kecil.kandidat_pengganti("TIDAK_ADA") == []


# ---------------------------------------------------------------- hierarki
def test_rentang_kendali_menemukan_pencilan(graf_kecil):
    hasil = graf_kecil.rentang_kendali(ambang=2)
    assert hasil and hasil[0].manager_key == "E1"
    assert hasil[0].bawahan_langsung == 2


def test_rentang_kendali_menghormati_ambang(graf_kecil):
    assert graf_kecil.rentang_kendali(ambang=99) == []


def test_kedalaman_hierarki(graf_kecil):
    assert graf_kecil.kedalaman_hierarki() == 1


def test_kedalaman_tahan_terhadap_siklus(graf_kecil):
    """Data rusak (A melapor ke B, B melapor ke A) tidak boleh membuat hang."""
    graf_kecil.g.add_edge("E:E1", "E:E2", relasi="MELAPOR_KE")
    assert graf_kecil.kedalaman_hierarki() < 25


# ------------------------------------------------------------- kelangkaan
def test_skill_langka_diurutkan_menaik(graf_kecil):
    hasil = graf_kecil.skill_paling_langka()
    jumlah = [n for _, n, _ in hasil]
    assert jumlah == sorted(jumlah)


def test_risiko_orang_kunci_memakai_ambang_relatif(graf_kecil):
    """
    Regresi: versi awal memakai ambang tetap (<30 pemegang) sehingga pada data
    nyata — skill terlangka dipegang 138 orang — hasilnya selalu kosong.
    """
    hasil = graf_kecil.risiko_orang_kunci()
    assert hasil, "ambang relatif harus tetap menghasilkan kandidat"
    assert all(r.skor > 0 for r in hasil)


def test_risiko_orang_kunci_menyaring_tidak_aktif(graf_kecil):
    for n in ("E:E1", "E:E2", "E:E3"):
        graf_kecil.g.nodes[n]["aktif"] = False
    assert graf_kecil.risiko_orang_kunci() == []


# ----------------------------------------------------------- jalur karier
def test_jalur_karier_menemukan_rute():
    g = HeliosGraph()
    for r, nama in [("R1", "Analis"), ("R2", "Senior"), ("R3", "Manajer")]:
        g.g.add_node(f"R:{r}", tipe="Peran", nama=nama)
    g.g.add_edge("R:R1", "R:R2", relasi="JALUR_KE")
    g.g.add_edge("R:R2", "R:R3", relasi="JALUR_KE")
    assert g.jalur_karier("R1", "R3") == ["Analis", "Senior", "Manajer"]


def test_jalur_karier_tanpa_rute():
    g = HeliosGraph()
    g.g.add_node("R:R1", tipe="Peran", nama="A")
    g.g.add_node("R:R2", tipe="Peran", nama="B")
    assert g.jalur_karier("R1", "R2") is None


def test_jalur_karier_peran_tidak_ada(graf_kecil):
    assert graf_kecil.jalur_karier("XX", "YY") is None


# ------------------------------------------------------------ data nyata
@butuh_db
def test_graf_nyata_terbangun_lengkap():
    import os
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    ConnectionManager.reset()
    g = HeliosGraph().bangun(get_connection())
    st = g.statistik()
    assert st["per_tipe"]["Karyawan"] == 4000
    assert st["per_tipe"]["Skill"] == 27
    assert st["per_relasi"]["PUNYA_SKILL"] == 25896
    assert st["per_relasi"]["MELAPOR_KE"] == 3999


@butuh_db
def test_hierarki_nyata_tujuh_tingkat():
    import os
    os.environ["DUCKDB_PATH"] = str(DB)
    from backend.data_platform.connection import ConnectionManager, get_connection
    ConnectionManager.reset()
    g = HeliosGraph().bangun(get_connection())
    assert g.kedalaman_hierarki() == 7
