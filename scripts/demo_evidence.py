"""
demo_evidence.py — memperlihatkan cara kerja Evidence Engine (Lapisan 5).

Mengajukan beberapa pertanyaan, lalu menampilkan paket bukti yang dirakit —
termasuk bentuk persis yang akan diserahkan ke lapisan penalaran (LLM).

    python scripts/demo_evidence.py
    python scripts/demo_evidence.py --target prod
    python scripts/demo_evidence.py --tanya "Skill apa yang perlu dilatih?"
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

CONTOH = [
    "Berapa banyak karyawan yang berisiko keluar dan di departemen mana?",
    "Di mana funnel rekrutmen kita bocor?",
    "Skill apa yang paling perlu dilatih tahun ini?",
]


def main() -> None:
    p = argparse.ArgumentParser(description="Demo Evidence Engine")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
    p.add_argument("--tanya", help="ajukan satu pertanyaan tertentu")
    p.add_argument("--prompt", action="store_true",
                   help="tampilkan prompt lengkap yang diserahkan ke LLM")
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
    from backend.data_platform.connection import ConnectionManager
    from backend.evidence.engine import get_engine
    reset_settings()
    ConnectionManager.reset()

    eng = get_engine()
    pertanyaan_list = [args.tanya] if args.tanya else CONTOH

    for pertanyaan in pertanyaan_list:
        paket = eng.rakit(pertanyaan)
        layak, masalah = paket.validasi()

        print("\n" + "=" * 72)
        print(f"TANYA : {pertanyaan}")
        print(f"MAKSUD: {paket.maksud}   ·   keyakinan {paket.keyakinan}   "
              f"·   lapisan {', '.join(paket.lapisan_terpakai)}")
        print("=" * 72)

        for e in paket.bukti:
            if e.jenis == "seri" and isinstance(e.nilai, list):
                nilai = f"{len(e.nilai)} baris — " + ", ".join(
                    f"{l}={v}" for l, v in e.nilai[:3]
                ) + (" …" if len(e.nilai) > 3 else "")
            else:
                nilai = e.nilai
            print(f"  {e.id:<4} {e.pernyataan}")
            print(f"       = {nilai}")
            print(f"       sumber: {e.sumber} ({e.lapisan}) · grain: {e.grain}"
                  f" · aditif: {e.aditivitas}")

        if paket.peringatan:
            print("\n  PERINGATAN PEMAKAIAN:")
            for w in paket.peringatan:
                print(f"    ! {w}")

        if paket.sumber_tidak_tersedia:
            print("\n  SUMBER TIDAK TERSEDIA:")
            for s in paket.sumber_tidak_tersedia:
                print(f"    - {s}")

        print(f"\n  VALIDASI: {'LAYAK' if layak else 'TIDAK LAYAK — ' + '; '.join(masalah)}")

        if args.prompt:
            print("\n  ---- yang diserahkan ke LLM ----")
            for baris in paket.untuk_llm().split("\n"):
                print(f"  | {baris}")

    print("\n" + "=" * 72)
    print("Catatan: LLM hanya menerima paket di atas — tidak pernah menyentuh")
    print("database, tidak pernah melihat SQL. Setiap angka membawa sitasinya,")
    print("sehingga jawaban yang dihasilkan dapat ditelusuri dan diaudit.")


if __name__ == "__main__":
    main()
