"""
bukti_gudang.py — ask the warehouse to describe itself.

    python scripts/bukti_gudang.py                # local: reports honestly
    python scripts/bukti_gudang.py --target prod  # BigQuery: the real proof
    python scripts/bukti_gudang.py --target prod --json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def rule(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


def main() -> None:
    p = argparse.ArgumentParser(description="Warehouse execution proof")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
    p.add_argument("--json", action="store_true", help="machine-readable output")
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
    from backend.governance.warehouse_proof import get_proof
    reset_settings()
    ConnectionManager.reset()

    proof = get_proof()

    if args.json:
        print(json.dumps(proof.as_dict(), indent=2, default=str))
        return

    rule("WAREHOUSE PROOF")
    print(f"  {proof.summary()}")
    print(f"  Checked at {proof.checked_at}")

    if not proof.is_warehouse:
        print()
        for n in proof.notes:
            print(f"  - {n}")
        rule("WHY THIS MATTERS")
        print("  Running locally, there is nothing to prove and nothing is claimed.")
        print("  Re-run with --target prod to see the warehouse describe itself.")
        return

    # ---------------------------------------------------- live query
    if proof.live_query:
        lq = proof.live_query
        rule("LIVE QUERY — executed just now")
        print(f"  {lq['sql']}")
        print()
        print(f"  Result         {lq.get('result')}")
        print(f"  Job ID         {lq.get('job_id')}")
        print(f"  Region         {lq.get('location')}")
        print(f"  Bytes scanned  {(lq.get('bytes_processed') or 0):,}")
        print(f"  Bytes billed   {(lq.get('bytes_billed') or 0):,}")
        print(f"  Cache hit      {lq.get('cache_hit')}")
        print(f"  Duration       {lq.get('duration_ms')} ms")
        print()
        print("  Run this again — the job ID changes every time.")
        print("  A static fixture cannot do that.")

    # ---------------------------------------------------- storage
    if proof.tables:
        rule("PHYSICAL STORAGE — reported by BigQuery, not counted by us")
        print(f"  {'Table':<34}{'Rows':>10}{'MB':>9}  Created")
        print("  " + "-" * 68)
        for t in proof.tables:
            print(f"  {t.table:<34}{(t.rows or 0):>10,}{(t.mb or 0):>9.3f}"
                  f"  {t.last_modified or '-'}")
        print("  " + "-" * 68)
        print(f"  {'TOTAL':<34}{proof.total_rows:>10,}{proof.total_mb:>9.2f}")

    # ---------------------------------------------------- job history
    if proof.jobs:
        rule("RECENT JOBS — BigQuery's own execution log")
        print(f"  {'Job ID':<32}{'Bytes':>12}{'Slot ms':>10}{'Cache':>7}")
        print("  " + "-" * 62)
        for j in proof.jobs:
            print(f"  {j.job_id[:30]:<32}{(j.total_bytes_processed or 0):>12,}"
                  f"{(j.total_slot_ms or 0):>10,}{str(j.cache_hit):>7}")

    if proof.notes:
        rule("NOTES")
        for n in proof.notes:
            print(f"  - {n}")

    rule("HOW TO VERIFY THIS YOURSELF")
    print("  The queries above are plain INFORMATION_SCHEMA selects. Read them")
    print("  in backend/governance/warehouse_proof.py — nothing is hidden.")
    print()
    print("  Three things are hard to fake together:")
    print("    1. Job IDs change on every run and follow BigQuery's format.")
    print("    2. Bytes scanned scale with the storage sizes reported above.")
    print("    3. Latency is 300-2000 ms here versus 1-50 ms on local DuckDB.")
    print()
    print("  Run the same script locally (no --target prod) and it will say so.")


if __name__ == "__main__":
    main()
