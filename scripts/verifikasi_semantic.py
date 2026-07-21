"""
verifikasi_semantic.py — menjalankan SELURUH metrik Semantic Layer.

Menggantikan verifikasi_kontrak.py: bukan lagi daftar SQL terpisah, melainkan
memanggil Semantic Layer yang sesungguhnya — sehingga yang diuji adalah kode
yang benar-benar dipakai lapisan di atasnya.

Jalankan:
    python scripts/verifikasi_semantic.py                    # DuckDB lokal
    python scripts/verifikasi_semantic.py --target prod      # BigQuery
    python scripts/verifikasi_semantic.py --katalog          # tampilkan metadata
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> None:
    p = argparse.ArgumentParser(description="Verifikasi Semantic Layer")
    p.add_argument("--target", default="dev", choices=["dev", "prod"],
                   help="dev = DuckDB lokal (default), prod = BigQuery")
    p.add_argument("--project",  default=os.environ.get("GOOGLE_CLOUD_PROJECT", "helios-workforce"))
    p.add_argument("--dataset",  default=os.environ.get("BQ_DATASET", "analytics_hr"))
    p.add_argument("--location", default=os.environ.get("BQ_LOCATION", "EU"))
    p.add_argument("--katalog", action="store_true", help="tampilkan katalog metrik + metadata")
    p.add_argument("--sumber", choices=["semua", "mart", "ml"], default="semua",
                   help="batasi pemeriksaan pada sumber tertentu. Dipakai CI: "
                        "metrik ML memerlukan prediction store yang hanya ada "
                        "di BigQuery, sehingga tidak dapat diperiksa lokal.")
    args = p.parse_args()

    if args.target == "prod":
        os.environ["BQ_ENABLED"] = "1"
        os.environ["GOOGLE_CLOUD_PROJECT"] = args.project
        os.environ["BQ_DATASET"] = args.dataset
        os.environ["BQ_LOCATION"] = args.location
    else:
        os.environ["BQ_ENABLED"] = "0"
        os.environ.setdefault("DUCKDB_PATH", str(ROOT / "helios.duckdb"))

    from backend.config.settings import reset_settings
    from backend.data_platform.connection import ConnectionManager
    from backend.data_platform.semantic import METRICS, semantic
    reset_settings()
    ConnectionManager.reset()

    sl = semantic()

    if args.katalog:
        print("KATALOG METRIK SEMANTIC LAYER")
        print("=" * 76)
        sumber_sekarang = None
        for d in sl.catalogue_detail():
            if d["source"] != sumber_sekarang:
                sumber_sekarang = d["source"]
                judul = "MART (Lapisan 1)" if sumber_sekarang == "mart" else "PREDICTION STORE (Lapisan 2)"
                print(f"\n--- {judul} ---\n")
            print(f"  {d['name']}")
            print(f"      {d['description']}")
            print(f"      grain: {d['grain']} · aditif: {d['additivity']} · jenis: {d['kind']}")
            if d["catatan"]:
                print(f"      catatan: {d['catatan']}")
            print()
        print("=" * 76)
        print(f"{len(METRICS)} metrik terdaftar.")
        return

    kesehatan = sl.cm.health()
    print("VERIFIKASI SEMANTIC LAYER")
    print("=" * 60)
    print(f"Backend : {kesehatan['backend']}")
    for k, v in kesehatan.items():
        if k not in ("backend",):
            print(f"{k.capitalize():8}: {v}")
    print()

    lulus = gagal = 0
    daftar_sumber = [("mart", "Metrik dari MART (Lapisan 1)"),
                     ("ml", "Metrik dari PREDICTION STORE (Lapisan 2)")]
    if args.sumber != "semua":
        daftar_sumber = [x for x in daftar_sumber if x[0] == args.sumber]

    for sumber, judul in daftar_sumber:
        nama_list = sl.by_source(sumber)
        if not nama_list:
            continue
        print(f"{judul}:")
        for nama in nama_list:
            m = METRICS[nama]
            try:
                if m.kind == "scalar":
                    hasil = sl.scalar(nama)
                else:
                    hasil = f"{len(sl.series(nama))} baris"
                print(f"  OK  {nama:<30} = {hasil}")
                lulus += 1
            except Exception as e:                    # noqa: BLE001
                pesan = str(e).split("\n")[0][:60]
                print(f"  XX  {nama:<30} {pesan}")
                gagal += 1
        print()

    print("=" * 60)
    lingkup = "" if args.sumber == "semua" else f" (lingkup: {args.sumber})"
    print(f"{lulus}/{lulus + gagal} metrik berjalan{lingkup}.")
    if gagal == 0:
        print("SEMANTIC LAYER SIAP — lapisan di atasnya dapat mengonsumsinya.")
    else:
        print("ADA METRIK GAGAL.")
        print("Bila yang gagal metrik ML, pastikan ml/run_ml.py 04 sudah dijalankan.")
    sys.exit(0 if gagal == 0 else 1)


if __name__ == "__main__":
    main()
