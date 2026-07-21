"""
load_raw_bigquery.py — LAPISAN RAW untuk BigQuery.

Memuat 24 CSV Helios ke BigQuery sebagai tabel raw_*, dengan perilaku yang
IDENTIK dengan versi DuckDB (scripts/load_raw.py):

  - SEMUA kolom dipaksa bertipe STRING (setara all_varchar=true di DuckDB).
    Ini mencegah BigQuery menebak tipe dan gagal pada kolom seperti
    `required_readiness` yang berisi teks "High"/"Medium", atau kolom
    persentase yang berisi "12.1%".

  - WRITE_TRUNCATE: idempoten. Menjalankan skrip dua kali menghasilkan
    keadaan yang sama, tidak menggandakan data.

Prasyarat:
    pip install google-cloud-bigquery
    gcloud auth application-default login
    gcloud auth application-default set-quota-project <PROJECT_ID>
    Dataset sudah dibuat:
        CREATE SCHEMA IF NOT EXISTS `PROJECT.analytics_hr` OPTIONS(location='EU');

Jalankan:
    python scripts/load_raw_bigquery.py
    python scripts/load_raw_bigquery.py --project helios-workforce --dataset analytics_hr
    python scripts/load_raw_bigquery.py --dry-run      # lihat rencana, tanpa memuat
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


# --------------------------------------------------------------------------
def baca_header(path: Path) -> list[str]:
    """Ambil nama kolom dari baris pertama CSV."""
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        baris = next(csv.reader(f), [])
    return [k.strip() for k in baris]


def bersihkan_nama_kolom(nama: str) -> str:
    """
    BigQuery hanya menerima huruf, angka, dan garis bawah pada nama kolom,
    dan tidak boleh diawali angka.
    """
    aman = "".join(c if (c.isalnum() or c == "_") else "_" for c in nama)
    if aman and aman[0].isdigit():
        aman = "_" + aman
    return aman or "kolom_tanpa_nama"


def nama_tabel(path: Path) -> str:
    """raw_ + nama file, tanpa garis bawah di awal (mis. _latent_factors)."""
    return "raw_" + path.stem.lstrip("_")


# --------------------------------------------------------------------------
def main() -> None:
    p = argparse.ArgumentParser(description="Muat 24 CSV Helios ke BigQuery sebagai raw_*")
    p.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", "helios-workforce"))
    p.add_argument("--dataset", default=os.environ.get("BQ_DATASET", "analytics_hr"))
    p.add_argument("--location", default=os.environ.get("BQ_LOCATION", "EU"))
    p.add_argument("--dry-run", action="store_true", help="tampilkan rencana tanpa memuat")
    args = p.parse_args()

    files = sorted(DATA.glob("*.csv"))
    if not files:
        sys.exit(f"Tidak ada CSV di {DATA}")

    print(f"Project  : {args.project}")
    print(f"Dataset  : {args.dataset}")
    print(f"Location : {args.location}")
    print(f"File     : {len(files)} CSV\n")

    if args.dry_run:
        print("DRY RUN — tidak ada yang dimuat.\n")
        for f in files:
            kolom = baca_header(f)
            print(f"  {nama_tabel(f):<34} {len(kolom):>3} kolom (semua STRING)")
        print(f"\nTotal {len(files)} tabel akan dibuat di "
              f"{args.project}.{args.dataset}")
        return

    try:
        from google.cloud import bigquery
    except ImportError:
        sys.exit("google-cloud-bigquery belum terpasang.\n"
                 "Jalankan: pip install google-cloud-bigquery")

    client = bigquery.Client(project=args.project, location=args.location)

    # pastikan dataset ada
    dataset_id = f"{args.project}.{args.dataset}"
    try:
        client.get_dataset(dataset_id)
    except Exception:
        sys.exit(
            f"Dataset {dataset_id} belum ada.\n"
            f"Buat dulu di BigQuery Console:\n"
            f"  CREATE SCHEMA IF NOT EXISTS `{dataset_id}`\n"
            f"  OPTIONS (location = '{args.location}');"
        )

    total_baris = 0
    for f in files:
        tabel = nama_tabel(f)
        kolom = baca_header(f)

        # SEMUA kolom STRING — inilah kunci agar tidak ada tebakan tipe yang gagal
        schema = [
            bigquery.SchemaField(bersihkan_nama_kolom(k), "STRING")
            for k in kolom
        ]

        job_config = bigquery.LoadJobConfig(
            schema=schema,
            source_format=bigquery.SourceFormat.CSV,
            skip_leading_rows=1,                 # lewati baris header
            write_disposition="WRITE_TRUNCATE",  # idempoten
            allow_quoted_newlines=True,
            autodetect=False,                    # JANGAN menebak tipe
        )

        tabel_id = f"{dataset_id}.{tabel}"
        with f.open("rb") as fh:
            job = client.load_table_from_file(fh, tabel_id, job_config=job_config)
        job.result()  # tunggu selesai

        n = client.get_table(tabel_id).num_rows
        total_baris += n
        print(f"  {tabel:<34} {n:>7,} baris")

    print(f"\nSelesai. {len(files)} tabel raw ({total_baris:,} baris) siap di {dataset_id}")
    print("Langkah berikutnya:  dbt build --target prod")


if __name__ == "__main__":
    main()
