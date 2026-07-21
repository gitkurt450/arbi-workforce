"""
demo_services.py — memperlihatkan apa yang dihasilkan Lapisan 4.

Menjalankan seluruh service dan menampilkan keluarannya, termasuk bukti
bahwa caching bekerja.

    python scripts/demo_services.py                  # DuckDB lokal
    python scripts/demo_services.py --target prod    # BigQuery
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
    print("\n" + "=" * 66)
    print(judul)
    print("=" * 66)


def main() -> None:
    p = argparse.ArgumentParser(description="Demo Lapisan 4 — Repository & Service")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
    p.add_argument("--project",  default=os.environ.get("GOOGLE_CLOUD_PROJECT", "helios-workforce"))
    p.add_argument("--dataset",  default=os.environ.get("BQ_DATASET", "analytics_hr"))
    p.add_argument("--location", default=os.environ.get("BQ_LOCATION", "EU"))
    args = p.parse_args()

    if args.target == "prod":
        os.environ.update({
            "BQ_ENABLED": "1",
            "GOOGLE_CLOUD_PROJECT": args.project,
            "BQ_DATASET": args.dataset,
            "BQ_LOCATION": args.location,
        })
    else:
        os.environ["BQ_ENABLED"] = "0"
        os.environ.setdefault("DUCKDB_PATH", str(ROOT / "helios.duckdb"))

    from backend.config.settings import reset_settings
    from backend.data_platform.cache import get_cache
    from backend.data_platform.connection import ConnectionManager
    from backend.services.services import get_services
    reset_settings()
    ConnectionManager.reset()

    svc = get_services()
    cache = get_cache()
    cache.bersihkan()

    # ---------------------------------------------------------------- KPI
    garis("KPI EKSEKUTIF — satu panggilan service")
    t0 = time.time()
    kpi = svc.executive.kpi()
    durasi_pertama = (time.time() - t0) * 1000
    for k, v in kpi.items():
        tampil = "(tidak tersedia)" if v is None else v
        print(f"  {k:22} {tampil}")

    # ------------------------------------------------------------ funnel
    garis("FUNNEL REKRUTMEN — konversi dihitung service, bukan UI")
    print(f"  {'Tahap':<14}{'Jumlah':>8}{'dari sebelumnya':>18}{'kumulatif':>12}")
    print("  " + "-" * 52)
    for t in svc.recruitment.funnel():
        konv = f"{t.konversi_dari_sebelumnya:.0%}" if t.konversi_dari_sebelumnya else "-"
        print(f"  {t.tahap:<14}{t.jumlah:>8}{konv:>18}{t.konversi_dari_awal:>11.1%}")
    kb = svc.recruitment.ringkasan()["kebocoran_terbesar"]
    if kb:
        print(f"\n  Kebocoran terbesar: {kb.tahap} "
              f"(hanya {kb.konversi_dari_sebelumnya:.0%} lolos dari tahap sebelumnya)")

    # --------------------------------------------------------- ringkasan
    garis("RINGKASAN KETENAGAKERJAAN")
    r = svc.workforce.ringkasan()
    print(f"  headcount          {r.headcount:,}")
    print(f"  attrition          {r.attrition:.1%}")
    print(f"  berisiko tinggi    {r.berisiko_tinggi:,}  ({r.proporsi_berisiko:.1%} dari headcount)")
    print(f"  tren               {len(r.tren)} kuartal"
          f"  ({r.tren[0][0]} {r.tren[0][1]:,} → {r.tren[-1][0]} {r.tren[-1][1]:,})" if r.tren else "")
    if r.ramalan:
        print(f"  ramalan            {len(r.ramalan)} kuartal ke depan")

    # ------------------------------------------------------------- skill
    garis("PRIORITAS RESKILLING")
    prioritas = svc.skill.prioritas(5)
    if prioritas:
        for s in prioritas:
            print(f"  {s.peringkat}. {s.skill:<26} gap {s.total_gap:,.0f}")
    else:
        print("  (prediction store belum tersedia — jalankan ml/run_ml.py 04)")

    # ------------------------------------------------------------ talent
    garis("DEPARTEMEN PALING BERISIKO")
    print(f"  {'Departemen':<26}{'risiko org':>12}{'attrition':>12}{'kesehatan':>11}")
    print("  " + "-" * 60)
    for d in svc.talent.departemen_paling_berisiko(5):
        print(f"  {d.departemen:<26}{d.skor_risiko_org:>12.3f}"
              f"{d.attrition:>12.3f}{d.kesehatan:>11.1f}")

    # ------------------------------------------------------------- cache
    garis("BUKTI CACHING")
    t0 = time.time()
    svc.executive.kpi()
    durasi_kedua = (time.time() - t0) * 1000
    print(f"  panggilan pertama (cache miss) : {durasi_pertama:8.1f} ms")
    print(f"  panggilan kedua   (cache hit)  : {durasi_kedua:8.1f} ms")
    if durasi_kedua > 0:
        print(f"  percepatan                     : {durasi_pertama / durasi_kedua:8.0f}x")
    st = cache.statistik()
    print(f"\n  {st['entri']} entri · {st['hit']} hit · {st['miss']} miss "
          f"· rasio hit {st['rasio_hit']:.0%} · TTL {st['ttl_detik']:.0f} detik")

    garis("SELESAI")
    print("  Lapisan 4 siap dikonsumsi Evidence Engine, Digital Twin, dan UI.")


if __name__ == "__main__":
    main()
