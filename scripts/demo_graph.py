"""
demo_graph.py — Lapisan 4: Knowledge Graph.

    python scripts/demo_graph.py
    python scripts/demo_graph.py --target prod
    python scripts/demo_graph.py --peran JR005
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def garis(judul: str) -> None:
    print("\n" + "=" * 70)
    print(judul)
    print("=" * 70)


def main() -> None:
    p = argparse.ArgumentParser(description="Demo Knowledge Graph")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
    p.add_argument("--peran", help="job_role_id untuk analisis suksesi")
    p.add_argument("--project",  default=os.environ.get("GOOGLE_CLOUD_PROJECT", "helios-workforce"))
    p.add_argument("--dataset",  default=os.environ.get("BQ_DATASET", "analytics_hr"))
    p.add_argument("--location", default=os.environ.get("BQ_LOCATION", "EU"))
    args = p.parse_args()

    if args.target == "prod":
        os.environ.update({"BQ_ENABLED": "1",
                           "GOOGLE_CLOUD_PROJECT": args.project,
                           "BQ_DATASET": args.dataset,
                           "BQ_LOCATION": args.location})
    else:
        os.environ["BQ_ENABLED"] = "0"
        os.environ.setdefault("DUCKDB_PATH", str(ROOT / "helios.duckdb"))

    from backend.config.settings import reset_settings
    from backend.data_platform.connection import ConnectionManager, get_connection
    from backend.knowledge.graph import HeliosGraph
    reset_settings()
    ConnectionManager.reset()

    conn = get_connection()
    t0 = time.time()
    g = HeliosGraph().bangun(conn)
    durasi = time.time() - t0

    st = g.statistik()
    garis("KNOWLEDGE GRAPH")
    print(f"  dibangun dalam {durasi:.1f} detik")
    print(f"  {st['node']:,} node · {st['edge']:,} edge\n")
    print("  NODE:")
    for t, n in sorted(st["per_tipe"].items(), key=lambda x: -x[1]):
        print(f"    {t:<14} {n:>7,}")
    print("\n  EDGE:")
    for r, n in sorted(st["per_relasi"].items(), key=lambda x: -x[1]):
        print(f"    {r:<16} {n:>7,}")

    # ------------------------------------------------------------ suksesi
    peran = args.peran
    if not peran:
        baris = conn.query(
            "SELECT job_role_id, job_title FROM "
            f"{HeliosGraph._prefiks(conn)}stg_job_roles "
            "WHERE job_title LIKE '%Manager%' LIMIT 1"
        )
        peran = baris[0]["job_role_id"] if baris else None

    if peran:
        nama_peran = g.g.nodes.get(f"R:{peran}", {}).get("nama", peran)
        garis(f"KANDIDAT PENGGANTI — {nama_peran}")
        print("  Jalur graf: Peran --MENUNTUT--> Skill <--PUNYA_SKILL-- Karyawan\n")
        print(f"  {'Karyawan':<12}{'Kecocokan':>11}{'Terpenuhi':>12}   Skill yang kurang")
        print("  " + "-" * 62)
        for k in g.kandidat_pengganti(peran, batas=5):
            kurang = ", ".join(k.skill_kurang) if k.skill_kurang else "(lengkap)"
            print(f"  {k.employee_key:<12}{k.kecocokan:>10.0%}"
                  f"{k.skill_terpenuhi:>7}/{k.skill_dituntut:<4}   {kurang[:34]}")

    # ------------------------------------------------------------ hierarki
    garis("STRUKTUR ORGANISASI")
    print(f"  Kedalaman hierarki: {g.kedalaman_hierarki()} tingkat\n")
    anomali = g.rentang_kendali(ambang=10)
    if anomali:
        print("  Rentang kendali menyimpang:")
        for a in anomali[:5]:
            print(f"    {a.manager_key}: {a.keterangan}")
    else:
        print("  Tidak ada rentang kendali yang menyimpang.")

    # ---------------------------------------------------------- kelangkaan
    garis("KELANGKAAN SKILL & RISIKO ORANG KUNCI")
    print("  Skill dengan pemegang aktif paling sedikit:")
    print(f"    {'Skill':<26}{'Pemegang':>10}{'Kritikalitas':>14}")
    print("    " + "-" * 50)
    for nama, jml, kr in g.skill_paling_langka(5):
        print(f"    {nama:<26}{jml:>10,}{kr:>14}")

    print("\n  Karyawan pemegang skill terlangka (titik kegagalan tunggal):")
    for r in g.risiko_orang_kunci(5):
        print(f"    {r.employee_key}  skor {r.skor:.4f}  — {', '.join(r.skill_langka)}")

    garis("CATATAN")
    print("  Kelangkaan diukur RELATIF terhadap sebaran pemegang skill, bukan")
    print("  ambang tetap. Pada data ini skill terlangka dipegang 114 orang —")
    print("  ambang mati seperti 'kurang dari 30' akan menyaring habis semuanya.")
    print()
    print("  Graf memakai NetworkX (in-process), bukan Neo4j. Untuk 4.100 node")
    print("  dan 38.000 edge, graf di memori sudah memadai dan dibangun ulang")
    print("  dalam hitungan detik.")


if __name__ == "__main__":
    main()
