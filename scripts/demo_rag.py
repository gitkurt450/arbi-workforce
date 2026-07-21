"""
demo_rag.py — retrieval over policy documents.

    python scripts/demo_rag.py
    python scripts/demo_rag.py --tanya "what is our policy on promotion?"
    python scripts/demo_rag.py --daftar
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def rule(judul: str) -> None:
    print("\n" + "=" * 72)
    print(judul)
    print("=" * 72)


def main() -> None:
    p = argparse.ArgumentParser(description="Policy document retrieval")
    p.add_argument("--tanya", help="a single question")
    p.add_argument("--daftar", action="store_true", help="list the documents")
    p.add_argument("--batas", type=int, default=3)
    args = p.parse_args()

    from backend.knowledge.rag import get_index
    idx = get_index()

    rule("POLICY DOCUMENT INDEX")
    for k, v in idx.statistik().items():
        print(f"  {k:22} {v}")
    print()
    print("  Every document here is FICTIONAL — written for this demo dataset.")
    print("  They describe no real organisation and carry no legal weight.")

    if args.daftar:
        rule("DOCUMENTS")
        for d in idx.daftar_dokumen():
            print(f"  {d['title']:<38} {d['sections']:>2} sections   {d['source_file']}")
        return

    pertanyaan = [args.tanya] if args.tanya else [
        "what is our policy on promotion readiness?",
        "how should retention conversations be handled?",
        "can I work from another country?",
        "how is attrition calculated?",
        "what happens to my personal data?",
        "what is the capital of France?",
    ]

    rule("RETRIEVAL")
    for q in pertanyaan:
        print(f"\n  Q: {q}")
        hasil = idx.cari(q, batas=args.batas)
        if not hasil:
            print("     Nothing above threshold — this corpus does not cover it.")
            continue
        for h in hasil:
            print(f"     {h.skor:5.1f}  {h.chunk.citation}")
            print(f"            matched: {', '.join(h.istilah_cocok[:5])}")
            kutipan = " ".join(h.chunk.text.split())[:110]
            print(f'            "{kutipan}…"')

    rule("WHY LEXICAL RETRIEVAL")
    print("  Ten documents, fifty sections, clearly distinct topics. BM25 handles")
    print("  that well — and unlike a similarity score, it can name the terms")
    print("  that caused each match.")
    print()
    print("  The trade-off: a question phrased in entirely different vocabulary")
    print("  will retrieve poorly. At a few hundred documents, or a corpus where")
    print("  the same idea is worded many ways, dense retrieval wins.")
    print()
    print("  See docs/adr/007-lexical-retrieval-over-embeddings.md")


if __name__ == "__main__":
    main()
