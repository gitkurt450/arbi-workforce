"""
demo_llm.py — LLM Gateway: paket bukti menjadi jawaban tervalidasi.

    python scripts/demo_llm.py
    python scripts/demo_llm.py --tanya "Di mana funnel rekrutmen bocor?"
    python scripts/demo_llm.py --target prod
    python scripts/demo_llm.py --provider ollama          # perlu Ollama berjalan
    python scripts/demo_llm.py --uji-halusinasi           # bukti validator bekerja
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def garis(judul: str) -> None:
    print("\n" + "=" * 72)
    print(judul)
    print("=" * 72)


def uji_halusinasi(paket) -> None:
    """Perlihatkan bahwa jawaban karangan benar-benar terdeteksi."""
    from backend.reasoning.validator import validasi_jawaban

    kasus = {
        "Jujur — seluruh angka dari bukti":
            "Attrition sukarela 13,1% [E1] dengan 153 karyawan berisiko [E2] "
            "dari 3360 karyawan aktif [E4].",
        "Halusinasi — angka dikarang":
            "Attrition kita mencapai 24,7% [E1] dengan 892 karyawan berisiko "
            "[E2]. Tahun lalu angkanya 19,3%.",
        "Halusinasi — sitasi tidak ada":
            "Attrition 13,1% [E1] dan produktivitas naik 15% [E99].",
        "Tanpa sitasi — tidak dapat ditelusuri":
            "Attrition sukarela mencapai 13,1% dengan 153 karyawan berisiko.",
    }
    garis("UJI DETEKSI HALUSINASI")
    print("  Karena LLM hanya menerima paket bukti, setiap angka di jawabannya")
    print("  HARUS dapat ditemukan di paket itu. Yang tidak ada berarti dikarang.\n")
    for nama, jawaban in kasus.items():
        h = validasi_jawaban(jawaban, paket)
        tanda = "DITERIMA" if h.layak else "DITOLAK "
        print(f"  [{tanda}] {nama}")
        if h.angka_tak_terlacak:
            print(f"             angka dikarang: {', '.join(h.angka_tak_terlacak)}")
        for t in h.galat:
            if t.jenis == "sitasi":
                print(f"             {t.pesan}")
        print()


def main() -> None:
    p = argparse.ArgumentParser(description="Demo LLM Gateway")
    p.add_argument("--tanya", default="Berapa banyak karyawan yang berisiko keluar?")
    p.add_argument("--target", default="dev", choices=["dev", "prod"])
    p.add_argument("--provider", default=os.environ.get("LLM_PROVIDER", "mock"),
                   choices=["mock", "ollama"])
    p.add_argument("--prompt", action="store_true", help="tampilkan prompt yang dikirim")
    p.add_argument("--uji-halusinasi", action="store_true")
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
    os.environ["LLM_PROVIDER"] = args.provider

    from backend.config.settings import reset_settings
    from backend.data_platform.connection import ConnectionManager
    from backend.evidence.engine import get_engine
    from backend.reasoning.gateway import LLMGateway, buat_penyedia
    reset_settings()
    ConnectionManager.reset()

    paket = get_engine().rakit(args.tanya)

    if args.uji_halusinasi:
        uji_halusinasi(paket)
        return

    garis("PAKET BUKTI")
    print(f"  Pertanyaan : {args.tanya}")
    print(f"  Maksud     : {paket.maksud}")
    print(f"  Bukti      : {len(paket.bukti)} · keyakinan {paket.keyakinan:.0%}")
    print(f"  Lapisan    : {', '.join(paket.lapisan_terpakai)}")

    if args.prompt:
        garis("PROMPT YANG DIKIRIM KE LLM")
        print("  (perhatikan: tidak ada SQL, tidak ada akses basis data)\n")
        for baris in LLMGateway.bangun_prompt(paket).split("\n"):
            print(f"  | {baris}")

    gw = LLMGateway(penyedia=buat_penyedia(args.provider))
    garis(f"JAWABAN — penyedia: {args.provider}")
    j = gw.jawab(paket)
    for baris in j.teks.split("\n"):
        print(f"  {baris}")

    if j.catatan:
        print("\n  Catatan sistem:")
        for c in j.catatan:
            print(f"    - {c}")

    garis("VALIDASI JAWABAN")
    if j.validasi:
        print(f"  Status          : {'LAYAK' if j.layak else 'TIDAK LAYAK'}")
        print(f"  Sitasi dipakai  : {', '.join(j.validasi.sitasi_dipakai) or '-'}")
        print(f"  Angka diperiksa : {j.validasi.angka_ditemukan}")
        if j.validasi.angka_tak_terlacak:
            print(f"  ANGKA DIKARANG  : {', '.join(j.validasi.angka_tak_terlacak)}")
        for t in j.validasi.temuan:
            print(f"    {t}"[:110])

    garis("CATATAN")
    print("  Mode `mock` menyusun jawaban langsung dari bukti tanpa LLM. Ia tidak")
    print("  mungkin berhalusinasi, tetapi juga tidak menarik kesimpulan.")
    print()
    print("  Untuk jawaban naratif:")
    print("    ollama serve && ollama pull llama3.1")
    print("    python scripts/demo_llm.py --provider ollama")
    print()
    print("  Apa pun penyedianya, jawaban selalu divalidasi terhadap paket bukti")
    print("  sebelum dikembalikan — halusinasi terdeteksi, bukan diharapkan tidak ada.")


if __name__ == "__main__":
    main()
