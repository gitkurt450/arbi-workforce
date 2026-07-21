"""
perbarui_kurs.py — memperbarui kurs periodik dari sumber resmi.

MENGAPA PERIODIK, BUKAN HARIAN:
Kurs harian membuat angka payroll berubah setiap hari tanpa ada perubahan pada
data tenaga kerja — laporan bulan lalu tidak lagi dapat direproduksi. Praktik
lazim pelaporan adalah mengunci satu kurs untuk seluruh periode, biasanya
rata-rata bulan sebelumnya.

Skrip ini mengambil kurs rata-rata sebuah bulan, lalu MENAMBAHKANNYA sebagai
periode baru di seed. Periode lama tidak pernah diubah — sehingga laporan lama
tetap menghasilkan angka yang sama bila dijalankan ulang.

Sumber: Frankfurter (data European Central Bank, tanpa kunci API).

    python scripts/perbarui_kurs.py --periode 2025-01
    python scripts/perbarui_kurs.py --periode 2025-01 --dry-run
    python scripts/perbarui_kurs.py --periode 2025-01 --mock    # tanpa jaringan
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "seeds" / "kurs_mata_uang.csv"

MATA_UANG = ["SGD", "USD"]          # EUR adalah acuan, kursnya selalu 1,0
BATAS_PERUBAHAN = 0.15              # perubahan >15% dari periode sebelumnya ditolak
SUMBER_URL = "https://api.frankfurter.app"

# Dipakai mode --mock dan sebagai cadangan bila jaringan gagal.
KURS_CADANGAN = {"SGD": 0.6900, "USD": 0.9200}


# ---------------------------------------------------------------- utilitas
def rentang_bulan(periode: str) -> tuple[date, date]:
    """'2025-01' -> (2025-01-01, 2025-01-31)"""
    tahun, bulan = (int(x) for x in periode.split("-"))
    awal = date(tahun, bulan, 1)
    akhir = (date(tahun + 1, 1, 1) if bulan == 12 else date(tahun, bulan + 1, 1))
    return awal, date.fromordinal(akhir.toordinal() - 1)


def validasi_periode(periode: str) -> str:
    try:
        datetime.strptime(periode, "%Y-%m")
    except ValueError:
        raise SystemExit(f"Format periode harus YYYY-MM, bukan '{periode}'.")
    return periode


# ------------------------------------------------------------- pengambilan
def ambil_kurs(periode: str, timeout: int = 20) -> tuple[dict[str, float], str]:
    """
    Ambil kurs RATA-RATA sebuah bulan dari Frankfurter (data ECB).

    Mengembalikan (kurs, keterangan_sumber). Bila gagal, melempar RuntimeError
    agar pemanggil dapat memutuskan: batalkan, atau pakai kurs cadangan.
    """
    awal, akhir = rentang_bulan(periode)
    url = (f"{SUMBER_URL}/{awal}..{akhir}"
           f"?from=EUR&to={','.join(MATA_UANG)}")
    # Sebagian layanan menolak permintaan tanpa User-Agent dengan HTTP 403.
    permintaan = urllib.request.Request(
        url, headers={"User-Agent": "helios-platform/1.0 (dbt seed updater)"}
    )
    try:
        with urllib.request.urlopen(permintaan, timeout=timeout) as r:
            data = json.loads(r.read())
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as e:
        raise RuntimeError(
            f"Tidak dapat menghubungi {SUMBER_URL}: {e}\n\n"
            f"Kemungkinan penyebab:\n"
            f"  - layanan menolak permintaan (403) atau sedang tidak tersedia\n"
            f"  - jaringan Anda memblokir domain tersebut\n\n"
            f"Pilihan:\n"
            f"  - isi kurs manual di seeds/kurs_mata_uang.csv, atau\n"
            f"  - jalankan dengan --mock untuk memakai kurs cadangan, atau\n"
            f"  - gunakan --sumber untuk menunjuk penyedia lain"
        ) from e

    harian = data.get("rates", {})
    if not harian:
        raise RuntimeError(f"Tidak ada data kurs untuk periode {periode}.")

    # ARAH KURS — mudah keliru, dan akibatnya besar:
    #   API mengembalikan  1 EUR = 1,4095 SGD   (from=EUR, to=SGD)
    #   yang kita butuhkan 1 SGD = 0,7095 EUR   (kolom kurs_ke_eur)
    # Kolom itu dipakai sebagai `gaji * kurs_ke_eur`, sehingga harus DIBALIK.
    # Tanpa pembalikan, gaji Singapura tampak dua kali lipat.
    kurs: dict[str, float] = {}
    for mu in MATA_UANG:
        nilai = [hari[mu] for hari in harian.values() if mu in hari]
        if not nilai:
            raise RuntimeError(f"Kurs {mu} tidak tersedia untuk periode {periode}.")
        rata_eur_ke_mu = sum(nilai) / len(nilai)
        if rata_eur_ke_mu <= 0:
            raise RuntimeError(f"Kurs {mu} tidak sah: {rata_eur_ke_mu}")
        kurs[mu] = round(1 / rata_eur_ke_mu, 4)          # dibalik ke <mu> -> EUR

    return kurs, f"ECB via Frankfurter - rata-rata {len(harian)} hari kerja"


# ------------------------------------------------------------------ seed
def baca_seed() -> list[dict]:
    if not SEED.exists():
        return []
    with SEED.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _bersih(teks: str) -> str:
    """
    Buang koma dan tanda kutip dari teks.

    Tanpa ini, penulis CSV akan mengutip field tersebut — dan DuckDB kadang
    gagal mengenali dialek CSV yang mencampur field terkutip dengan akhir
    baris CRLF, sehingga SELURUH build gagal di langkah seed.
    """
    return teks.replace(",", " -").replace('"', "").replace("'", "").strip()


KOLOM = ["periode", "currency", "kurs_ke_eur", "sumber", "diambil_pada"]


def tulis_seed(baris: list[dict]) -> None:
    """
    Tulis CSV secara manual, tanpa modul `csv`.

    Modul csv menambahkan pengutipan dan akhir baris menurut aturannya sendiri;
    keduanya sempat membuat DuckDB gagal mengenali dialek CSV — dan kegagalan
    itu menghentikan SELURUH `dbt build` di langkah seed.
    Menulis byte secara langsung menghilangkan seluruh ketidakpastian itu.
    """
    isi = [",".join(KOLOM)]
    for b in sorted(baris, key=lambda x: (x["periode"], x["currency"])):
        isi.append(",".join(_bersih(str(b[k])) for k in KOLOM))
    SEED.write_bytes(("\n".join(isi) + "\n").encode("utf-8"))

    # verifikasi: baca kembali dan pastikan bersih
    ditulis = SEED.read_bytes()
    if b"\r" in ditulis or b'"' in ditulis:
        raise RuntimeError(
            "seed tertulis dengan akhir baris atau pengutipan yang tidak "
            "diharapkan — periksa scripts/perbarui_kurs.py"
        )


def baris_baru(periode: str, kurs: dict[str, float], sumber: str) -> list[dict]:
    hari_ini = date.today().isoformat()
    keluar = [{
        "periode": periode, "currency": "EUR", "kurs_ke_eur": "1.0000",
        "sumber": "mata uang acuan", "diambil_pada": hari_ini,
    }]
    for mu, nilai in sorted(kurs.items()):
        keluar.append({
            "periode": periode, "currency": mu, "kurs_ke_eur": f"{nilai:.4f}",
            "sumber": _bersih(sumber), "diambil_pada": hari_ini,
        })
    return keluar


# ------------------------------------------------------------------ utama
def main() -> None:
    p = argparse.ArgumentParser(description="Perbarui kurs periodik dari sumber resmi")
    p.add_argument("--periode", required=True, help="periode pelaporan, format YYYY-MM")
    p.add_argument("--dry-run", action="store_true", help="tampilkan hasil tanpa menulis")
    p.add_argument("--mock", action="store_true",
                   help="pakai kurs cadangan tanpa menghubungi jaringan")
    p.add_argument("--timpa", action="store_true",
                   help="izinkan menimpa periode yang sudah ada (TIDAK disarankan)")
    p.add_argument("--paksa", action="store_true",
                   help="izinkan perubahan kurs melampaui batas wajar")
    args = p.parse_args()

    periode = validasi_periode(args.periode)
    lama = baca_seed()
    periode_ada = {b["periode"] for b in lama}

    if periode in periode_ada and not args.timpa:
        sys.exit(
            f"Periode {periode} sudah ada di seed.\n"
            f"Mengubah periode lama akan membuat laporan lama tidak dapat\n"
            f"direproduksi. Bila memang disengaja, tambahkan --timpa."
        )

    # ---- ambil kurs ----
    if args.mock:
        kurs, sumber = dict(KURS_CADANGAN), "kurs cadangan (--mock, bukan data pasar)"
    else:
        try:
            kurs, sumber = ambil_kurs(periode)
        except RuntimeError as e:
            print(f"GAGAL: {e}", file=sys.stderr)
            sys.exit(1)

    baru = baris_baru(periode, kurs, sumber)

    # PENJAGAAN PERUBAHAN EKSTREM
    #
    # Penjagaan rentang saja TIDAK cukup: kurs terbalik SGD 1,4095 tetap berada
    # di rentang "wajar" 0,3-3,0 dan lolos. Yang benar-benar mengungkap
    # kekeliruan adalah membandingkannya dengan periode sebelumnya — mata uang
    # utama tidak bergerak puluhan persen dalam sebulan.
    sebelum = max((x for x in periode_ada if x < periode), default=None)
    if sebelum:
        acuan = {b["currency"]: float(b["kurs_ke_eur"])
                 for b in lama if b["periode"] == sebelum}
        ekstrem = []
        for b in baru:
            mu, nilai = b["currency"], float(b["kurs_ke_eur"])
            if mu in acuan and acuan[mu]:
                selisih = (nilai - acuan[mu]) / acuan[mu]
                if abs(selisih) > BATAS_PERUBAHAN:
                    ekstrem.append(f"{mu}: {acuan[mu]:.4f} -> {nilai:.4f} ({selisih:+.1%})")
        if ekstrem and not args.paksa:
            sys.exit(
                "Perubahan kurs melampaui batas wajar "
                f"({BATAS_PERUBAHAN:.0%} dari periode {sebelum}):\n  "
                + "\n  ".join(ekstrem)
                + "\n\nMata uang utama jarang bergerak sebesar itu dalam sebulan.\n"
                  "Penyebab paling lazim: ARAH KURS TERBALIK — pastikan nilainya\n"
                  "menyatakan berapa EUR untuk 1 unit mata uang asing, bukan\n"
                  "sebaliknya.\n\nBila memang benar, jalankan ulang dengan --paksa."
            )

    print(f"Periode  : {periode}")
    print(f"Sumber   : {sumber}\n")
    print(f"  {'Mata uang':<12}{'Kurs ke EUR':>14}")
    print("  " + "-" * 26)
    for b in baru:
        print(f"  {b['currency']:<12}{b['kurs_ke_eur']:>14}")

    # ---- bandingkan dengan periode sebelumnya ----
    if periode_ada:
        sebelum = max(x for x in periode_ada if x < periode) if any(
            x < periode for x in periode_ada) else None
        if sebelum:
            peta = {b["currency"]: float(b["kurs_ke_eur"])
                    for b in lama if b["periode"] == sebelum}
            print(f"\n  Perubahan dari {sebelum}:")
            for b in baru:
                mu, nilai = b["currency"], float(b["kurs_ke_eur"])
                if mu in peta and peta[mu]:
                    selisih = (nilai - peta[mu]) / peta[mu]
                    if abs(selisih) > 0.0001:
                        print(f"    {mu:<6}{peta[mu]:>9.4f} -> {nilai:>8.4f}"
                              f"  ({selisih:+.2%})")
                        if abs(selisih) > 0.10:
                            print(f"           PERIKSA: perubahan lebih dari 10%")

    if args.dry_run:
        print("\nDRY RUN — seed tidak diubah.")
        return

    tulis_seed([b for b in lama if b["periode"] != periode] + baru)
    print(f"\nSeed diperbarui: {SEED.relative_to(ROOT)}")
    print("\nLangkah berikutnya:")
    print(f"    dbt build --vars 'periode_kurs: {periode}'")
    print("\nPeriode lama tidak diubah — laporan lama tetap dapat direproduksi.")


if __name__ == "__main__":
    main()
