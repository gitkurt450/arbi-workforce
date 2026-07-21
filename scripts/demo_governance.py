"""
demo_governance.py — Lineage & Data Quality.

Menjawab dua pertanyaan yang harus bisa dijawab setiap angka:
    "berasal dari mana?"     -> silsilah sampai berkas CSV
    "seberapa layak dipercaya?" -> status tes dbt

    python scripts/demo_governance.py
    python scripts/demo_governance.py --metrik total_payroll_eur
    python scripts/demo_governance.py --dampak stg_employees
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def garis(judul: str) -> None:
    print("\n" + "=" * 70)
    print(judul)
    print("=" * 70)


def main() -> None:
    p = argparse.ArgumentParser(description="Demo Lineage & Data Quality")
    p.add_argument("--metrik", default="voluntary_attrition")
    p.add_argument("--dampak", help="lihat apa yang terpengaruh bila tabel ini berubah")
    args = p.parse_args()

    from backend.governance.lineage import get_lineage
    from backend.governance.quality import get_quality

    L, Q = get_lineage(), get_quality()

    if not L.tersedia:
        print("Artefak dbt belum ada. Jalankan `dbt build` lebih dulu.")
        return

    # ---------------------------------------------------------- silsilah
    garis(f"SILSILAH — {args.metrik}")
    print("  Menelusuri dari definisi metrik sampai berkas CSV asalnya.\n")
    print(L.ringkas(args.metrik))

    akar = L.untuk_metrik(args.metrik)
    berkas = akar.berkas_asal()
    if berkas:
        print(f"\n  Berkas asal ({len(berkas)}):")
        for b in berkas:
            print(f"    - {b}")

    # ---------------------------------------------------------- kualitas
    garis(f"KUALITAS SUMBER — {args.metrik}")
    tabel = Q.untuk_metrik(args.metrik)
    print(f"  {'Tabel':<30}{'Status':<22}{'Build terakhir'}")
    print("  " + "-" * 66)
    for t in tabel:
        waktu = (t.waktu_build or "")[:19] or "-"
        tanda = " " if t.sehat else "!"
        print(f"  {tanda}{t.tabel:<29}{t.status:<22}{waktu}")

    # ------------------------------------------------------- drill-down
    garis(f"DATA DASAR — {args.metrik}")
    try:
        from backend.data_platform.semantic import semantic
        sl = semantic()
        if sl.punya_rincian(args.metrik):
            baris = sl.rincian(args.metrik)
            print(f"  {len(baris):,} baris mendasari angka ini. Lima pertama:\n")
            if baris:
                kolom = list(baris[0].keys())
                lebar = {k: max(len(k), *(len(str(r[k])) for r in baris[:5])) for k in kolom}
                print("  " + " | ".join(k.ljust(lebar[k]) for k in kolom))
                print("  " + "-+-".join("-" * lebar[k] for k in kolom))
                for r in baris[:5]:
                    print("  " + " | ".join(str(r[k]).ljust(lebar[k]) for k in kolom))
        else:
            print("  (metrik ini belum menyediakan drill-down)")
    except Exception as e:                           # noqa: BLE001
        print(f"  (tidak dapat mengambil data dasar: {str(e)[:60]})")

    # ----------------------------------------------------- analisis dampak
    if args.dampak:
        garis(f"ANALISIS DAMPAK — bila {args.dampak} berubah")
        hilir = L.hilir_dari(args.dampak)
        print(f"  {len(hilir)} model hilir akan terpengaruh:")
        for h in hilir:
            print(f"    - {h}")
        metrik = L.metrik_yang_memakai(args.dampak)
        if metrik:
            print(f"\n  {len(metrik)} metrik membaca tabel ini langsung:")
            for m in metrik:
                print(f"    - {m}")

    # -------------------------------------------------- ringkasan global
    garis("RINGKASAN KUALITAS SELURUH PLATFORM")
    r = Q.ringkasan()
    print(f"  Build terakhir : {(r.waktu_build or '')[:19]}"
          + (f"  ({r.umur_jam} jam lalu)" if r.umur_jam is not None else ""))
    print(f"  Model          : {r.model_sukses} sukses, {r.model_gagal} gagal")
    print(f"  Tes            : {r.tes_lulus} lulus, {r.tes_gagal} gagal")
    print(f"  Cakupan tes    : {r.cakupan_tes:.0%} tabel punya minimal satu tes")
    print(f"  Status         : {'SEHAT' if r.sehat else 'ADA MASALAH'}")

    if r.tabel_tanpa_tes:
        print(f"\n  {len(r.tabel_tanpa_tes)} tabel belum punya tes:")
        for t in r.tabel_tanpa_tes[:8]:
            print(f"    - {t}")
        if len(r.tabel_tanpa_tes) > 8:
            print(f"    ... dan {len(r.tabel_tanpa_tes) - 8} lainnya")

    bermasalah = [t for t in Q.tabel_bermasalah() if t.tes_gagal]
    if bermasalah:
        print(f"\n  {len(bermasalah)} tabel dengan tes GAGAL:")
        for t in bermasalah:
            print(f"    ! {t.tabel}: {t.status}")

    garis("CATATAN")
    print("  Seluruh informasi di atas dibaca dari artefak yang dihasilkan dbt")
    print("  (target/manifest.json dan target/run_results.json) — tidak ada yang")
    print("  dipelihara terpisah. Dengan begitu silsilah dan status kualitas")
    print("  selalu mencerminkan build terakhir, dan tidak bisa basi tanpa")
    print("  ketahuan.")


if __name__ == "__main__":
    main()
