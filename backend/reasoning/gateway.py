"""
gateway.py — LLM Gateway (Lapisan 5b).

Mengubah EvidencePackage menjadi jawaban naratif bersitasi.

TIGA PENYEDIA:
    mock    — tanpa LLM sama sekali. Menyusun jawaban secara deterministik
              dari bukti. Berguna sungguhan, bukan sekadar tempelan.
    ollama  — model lokal, gratis, tanpa data keluar dari mesin Anda.
    api     — penyedia berbayar (OpenAI/Anthropic), bila diperlukan.

Dipilih lewat variabel lingkungan LLM_PROVIDER. Bawaannya `mock`, sehingga
platform berjalan penuh tanpa menyiapkan apa pun.

BATAS YANG DIJAGA:
    LLM TIDAK PERNAH menyentuh database. Ia hanya menerima teks paket bukti.
    Setiap jawaban DIVALIDASI terhadap paket itu sebelum dikembalikan.
"""
from __future__ import annotations

import os
import re
import textwrap
from dataclasses import dataclass, field
from typing import Protocol

from backend.evidence.evidence import EvidencePackage
from backend.reasoning.validator import HasilValidasi, validasi_jawaban


@dataclass
class Jawaban:
    """Jawaban beserta jejak pemeriksaannya."""
    teks: str
    penyedia: str
    model: str = ""
    validasi: HasilValidasi | None = None
    paket: EvidencePackage | None = None
    catatan: list[str] = field(default_factory=list)

    @property
    def layak(self) -> bool:
        return self.validasi.layak if self.validasi else True

    def as_dict(self) -> dict:
        return {
            "teks": self.teks,
            "penyedia": self.penyedia,
            "model": self.model,
            "layak": self.layak,
            "sitasi": self.validasi.sitasi_dipakai if self.validasi else [],
            "angka_tak_terlacak": (self.validasi.angka_tak_terlacak
                                   if self.validasi else []),
            "catatan": self.catatan,
        }


class Penyedia(Protocol):
    nama: str

    def hasilkan(self, prompt: str) -> str: ...


