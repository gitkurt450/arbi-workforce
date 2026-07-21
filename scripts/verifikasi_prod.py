"""
verifikasi_prod.py — does BigQuery match what this repository defines?

WHY THIS EXISTS

Only part of the repository lives in the warehouse. dbt models and seeds are
materialised into BigQuery; the Python layers are not. After pulling a new
version it is easy to update the code, forget the warehouse, and then spend
time puzzling over stale values on screen.

This script compares a handful of things that are cheap to check and quick to
get wrong, and says plainly which side is behind.

    python scripts/verifikasi_prod.py                 # local DuckDB
    python scripts/verifikasi_prod.py --target prod   # BigQuery
"""
from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def rule(judul: str) -> None:
    print("\n" + "=" * 68)
    print(judul)
    print("=" * 68)


def main() -> None:
    p = argparse.ArgumentParser(description="Check the warehouse against this repository")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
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
    reset_settings()
    ConnectionManager.reset()

    cm = get_connection()
    prefix = ""
    if getattr(cm, "backend", "duckdb") == "bigquery":
        s = cm.settings.bigquery
        prefix = f"`{s.project}.{s.dataset}`."

    rule("WAREHOUSE CHECK")
    print(f"  Target   : {cm.backend}"
          + (f" · {args.project}.{args.dataset}" if cm.backend == "bigquery" else ""))

    masalah: list[str] = []
    lulus = 0

    def periksa(nama: str, ok: bool, detail: str = "") -> None:
        nonlocal lulus
        print(f"  {'OK  ' if ok else 'STALE'} {nama}" + (f"  —  {detail}" if detail else ""))
        if ok:
            lulus += 1
        else:
            masalah.append(nama)

    # ---- 1. tables that should exist ----
    rule("1 · Expected tables")
    diharapkan = ["dim_employee", "dim_department", "dim_kurs", "dim_skill",
                  "fact_attrition", "fact_payroll", "fact_attrition_cost",
                  "fact_budget_projection", "fact_talent_pool",
                  "fact_hiring_plan", "fact_future_skill_readiness",
                  "fact_attrition_monthly", "fact_engagement_yearly"]
    for t in diharapkan:
        try:
            n = cm.query(f"SELECT COUNT(*) AS n FROM {prefix}{t}")[0]["n"]
            periksa(t, n > 0, f"{n:,} rows")
        except Exception as e:                       # noqa: BLE001
            periksa(t, False, str(e).split("\n")[0][:52])

    # ---- 2. seed content matches the repository ----
    rule("2 · Seed contents")
    berkas = ROOT / "seeds" / "asumsi_biaya.csv"
    with berkas.open(encoding="utf-8") as f:
        harapan = {b["parameter"] for b in csv.DictReader(f)}
    try:
        nyata = {r["parameter"] for r in
                 cm.query(f"SELECT parameter FROM {prefix}stg_asumsi_biaya")}
        periksa("asumsi_biaya parameters", harapan == nyata,
                f"repo {sorted(harapan)[:2]}… vs warehouse {sorted(nyata)[:2]}…")
        if harapan != nyata:
            print(f"        only in repo      : {sorted(harapan - nyata)}")
            print(f"        only in warehouse : {sorted(nyata - harapan)}")
    except Exception as e:                           # noqa: BLE001
        periksa("asumsi_biaya parameters", False, str(e).split("\n")[0][:52])

    # ---- 3. text that reaches the interface ----
    rule("3 · Interface text")
    try:
        arahan = {r["arahan_bangun_beli"] for r in
                  cm.query(f"SELECT DISTINCT arahan_bangun_beli FROM {prefix}fact_talent_pool")}
        inggris = {"no gap", "recruiting is faster",
                   "mix of training and hiring", "train internally"}
        periksa("build-vs-buy guidance is English", arahan <= inggris,
                ", ".join(sorted(arahan))[:56])
    except Exception as e:                           # noqa: BLE001
        periksa("build-vs-buy guidance", False, str(e).split("\n")[0][:52])

    # ---- 4. headline figures ----
    rule("4 · Headline figures")
    for nama, sql, harap in [
        ("headcount", f"SELECT COUNT(*) AS v FROM {prefix}dim_employee WHERE is_active", 3360),
        ("payroll (EUR millions)",
         f"SELECT ROUND(SUM(total_kompensasi_eur)/1000000) AS v FROM {prefix}fact_payroll", None),
    ]:
        try:
            v = cm.query(sql)[0]["v"]
            periksa(nama, harap is None or v == harap, f"{v:,}")
        except Exception as e:                       # noqa: BLE001
            periksa(nama, False, str(e).split("\n")[0][:52])

    # ---- verdict ----
    rule("VERDICT")
    if not masalah:
        print(f"  {lulus} checks passed. The warehouse matches this repository.")
        sys.exit(0)

    print(f"  {len(masalah)} of {lulus + len(masalah)} checks are behind:\n")
    for m in masalah:
        print(f"    - {m}")
    print("\n  The warehouse holds an older version of the dbt models or seeds.")
    print("  Rebuild it:\n")
    print(f"    dbt build --target {'prod' if args.target == 'prod' else 'dev'}")
    print("\n  Python code (backend/, app/) is not stored in the warehouse and")
    print("  needs no rebuild — only dbt models and seeds do.")
    sys.exit(1)


if __name__ == "__main__":
    main()
