"""
demo_orkestrasi.py — planning, gap-checking and critique.

    python scripts/demo_orkestrasi.py
    python scripts/demo_orkestrasi.py --tanya "your question"
    python scripts/demo_orkestrasi.py --kritik   # show the critic catching things
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def rule(judul: str) -> None:
    print("\n" + "=" * 72)
    print(judul)
    print("=" * 72)


def demo_kritik() -> None:
    from backend.evidence.engine import get_engine
    from backend.reasoning.orchestrator import Critic

    paket = get_engine().rakit("What does turnover cost us?")
    c = Critic()

    kasus = {
        "Honest — names its assumptions":
            "Attrition is 13.1% [E1] and costs EUR 46.9M [E6], based on "
            "stated assumptions.",
        "Infers cause from association":
            "Attrition is 13.1% [E1] because organisation health is low.",
        "Predicts an outcome":
            "Attrition is 13.1% [E1]. Raising pay will reduce it by two points.",
        "Uses an assumption silently":
            "Turnover costs EUR 46.9M [E6], or 12.8% of payroll [E7].",
    }

    rule("CRITIC — checks the reasoning, not the figures")
    print("  The figure validator already matches every number against the")
    print("  evidence. These checks look at what the answer claims instead.\n")
    for nama, teks in kasus.items():
        k = c.periksa("What does turnover cost us?", teks, paket)
        print(f"  [{'CLEAN ' if k.bersih else 'FLAGGED'}] {nama}")
        for t in k.temuan:
            print(f"            {t}")
        print()


def main() -> None:
    p = argparse.ArgumentParser(description="Orchestration demo")
    p.add_argument("--tanya")
    p.add_argument("--kritik", action="store_true")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
    args = p.parse_args()

    if args.target == "prod":
        os.environ.update({"BQ_ENABLED": "1"})
    else:
        os.environ["BQ_ENABLED"] = "0"
        os.environ.setdefault("DUCKDB_PATH", str(ROOT / "helios.duckdb"))

    from backend.config.settings import reset_settings
    from backend.data_platform.connection import ConnectionManager
    reset_settings()
    ConnectionManager.reset()

    if args.kritik:
        demo_kritik()
        return

    from backend.reasoning.orchestrator import Orchestrator
    o = Orchestrator()

    pertanyaan = [args.tanya] if args.tanya else [
        "Why is attrition high in IT Internal and what should we do about it?",
        "What skills are we missing and should we train or hire?",
        "Who is at risk of leaving?",
    ]

    for q in pertanyaan:
        h = o.tanya(q)
        rule(q)
        print(f"  Plan      : {'compound' if h.rencana.majemuk else 'single'} "
              f"— {h.rencana.alasan}")
        if h.rencana.majemuk:
            for s in h.rencana.sub_pertanyaan:
                print(f"              → {s}")
        print(f"  Rounds    : {h.putaran}")
        print(f"  Coverage  : {'covered' if h.kesenjangan.tertutup else 'gaps: ' + ', '.join(h.kesenjangan.hilang)}")
        print(f"  Evidence  : {len(h.paket.bukti)} across {', '.join(h.paket.lapisan_terpakai)}")
        print(f"  Validation: {'accepted' if h.jawaban.layak else 'rejected'}")
        print(f"  Critique  : {'clean' if h.kritik.bersih else f'{len(h.kritik.temuan)} findings'}")
        for t in h.kritik.temuan:
            print(f"              · {t}")
        for c in h.catatan:
            print(f"  Note      : {c}")

    rule("HOW THIS IS ORCHESTRATED")
    print("  Ordinary code. No agent decides what happens next, nothing calls")
    print("  itself, and the loop is bounded at two assembly rounds.")
    print()
    print("  Each role closes a gap that was demonstrated first:")
    print("    Planner     compound questions got one collector")
    print("    Gap check   one pass, no way to notice thin evidence")
    print("    Critic      nothing checked the reasoning, only the figures")
    print()
    print("  The critique is shown beside the answer, never used to rewrite it.")
    print("  See docs/adr/008-three-roles-not-an-agent-framework.md")


if __name__ == "__main__":
    main()