# ===========================================================================
class PenyediaMock:
    """
    Menyusun jawaban dari bukti secara DETERMINISTIK — tanpa LLM.

    Bukan sekadar tempelan: keluarannya benar-benar dipakai. Bagi banyak
    pertanyaan, ringkasan terstruktur dari bukti sudah cukup — dan ia punya
    keunggulan yang tidak dimiliki LLM mana pun: tidak mungkin berhalusinasi,
    karena setiap angka disalin langsung dari paket bukti.
    """

    nama = "mock"

    def __init__(self, paket: EvidencePackage | None = None):
        self.paket = paket

    def hasilkan(self, prompt: str) -> str:   # noqa: ARG002 — prompt tidak dipakai
        p = self.paket
        if p is None or p.kosong:
            return "There is no evidence available to answer this question."

        # Documents are quotations, not values. Mixing them into a list of
        # figures makes both harder to read, and blurs the distinction between
        # what was measured and what a policy says should happen.
        dokumen = [e for e in p.bukti if e.lapisan == "dokumen"]
        skalar = [e for e in p.bukti
                  if e.jenis in ("skalar", "turunan") and e.lapisan != "dokumen"]
        seri = [e for e in p.bukti if e.jenis == "seri"]

        baris: list[str] = []
        # Package metadata — evidence count and confidence — goes in the closing
        # note rather than the body, so the validator does not mistake it for a
        # figure the answer is claiming.
        if dokumen and not skalar and not seri:
            baris.append(
                "There is no measured figure for that, but the policy "
                "documents cover it:\n"
            )
        else:
            baris.append("Based on the available evidence:\n")

        for e in skalar:
            nilai = e.nilai
            if isinstance(nilai, float) and 0 < nilai <= 1:
                tampil = f"{nilai:.1%}"
            elif isinstance(nilai, (int, float)) and abs(nilai) >= 10_000:
                tampil = f"{nilai:,.0f}"
            else:
                tampil = str(nilai)
            baris.append(f"- {e.pernyataan}: {tampil} {e.sitasi}")

        for e in seri:
            if not isinstance(e.nilai, list) or not e.nilai:
                continue
            teratas = e.nilai[0]
            if isinstance(teratas, (list, tuple)) and len(teratas) >= 2:
                label, nilai = teratas[0], teratas[1]
                baris.append(
                    f"- {e.pernyataan}: highest at {label} ({nilai}) {e.sitasi}"
                )

        if dokumen:
            baris.append("\nWhat the policies say:")
            for e in dokumen:
                # Markdown tables read badly once collapsed to one line, and a
                # policy's prose carries the rule anyway — the table restates
                # it as a lookup.
                teks = re.sub(r"^\s*\|.*$", "", str(e.nilai), flags=re.M)
                kutipan = " ".join(teks.split())
                if len(kutipan) > 260:
                    kutipan = kutipan[:257].rsplit(" ", 1)[0] + "…"
                judul = e.pernyataan.removeprefix("Policy: ")
                baris.append(f'- **{judul}** {e.sitasi}')
                baris.append(f'  "{kutipan}"')
            baris.append(
                "  These policy documents are FICTIONAL — written for this "
                "demo dataset. They describe no real organisation."
            )

        if p.peringatan:
            baris.append("\nWorth noting:")
            for w in p.peringatan[:3]:
                baris.append(f"- {w}")

        if p.sumber_tidak_tersedia:
            baris.append(
                f"\nSome evidence was unavailable "
                f"({len(p.sumber_tidak_tersedia)} sources), so this answer is "
                f"built from incomplete information."
            )

        baris.append(
            f"\nAssembled from {len(p.bukti)} pieces of evidence at "
            f"{p.keyakinan:.0%} confidence, without a language model — a "
            f"structured summary drawn directly from the evidence. Set "
            f"LLM_PROVIDER=ollama for a narrative answer."
        )
        return "\n".join(baris)


# ===========================================================================
class PenyediaOllama:
    """Model lokal lewat Ollama. Gratis, dan data tidak keluar dari mesin."""

    nama = "ollama"

    def __init__(self, model: str | None = None, host: str | None = None,
                 timeout: int = 120):
        self.model = model or os.environ.get("OLLAMA_MODEL", "llama3.1")
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self.timeout = timeout

    def hasilkan(self, prompt: str) -> str:
        import json
        import urllib.error
        import urllib.request

        data = json.dumps({
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.2},   # rendah: kita ingin patuh pada bukti
        }).encode()

        req = urllib.request.Request(
            f"{self.host}/api/generate", data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read()).get("response", "").strip()
        except urllib.error.URLError as e:
            raise RuntimeError(
                f"Tidak dapat menghubungi Ollama di {self.host}. "
                f"Pastikan Ollama berjalan (`ollama serve`) dan model "
                f"'{self.model}' sudah diunduh (`ollama pull {self.model}`). "
                f"Detail: {e}"
            ) from e


# ===========================================================================
INSTRUKSI = textwrap.dedent("""
    You are a workforce analytics assistant. Answer the question using ONLY
    the evidence provided below.

    Rules you must follow:
    1. Use ONLY figures that appear in the evidence. Do not calculate new
       numbers, do not estimate, do not recall from general knowledge.
    2. Place a citation [E#] immediately after every figure you state.
    3. Obey the USAGE WARNINGS. Measures marked non-additive must not be
       summed or averaged.
    4. If the evidence is not sufficient to answer, say so plainly. Do not
       invent anything.
    5. Answer concisely in English, no more than 200 words.
    """).strip()


