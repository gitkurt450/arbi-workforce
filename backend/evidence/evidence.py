"""
evidence.py — struktur data Evidence Engine (Lapisan 5).

GAGASAN INTINYA:
Angka mentah tidak cukup untuk mengambil keputusan. "Attrition 13,1%" menjadi
bermakna hanya bila disertai: dari mana asalnya, kapan dihitung, pada grain apa,
dan apa yang TIDAK boleh dilakukan dengannya.

Evidence membungkus angka bersama seluruh konteks itu. EvidencePackage
mengumpulkan beberapa Evidence menjadi satu berkas tervalidasi.

MENGAPA INI PENTING UNTUK AI:
LLM tidak pernah menyentuh database. Ia hanya menerima EvidencePackage yang
sudah dirakit dan divalidasi. Dengan begitu setiap kalimat yang dihasilkannya
dapat ditelusuri ke sumbernya — dan halusinasi bisa dideteksi karena angka
yang tidak ada di paket berarti dikarang.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

Lapisan = Literal["mart", "ml", "graph", "dokumen", "turunan"]
JenisBukti = Literal["skalar", "seri", "turunan", "peringatan"]


def _sekarang() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class Evidence:
    """Satu potong bukti — angka beserta seluruh konteks yang menyertainya."""

    id: str
    pernyataan: str                     # klaim yang didukung bukti ini
    nilai: Any
    sumber: str                         # nama metrik / service asal
    lapisan: Lapisan
    jenis: JenisBukti
    grain: str
    keyakinan: float = 1.0              # 0-1
    aditivitas: str = "n/a"
    catatan: str = ""                   # peringatan pemakaian dari semantic layer
    waktu: str = field(default_factory=_sekarang)

    # --- provenance: dari mana angka ini berasal & seberapa layak dipercaya ---
    berkas_asal: tuple[str, ...] = ()   # berkas CSV di ujung rantai silsilah
    kualitas: str = ""                  # ringkasan status tes tabel sumbernya
    punya_rincian: bool = False         # tersedia drill-down ke data dasar

    # ------------------------------------------------------------------
    @property
    def sitasi(self) -> str:
        """Rujukan singkat yang bisa ditempelkan pada kalimat jawaban."""
        return f"[{self.id}: {self.sumber} · {self.lapisan}]"

    def ringkas(self) -> str:
        if self.jenis == "seri" and isinstance(self.nilai, list):
            tampil = f"{len(self.nilai)} baris"
        else:
            tampil = self.nilai
        return f"{self.pernyataan}: {tampil} {self.sitasi}"

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "pernyataan": self.pernyataan,
            "nilai": self.nilai,
            "sumber": self.sumber,
            "lapisan": self.lapisan,
            "jenis": self.jenis,
            "grain": self.grain,
            "keyakinan": self.keyakinan,
            "aditivitas": self.aditivitas,
            "catatan": self.catatan,
            "waktu": self.waktu,
            "berkas_asal": list(self.berkas_asal),
            "kualitas": self.kualitas,
            "punya_rincian": self.punya_rincian,
        }


@dataclass
class EvidencePackage:
    """
    Kumpulan bukti untuk menjawab SATU pertanyaan.

    Inilah satu-satunya hal yang boleh dilihat lapisan penalaran (LLM/agen).
    """

    pertanyaan: str
    maksud: str                                  # intent hasil klasifikasi
    bukti: list[Evidence] = field(default_factory=list)
    peringatan: list[str] = field(default_factory=list)
    sumber_tidak_tersedia: list[str] = field(default_factory=list)
    waktu: str = field(default_factory=_sekarang)

    # ------------------------------------------------------------------
    def tambah(self, e: Evidence) -> "EvidencePackage":
        self.bukti.append(e)
        # catatan pemakaian dari semantic layer ikut naik menjadi peringatan
        if e.catatan and e.catatan not in self.peringatan:
            self.peringatan.append(f"{e.sumber}: {e.catatan}")
        return self

    def tandai_tidak_tersedia(self, sumber: str, alasan: str = "") -> "EvidencePackage":
        keterangan = f"{sumber}" + (f" ({alasan})" if alasan else "")
        if keterangan not in self.sumber_tidak_tersedia:
            self.sumber_tidak_tersedia.append(keterangan)
        return self

    # ------------------------------------------------------------------
    @property
    def kosong(self) -> bool:
        return not self.bukti

    @property
    def keyakinan(self) -> float:
        """
        Keyakinan paket = rata-rata keyakinan bukti, DIKURANGI penalti bila
        ada sumber yang tidak tersedia. Paket yang pincang tidak boleh
        terlihat sama meyakinkannya dengan paket lengkap.
        """
        if not self.bukti:
            return 0.0
        dasar = sum(e.keyakinan for e in self.bukti) / len(self.bukti)
        penalti = 0.1 * len(self.sumber_tidak_tersedia)
        return round(max(0.0, min(1.0, dasar - penalti)), 3)

    @property
    def lapisan_terpakai(self) -> list[str]:
        return sorted({e.lapisan for e in self.bukti})

    def cari(self, sumber: str) -> Evidence | None:
        for e in self.bukti:
            if e.sumber == sumber:
                return e
        return None

    def nilai(self, sumber: str, bawaan: Any = None) -> Any:
        e = self.cari(sumber)
        return e.nilai if e else bawaan

    def sitasi(self) -> list[str]:
        return [e.sitasi for e in self.bukti]

    # ------------------------------------------------------------------
    def validasi(self) -> tuple[bool, list[str]]:
        """
        Periksa kelayakan paket SEBELUM diserahkan ke lapisan penalaran.
        Mengembalikan (layak, daftar_masalah).
        """
        masalah: list[str] = []

        if self.kosong:
            masalah.append("paket tidak memuat bukti apa pun")

        id_terlihat: set[str] = set()
        for e in self.bukti:
            if e.id in id_terlihat:
                masalah.append(f"id bukti ganda: {e.id}")
            id_terlihat.add(e.id)

            if e.nilai is None:
                masalah.append(f"{e.id}: nilai kosong")
            if not 0.0 <= e.keyakinan <= 1.0:
                masalah.append(f"{e.id}: keyakinan di luar [0,1]")
            if not e.pernyataan.strip():
                masalah.append(f"{e.id}: pernyataan kosong")
            if not e.grain.strip():
                masalah.append(f"{e.id}: grain tidak dinyatakan")

        return (not masalah), masalah

    # ------------------------------------------------------------------
    def as_dict(self) -> dict:
        return {
            "pertanyaan": self.pertanyaan,
            "maksud": self.maksud,
            "waktu": self.waktu,
            "keyakinan": self.keyakinan,
            "lapisan_terpakai": self.lapisan_terpakai,
            "jumlah_bukti": len(self.bukti),
            "bukti": [e.as_dict() for e in self.bukti],
            "peringatan": self.peringatan,
            "sumber_tidak_tersedia": self.sumber_tidak_tersedia,
        }

    def untuk_llm(self) -> str:
        """
        Bentuk teks yang diserahkan ke lapisan penalaran.

        Hanya inilah yang boleh dilihat LLM — bukan database, bukan SQL.
        Setiap angka membawa sitasinya, sehingga jawaban dapat ditelusuri.
        """
        baris = [
            f"QUESTION: {self.pertanyaan}",
            f"INTENT: {self.maksud}",
            f"PACKAGE CONFIDENCE: {self.keyakinan}",
            "",
            "EVIDENCE:",
        ]
        for e in self.bukti:
            if e.jenis == "seri" and isinstance(e.nilai, list):
                contoh = ", ".join(f"{l}={v}" for l, v in e.nilai[:5])
                lanjutan = f" (+{len(e.nilai) - 5} lagi)" if len(e.nilai) > 5 else ""
                nilai = f"[{contoh}{lanjutan}]"
            else:
                nilai = e.nilai
            baris.append(f"  {e.sitasi} {e.pernyataan} = {nilai}  (grain: {e.grain})")
            if e.kualitas:
                baris.append(f"       source quality: {e.kualitas}")

        if self.peringatan:
            baris += ["", "USAGE WARNINGS:"]
            baris += [f"  - {p}" for p in self.peringatan]

        if self.sumber_tidak_tersedia:
            baris += ["", "UNAVAILABLE SOURCES:"]
            baris += [f"  - {s}" for s in self.sumber_tidak_tersedia]

        baris += [
            "",
            "RULES FOR ANSWERING:",
            "  1. Use only the figures listed above.",
            "  2. Cite [E#] after every figure you state.",
            "  3. Obey the USAGE WARNINGS — do not sum or average measures",
            "     marked non-additive.",
            "  4. If the evidence is insufficient, say so — do not invent.",
        ]
        return "\n".join(baris)


def buat_id(prefiks: str, sumber: str) -> str:
    """Id bukti yang pendek namun stabil untuk sumber yang sama."""
    sidik = hashlib.md5(sumber.encode()).hexdigest()[:4]
    return f"{prefiks}{sidik}"
