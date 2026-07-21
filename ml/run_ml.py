"""
run_ml.py — menjalankan skrip SQL Lapisan 2 ke BigQuery.

Dibuat karena PowerShell tidak mendukung operator `<` untuk mengarahkan file
ke perintah. Runner ini bekerja di Windows, macOS, maupun Linux, dan memberi
laporan per-statement sehingga Anda tahu persis bagian mana yang gagal.

Prasyarat:
    pip install google-cloud-bigquery
    gcloud auth application-default login
    dbt build --target prod        -> 96 PASS

Cara pakai:
    python ml/run_ml.py                     # jalankan semua tahap berurutan
    python ml/run_ml.py 01                  # satu tahap saja
    python ml/run_ml.py 01 02 03            # beberapa tahap
    python ml/run_ml.py --dry-run           # tampilkan rencana, tanpa eksekusi
    python ml/run_ml.py --project helios-workforce --dataset analytics_hr
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ML_DIR = Path(__file__).resolve().parent

TAHAP = {
    "01": ("01_feature_tables.sql",   "Membuat 3 tabel fitur"),
    "02": ("02_train_models.sql",     "Melatih 3 model (1-3 menit)"),
    "03": ("03_evaluate.sql",         "Evaluasi 3 model terlatih"),
    "04": ("04_prediction_store.sql", "Menulis 6 tabel prediksi"),
    "05": ("05_verifikasi.sql",       "Verifikasi + evaluasi keadilan"),
}


def pecah_statement(sql: str) -> list[str]:
    """
    Pecah file SQL menjadi statement terpisah.

    PENTING: komentar dibuang LEBIH DULU, baru dipecah berdasarkan ';'.
    Bila urutannya dibalik, komentar yang memuat tanda ';' (misalnya
    "Perbedaan kecil wajar; selisih besar perlu ditindaklanjuti") akan
    memecah statement di tempat yang salah.
    """
    # 1) buang seluruh baris komentar
    tanpa_komentar = "\n".join(
        b for b in sql.split("\n") if not b.strip().startswith("--")
    )
    # 2) baru pecah berdasarkan titik-koma
    return [s.strip() for s in tanpa_komentar.split(";") if s.strip()]


def ringkas(stmt: str, panjang: int = 68) -> str:
    """Satu baris ringkas untuk ditampilkan di log."""
    satu = re.sub(r"\s+", " ", stmt).strip()
    return satu[:panjang] + ("…" if len(satu) > panjang else "")


def tampilkan_hasil(job) -> None:
    """Tampilkan hasil query bila ada baris yang dikembalikan."""
    try:
        rows = list(job.result())
    except Exception:
        return
    if not rows:
        return
    kolom = list(rows[0].keys())
    lebar = {k: max(len(str(k)), *(len(str(r[k])) for r in rows[:20])) for k in kolom}
    print("      " + " | ".join(str(k).ljust(lebar[k]) for k in kolom))
    print("      " + "-+-".join("-" * lebar[k] for k in kolom))
    for r in rows[:20]:
        print("      " + " | ".join(str(r[k]).ljust(lebar[k]) for k in kolom))
    if len(rows) > 20:
        print(f"      … {len(rows) - 20} baris lagi")


def main() -> None:
    p = argparse.ArgumentParser(description="Jalankan SQL Lapisan 2 ke BigQuery")
    p.add_argument("tahap", nargs="*", default=list(TAHAP),
                   help="tahap yang dijalankan (01..05). Kosong = semua.")
    p.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", "helios-workforce"))
    p.add_argument("--dataset", default=os.environ.get("BQ_DATASET", "analytics_hr"))
    p.add_argument("--location", default=os.environ.get("BQ_LOCATION", "EU"))
    p.add_argument("--dry-run", action="store_true", help="tampilkan rencana tanpa eksekusi")
    p.add_argument("--stop-on-error", action="store_true",
                   help="berhenti pada kegagalan pertama (default: lanjut)")
    args = p.parse_args()

    tahap = [t for t in args.tahap if t in TAHAP]
    if not tahap:
        sys.exit(f"Tahap tidak dikenal. Pilihan: {', '.join(TAHAP)}")

    print(f"Project  : {args.project}")
    print(f"Dataset  : {args.dataset}")
    print(f"Location : {args.location}")
    print(f"Tahap    : {', '.join(sorted(tahap))}\n")

    # baca & pecah semua tahap lebih dulu, agar kesalahan file ketahuan awal
    rencana = []
    for t in sorted(tahap):
        nama, judul = TAHAP[t]
        path = ML_DIR / nama
        if not path.exists():
            sys.exit(f"File tidak ditemukan: {path}")
        stmts = pecah_statement(path.read_text(encoding="utf-8"))
        rencana.append((t, nama, judul, stmts))

    if args.dry_run:
        print("DRY RUN — tidak ada yang dijalankan.\n")
        for t, nama, judul, stmts in rencana:
            print(f"  [{t}] {judul}  ({nama}, {len(stmts)} statement)")
            for i, s in enumerate(stmts, 1):
                print(f"        {i:>2}. {ringkas(s)}")
            print()
        return

    try:
        from google.cloud import bigquery
    except ImportError:
        sys.exit("google-cloud-bigquery belum terpasang.\n"
                 "Jalankan: pip install google-cloud-bigquery")

    client = bigquery.Client(project=args.project, location=args.location)

    total_ok = total_gagal = 0
    for t, nama, judul, stmts in rencana:
        print("=" * 68)
        print(f"[{t}] {judul}   ({nama})")
        print("=" * 68)

        for i, stmt in enumerate(stmts, 1):
            print(f"  {i:>2}/{len(stmts)}  {ringkas(stmt)}")
            try:
                job = client.query(stmt)
                job.result()
                dip = job.total_bytes_processed or 0
                print(f"       OK   ({dip / 1024:,.1f} KiB diproses)")
                tampilkan_hasil(job)
                total_ok += 1
            except Exception as e:
                pesan = str(e).split("\n")[0][:160]
                print(f"       GAGAL: {pesan}")
                total_gagal += 1
                if args.stop_on_error:
                    sys.exit(f"\nBerhenti pada kegagalan pertama ({nama}, statement {i}).")
        print()

    print("=" * 68)
    print(f"{total_ok} statement berhasil, {total_gagal} gagal.")
    if total_gagal == 0:
        print("SELESAI — lanjut ke tahap berikutnya.")
    else:
        print("ADA YANG GAGAL — periksa pesan di atas.")
    sys.exit(0 if total_gagal == 0 else 1)


if __name__ == "__main__":
    main()
