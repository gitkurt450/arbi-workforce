"""
demo_decision.py — Lapisan 6: Decision Intelligence & Digital Twin.

    python scripts/demo_decision.py
    python scripts/demo_decision.py --target prod
    python scripts/demo_decision.py --tanya "Skill apa yang perlu dilatih?"
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> None:
    p = argparse.ArgumentParser(description="Demo Lapisan 6")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
    p.add_argument("--tanya", default="Berapa banyak karyawan yang berisiko keluar?")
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
    from backend.data_platform.connection import ConnectionManager
    from backend.decision.decision import get_decision_engine
    from backend.decision.digital_twin import (
        Skenario, get_twin, keadaan_dari_bukti,
    )
    from backend.evidence.engine import get_engine
    reset_settings()
    ConnectionManager.reset()

    paket = get_engine().rakit(args.tanya)
    rek = get_decision_engine().susun(paket)

    print("\n" + "=" * 74)
    print("DECISION INTELLIGENCE")
    print("=" * 74)
    print(f"TANYA   : {args.tanya}")
    print(f"SITUASI : {rek.situasi}")
    print(f"Keyakinan bukti: {rek.keyakinan_bukti}\n")

    for o in rek.opsi:
        print(f"  [{o.kode}] {o.judul}")
        print(f"       {o.tindakan}")
        print(f"       dampak {o.dampak_tingkat} · biaya {o.biaya_relatif} "
              f"· risiko {o.risiko} · horizon {o.horizon} "
              f"· keyakinan {o.keyakinan:.0%}")
        print("       ASUMSI:")
        for a in o.asumsi:
            print(f"         - {a}")
        if o.catatan:
            print(f"       catatan: {o.catatan}")
        print()

    if rek.peringatan:
        print("  PERINGATAN:")
        for w in rek.peringatan:
            print(f"    ! {w[:110]}")

    # ------------------------------------------------------- digital twin
    try:
        awal = keadaan_dari_bukti(paket)
    except Exception as e:                              # noqa: BLE001
        print(f"\n  (simulasi dilewati: {e})")
        return

    twin = get_twin()
    print("\n" + "=" * 74)
    print("DIGITAL TWIN — simulasi skenario")
    print("=" * 74)
    print(f"Keadaan sekarang: headcount {awal.headcount:,} · "
          f"attrition {awal.attrition_tahunan:.1%} · "
          f"keluar {awal.keluar_per_tahun:,.0f}/tahun · "
          f"rekrut {awal.perekrutan_per_tahun:,}/tahun\n")

    skenario = [
        Skenario("Tanpa intervensi"),
        Skenario("Retensi berhasil sedang", perubahan_attrition=-0.02),
        Skenario("Retensi berhasil kuat",   perubahan_attrition=-0.04),
        Skenario("Rekrutmen ditingkatkan",  perubahan_perekrutan=+0.30),
        Skenario("Attrition memburuk",      perubahan_attrition=+0.02),
    ]
    print(f"  {'Skenario':<28}{'headcount':>12}{'selisih':>10}{'attrition':>12}")
    print("  " + "-" * 62)
    for hasil in twin.bandingkan(awal, skenario):
        print(f"  {hasil.skenario.nama:<28}{hasil.headcount_akhir:>12,.0f}"
              f"{hasil.selisih_headcount:>+10,.0f}{hasil.attrition_baru:>11.1%}")

    dasar = twin.simulasi(awal, Skenario("dasar"))
    if dasar.peringatan:
        print("\n  PERINGATAN SIMULASI:")
        for w in dasar.peringatan:
            print(f"    ! {w}")

    print("\n  ASUMSI YANG BERLAKU UNTUK SEMUA SKENARIO:")
    for a in twin.ASUMSI_DASAR:
        print(f"    - {a}")

    # ------------------------------------------------------- sensitivitas
    print("\n" + "=" * 74)
    print("ANALISIS SENSITIVITAS — seberapa peka hasil terhadap asumsi")
    print("=" * 74)
    print(f"  {'perubahan attrition':<24}{'headcount setahun lagi':>26}")
    print("  " + "-" * 50)
    for delta, hc in twin.sensitivitas(awal):
        tanda = " <- tanpa intervensi" if delta == 0 else ""
        print(f"  {delta:>+18.0%}{hc:>26,}{tanda}")

    print("\n  Rentang ini lebih jujur daripada satu angka: ia memperlihatkan")
    print("  seberapa besar hasil bergantung pada asumsi yang belum tentu benar.")


if __name__ == "__main__":
    main()
