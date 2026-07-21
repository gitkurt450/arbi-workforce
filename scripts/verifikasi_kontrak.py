"""
verifikasi_kontrak.py — memastikan mart memenuhi kontrak Semantic Layer.

Menjalankan 16 metrik yang didefinisikan backend/data_platform/semantic.py
terhadap mart hasil dbt. Bila semuanya berjalan, lapisan di atasnya
(analytics, ML, evidence engine, digital twin, Streamlit) dijamin bisa membaca.

Mendukung DUA mesin:
    python scripts/verifikasi_kontrak.py                    # DuckDB (lokal)
    python scripts/verifikasi_kontrak.py --target prod      # BigQuery
    python scripts/verifikasi_kontrak.py --target prod --project helios-workforce
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "helios.duckdb"

SKALAR = {
    "headcount":           "SELECT COUNT(*) AS value FROM {p}dim_employee WHERE is_active",
    "high_risk_count":     "SELECT COUNT(*) AS value FROM {p}dim_employee WHERE is_high_risk",
    # CATATAN: penyebut memakai karyawan AKTIF (bukan seluruh dim_employee).
    # Lihat README bagian 4 — ini perbaikan yang perlu diterapkan di semantic.py.
    "voluntary_attrition": "SELECT ROUND(SUM(exits)*1.0/"
                           "(SELECT COUNT(*) FROM {p}dim_employee WHERE is_active),3) AS value "
                           "FROM {p}fact_attrition",
    "succession_coverage": "SELECT ROUND(AVG(coverage),4) AS value FROM {p}fact_succession",
    "completed_hires":      "SELECT MAX(CASE WHEN stage='Hired' THEN candidates END) AS value "
                           "FROM {p}fact_recruitment_funnel",
}

SERI = {
    "attrition_by_department":  "SELECT d.department_name AS label, f.attrition AS value FROM {p}fact_attrition f JOIN {p}dim_department d ON d.department_key=f.department_key ORDER BY f.attrition DESC",
    "headcount_by_department":  "SELECT department_name AS label, headcount AS value FROM {p}dim_department ORDER BY headcount DESC",
    "headcount_by_location":    "SELECT country AS label, headcount AS value FROM {p}dim_location ORDER BY headcount DESC",
    "headcount_trend":          "SELECT q.quarter AS label, f.headcount AS value FROM {p}fact_workforce_snapshot f JOIN {p}dim_date q ON q.date_key=f.date_key ORDER BY f.date_key",
    "recruitment_funnel":       "SELECT stage AS label, candidates AS value FROM {p}fact_recruitment_funnel ORDER BY stage_order",
    "learning_completion":      "SELECT program AS label, completion AS value FROM {p}fact_learning ORDER BY completion DESC",
    "avg_salary_by_department": "SELECT d.department_name AS label, f.avg_salary_eur AS value FROM {p}fact_compensation f JOIN {p}dim_department d ON d.department_key=f.department_key ORDER BY f.avg_salary_eur DESC",
    "compa_ratio_by_department":"SELECT d.department_name AS label, f.compa_ratio AS value FROM {p}fact_compensation f JOIN {p}dim_department d ON d.department_key=f.department_key",
    "org_health_by_department": "SELECT department_name AS label, health AS value FROM {p}dim_department ORDER BY health DESC",
    "engagement_by_department": "SELECT d.department_name AS label, f.engagement AS value FROM {p}fact_engagement f JOIN {p}dim_department d ON d.department_key=f.department_key ORDER BY f.engagement DESC",
    "succession_by_role":       "SELECT role AS label, coverage AS value FROM {p}fact_succession ORDER BY coverage",
}


def jalankan_duckdb():
    try:
        import duckdb
    except ImportError:
        sys.exit("duckdb belum terpasang. Jalankan: pip install duckdb")
    if not DB.exists():
        sys.exit(f"{DB.name} belum ada. Jalankan: python scripts/load_raw.py && dbt build")
    con = duckdb.connect(str(DB))
    return lambda sql: con.execute(sql).fetchall(), ""


def jalankan_bigquery(project: str, dataset: str, location: str):
    try:
        from google.cloud import bigquery
    except ImportError:
        sys.exit("google-cloud-bigquery belum terpasang.\n"
                 "Jalankan: pip install google-cloud-bigquery")
    client = bigquery.Client(project=project, location=location)
    prefix = f"`{project}.{dataset}`."
    return lambda sql: [tuple(r.values()) for r in client.query(sql).result()], prefix


def main() -> None:
    p = argparse.ArgumentParser(description="Verifikasi kontrak Semantic Layer")
    p.add_argument("--target", default="dev", choices=["dev", "prod"],
                   help="dev = DuckDB lokal (default), prod = BigQuery")
    p.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", "helios-workforce"))
    p.add_argument("--dataset", default=os.environ.get("BQ_DATASET", "analytics_hr"))
    p.add_argument("--location", default=os.environ.get("BQ_LOCATION", "EU"))
    args = p.parse_args()

    if args.target == "prod":
        query, prefix = jalankan_bigquery(args.project, args.dataset, args.location)
        mesin = f"BigQuery ({args.project}.{args.dataset})"
    else:
        query, prefix = jalankan_duckdb()
        mesin = "DuckDB (lokal)"

    lulus = gagal = 0
    print("VERIFIKASI KONTRAK SEMANTIC LAYER")
    print("=" * 56)
    print(f"Mesin: {mesin}\n")

    print("Metrik skalar:")
    for nama, sql in SKALAR.items():
        try:
            hasil = query(sql.format(p=prefix))
            nilai = hasil[0][0] if hasil else None
            print(f"  OK  {nama:<24} = {nilai}")
            lulus += 1
        except Exception as e:
            print(f"  XX  {nama:<24} {str(e)[:60]}")
            gagal += 1

    print("\nMetrik seri:")
    for nama, sql in SERI.items():
        try:
            r = query(sql.format(p=prefix))
            print(f"  OK  {nama:<26} {len(r):>3} baris")
            lulus += 1
        except Exception as e:
            print(f"  XX  {nama:<26} {str(e)[:60]}")
            gagal += 1

    print("\n" + "=" * 56)
    print(f"{lulus}/{lulus + gagal} metrik berjalan.")
    print("KONTRAK TERPENUHI — mart siap dikonsumsi lapisan di atasnya."
          if gagal == 0 else "ADA METRIK GAGAL — periksa mart Anda.")
    sys.exit(0 if gagal == 0 else 1)


if __name__ == "__main__":
    main()
