"""
validator.py — memeriksa jawaban LLM terhadap paket bukti.

GAGASAN INTINYA:
Karena LLM hanya menerima EvidencePackage, setiap angka yang muncul di
jawabannya HARUS bisa ditemukan di paket itu. Angka yang tidak ada berarti
dikarang — dan itu dapat dideteksi secara mekanis, tanpa perlu manusia
memeriksa satu per satu.

Ini yang membedakan sistem yang dapat dipertanggungjawabkan dari sistem yang
sekadar menempelkan LLM di atas basis data: bukan berharap model tidak
berhalusinasi, melainkan MEMERIKSA apakah ia berhalusinasi.

Tiga pemeriksaan:
    1. Sitasi   — setiap klaim menyebut [E#], dan E# itu memang ada
    2. Angka    — setiap angka di jawaban dapat ditelusuri ke nilai bukti
    3. Larangan — peringatan pemakaian tidak dilanggar
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from backend.evidence.evidence import EvidencePackage


@dataclass
class TemuanValidasi:
    """Satu temuan pemeriksaan."""
    jenis: str                       # sitasi | angka | larangan
    tingkat: str                     # galat | peringatan | info
    pesan: str
    kutipan: str = ""

    def __str__(self) -> str:
        awalan = {"galat": "GALAT", "peringatan": "PERINGATAN", "info": "info"}[self.tingkat]
        dasar = f"[{awalan}] {self.pesan}"
        return f"{dasar} — \"{self.kutipan}\"" if self.kutipan else dasar


@dataclass
class HasilValidasi:
    layak: bool
    temuan: list[TemuanValidasi] = field(default_factory=list)
    sitasi_dipakai: list[str] = field(default_factory=list)
    angka_ditemukan: int = 0
    angka_tak_terlacak: list[str] = field(default_factory=list)

    @property
    def galat(self) -> list[TemuanValidasi]:
        return [t for t in self.temuan if t.tingkat == "galat"]

    @property
    def peringatan(self) -> list[TemuanValidasi]:
        return [t for t in self.temuan if t.tingkat == "peringatan"]

    def ringkas(self) -> str:
        baris = [f"Validasi: {'LAYAK' if self.layak else 'TIDAK LAYAK'}",
                 f"  sitasi dipakai   : {len(self.sitasi_dipakai)} "
                 f"({', '.join(self.sitasi_dipakai) or '-'})",
                 f"  angka diperiksa  : {self.angka_ditemukan}"]
        if self.angka_tak_terlacak:
            baris.append(f"  angka TAK TERLACAK: {', '.join(self.angka_tak_terlacak)}")
        for t in self.temuan:
            baris.append(f"  {t}")
        return "\n".join(baris)


# ---------------------------------------------------------------------------
# Angka yang boleh muncul tanpa ada di bukti: bilangan kecil yang lazim dipakai
# dalam kalimat ("tiga opsi", "2 poin"), tahun, dan nomor sitasi itu sendiri.
AMBANG_ANGKA_KECIL = 12
POLA_ANGKA = re.compile(r"(?<![\w.])(\d[\d.,]*)\s*(%|persen)?", re.I)
POLA_SITASI = re.compile(r"\[(E\d+)[^\]]*\]")


def _normalkan(teks: str) -> float | None:
    """'13,1' -> 13.1 · '3.360' -> 3360 · '46.900.318' -> 46900318"""
    t = teks.strip().rstrip(".,")
    if not t:
        return None
    # format Indonesia: titik ribuan, koma desimal
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") > 1:
        t = t.replace(".", "")
    # X.YYY dianggap pemisah ribuan HANYA bila bagian depannya bukan nol.
    # Tanpa syarat ini, "0.157" salah dibaca sebagai 157 — bug yang membuat
    # validator menolak angka yang sebenarnya ada di bukti.
    elif re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", t):
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def _nilai_bukti(paket: EvidencePackage) -> set[float]:
    """Kumpulkan seluruh angka yang tersedia di paket bukti."""
    keluar: set[float] = set()

    def tambah(v: Any) -> None:
        if isinstance(v, bool):
            return
        if isinstance(v, (int, float)):
            keluar.add(float(v))
            # rasio juga sah disebut sebagai persen
            if 0 < abs(v) <= 1:
                keluar.add(round(float(v) * 100, 4))
            # angka besar sah dibulatkan ke juta
            if abs(v) >= 1_000_000:
                keluar.add(round(float(v) / 1_000_000, 1))

    for e in paket.bukti:
        if isinstance(e.nilai, list):
            for item in e.nilai:
                if isinstance(item, (list, tuple)):
                    for x in item:
                        tambah(x)
                else:
                    tambah(item)
        else:
            tambah(e.nilai)
    return keluar


def _cocok(angka: float, tersedia: set[float], toleransi: float = 0.02) -> bool:
    """Cocok bila selisihnya di bawah toleransi relatif (menampung pembulatan)."""
    for v in tersedia:
        if v == 0:
            if abs(angka) < 1e-9:
                return True
            continue
        if abs(angka - v) / abs(v) <= toleransi:
            return True
    return False


def validasi_jawaban(jawaban: str, paket: EvidencePackage) -> HasilValidasi:
    """Periksa jawaban LLM terhadap paket bukti yang diberikan kepadanya."""
    hasil = HasilValidasi(layak=True)
    id_sah = {e.id for e in paket.bukti}

    # ---- 1. sitasi ----
    dipakai = POLA_SITASI.findall(jawaban)
    hasil.sitasi_dipakai = sorted(set(dipakai), key=lambda x: int(x[1:]))

    for sid in set(dipakai):
        if sid not in id_sah:
            hasil.temuan.append(TemuanValidasi(
                jenis="sitasi", tingkat="galat",
                pesan=f"sitasi {sid} tidak ada di paket bukti",
            ))

    if not dipakai and paket.bukti:
        # Untuk sistem yang seluruh nilainya pada ketertelusuran, jawaban tanpa
        # sitasi tidak dapat diterima — bukan sekadar kurang rapi. Pembaca tidak
        # punya cara memeriksa dari mana angkanya berasal.
        hasil.temuan.append(TemuanValidasi(
            jenis="sitasi", tingkat="galat",
            pesan="jawaban tidak memuat sitasi sama sekali — angka tidak dapat ditelusuri",
        ))

    # ---- 2. angka ----
    tersedia = _nilai_bukti(paket)

    # Sections that QUOTE metric metadata are excluded from the figure check:
    # they restate warnings, and the numbers inside them (an example of a wrong
    # denominator, say) are not claims the answer is making.
    #
    # Markers are bilingual. The mock provider was switched to English wording
    # and the validator promptly rejected its own output — the split pattern
    # still only knew the Indonesian headings.
    #
    # Quoted policy text belongs here for the same reason: a document
    # quotation is not a figure the answer is asserting. Without this the
    # validator rejected its own correctly-cited policy answers, because the
    # quoted clause contained numbers that were never evidence values.
    PENANDA = (r"Perlu diperhatikan|PERINGATAN|Catatan|"
               r"Worth noting|USAGE WARNINGS|Note|Assembled from|"
               r"What the policies say|POLICY DOCUMENTS")
    badan = re.split(rf"\n\s*(?:{PENANDA})\s*[:\n]", jawaban, maxsplit=1)[0]
    teks_tanpa_sitasi = POLA_SITASI.sub(" ", badan)

    for m in POLA_ANGKA.finditer(teks_tanpa_sitasi):
        mentah, tanda_persen = m.group(1), m.group(2)
        nilai = _normalkan(mentah)
        if nilai is None:
            continue
        # abaikan bilangan kecil & tahun
        if abs(nilai) <= AMBANG_ANGKA_KECIL and not tanda_persen:
            continue
        if 1900 <= nilai <= 2100 and float(nilai).is_integer():
            continue

        hasil.angka_ditemukan += 1
        if not _cocok(nilai, tersedia):
            teks = mentah + ("%" if tanda_persen else "")
            hasil.angka_tak_terlacak.append(teks)
            awal = max(0, m.start() - 30)
            hasil.temuan.append(TemuanValidasi(
                jenis="angka", tingkat="galat",
                pesan=f"angka {teks} tidak ditemukan di paket bukti",
                kutipan=teks_tanpa_sitasi[awal:m.end() + 20].strip().replace("\n", " "),
            ))

    # ---- 3. larangan pemakaian ----
    rendah = jawaban.lower()
    for e in paket.bukti:
        if e.aditivitas != "non-additive" or not e.catatan:
            continue
        if re.search(r"\b(rata-rata|total|jumlah)\b", rendah) and e.sumber.lower() in rendah:
            hasil.temuan.append(TemuanValidasi(
                jenis="larangan", tingkat="peringatan",
                pesan=(f"{e.sumber} bersifat non-additive; periksa apakah "
                       f"jawaban merata-ratakan atau menjumlahkannya"),
            ))

    hasil.layak = not hasil.galat
    return hasil