@dataclass
class LLMGateway:
    """Titik masuk tunggal ke lapisan penalaran."""

    penyedia: Penyedia | None = None
    validasi_aktif: bool = True

    def __post_init__(self):
        if self.penyedia is None:
            self.penyedia = buat_penyedia()

    # ------------------------------------------------------------------
    @staticmethod
    def bangun_prompt(paket: EvidencePackage) -> str:
        """
        Prompt = instruksi + paket bukti. Tidak ada yang lain.

        Perhatikan bahwa TIDAK ADA SQL, tidak ada nama tabel mentah, dan tidak
        ada akses basis data di sini. LLM hanya melihat teks ini.
        """
        return f"{INSTRUKSI}\n\n{paket.untuk_llm()}\n\nJAWABAN:"

    def jawab(self, paket: EvidencePackage) -> Jawaban:
        catatan: list[str] = []

        if paket.kosong:
            # Two different situations, and the reader deserves to know which.
            if paket.maksud == "tidak_dikenali":
                teks = (
                    "I could not match that question to anything this platform "
                    "measures.\n\n"
                    "It answers from a fixed set of governed metrics covering "
                    "retention, hiring, skills, organisation health, "
                    "succession, pay and workforce planning. Anything outside "
                    "that, it will decline rather than guess."
                )
                catatan = ["question did not match any known topic"]
            else:
                teks = (
                    "The evidence for that question could not be assembled — "
                    "the underlying metrics returned nothing. This usually "
                    "means the warehouse has not been built, or the relevant "
                    "tables are missing."
                )
                catatan = ["evidence package is empty"]

            return Jawaban(teks=teks, penyedia=self.penyedia.nama,
                           paket=paket, catatan=catatan)

        layak_paket, masalah = paket.validasi()
        if not layak_paket:
            catatan.append(f"paket bukti bermasalah: {'; '.join(masalah[:3])}")

        # penyedia mock perlu akses ke paket untuk menyusun ringkasan
        if isinstance(self.penyedia, PenyediaMock):
            self.penyedia.paket = paket

        prompt = self.bangun_prompt(paket)
        try:
            teks = self.penyedia.hasilkan(prompt)
        except Exception as e:                       # noqa: BLE001
            # penyedia gagal — turun kelas ke mock, jangan gagal total
            catatan.append(f"penyedia {self.penyedia.nama} gagal: {str(e)[:90]}")
            catatan.append("dialihkan ke mode mock")
            teks = PenyediaMock(paket).hasilkan(prompt)
            return Jawaban(teks=teks, penyedia="mock (cadangan)",
                           validasi=validasi_jawaban(teks, paket),
                           paket=paket, catatan=catatan)

        hasil = validasi_jawaban(teks, paket) if self.validasi_aktif else None
        if hasil and not hasil.layak:
            catatan.append(
                f"{len(hasil.galat)} galat validasi — jawaban memuat angka "
                f"yang tidak ada di bukti"
            )

        return Jawaban(
            teks=teks,
            penyedia=self.penyedia.nama,
            model=getattr(self.penyedia, "model", ""),
            validasi=hasil,
            paket=paket,
            catatan=catatan,
        )

    def tanya(self, pertanyaan: str) -> Jawaban:
        """Jalur lengkap: pertanyaan → bukti → jawaban tervalidasi."""
        from backend.evidence.engine import get_engine
        return self.jawab(get_engine().rakit(pertanyaan))


# ===========================================================================
def buat_penyedia(nama: str | None = None) -> Penyedia:
    """Pilih penyedia dari variabel lingkungan. Bawaan: mock."""
    nama = (nama or os.environ.get("LLM_PROVIDER", "mock")).lower()
    if nama == "ollama":
        return PenyediaOllama()
    if nama in ("mock", "", "none"):
        return PenyediaMock()
    raise ValueError(
        f"penyedia '{nama}' tidak dikenal. Pilihan: mock, ollama."
    )


_gateway: LLMGateway | None = None


def get_gateway() -> LLMGateway:
    global _gateway
    if _gateway is None:
        _gateway = LLMGateway()
    return _gateway


def reset_gateway() -> None:
    global _gateway
    _gateway = None
