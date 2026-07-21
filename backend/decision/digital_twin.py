"""
digital_twin.py — Digital Twin (Lapisan 6b).

Simulasi "bagaimana jika" di atas keadaan nyata organisasi.

APA YANG DILAKUKAN — DAN TIDAK:
    DILAKUKAN : menghitung konsekuensi aritmatika dari sebuah asumsi.
                "Jika attrition turun 2 poin, headcount setahun lagi menjadi X."
    TIDAK     : memprediksi apakah asumsi itu akan terjadi.

Perbedaannya menentukan. Simulasi ini DETERMINISTIK dan TRANSPARAN — angka
yang sama menghasilkan hasil yang sama, dan setiap rumus bisa diperiksa.
Yang tidak pasti adalah asumsinya, bukan perhitungannya. Karena itu asumsi
selalu ditampilkan bersama hasilnya.

Sengaja TIDAK memakai model ML di sini. Menambahkan ketidakpastian statistik
ke atas asumsi yang sudah tidak pasti hanya mengaburkan, bukan memperjelas.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class KeadaanSekarang:
    """Titik awal simulasi — diambil dari data nyata."""
    headcount: int
    attrition_tahunan: float
    berisiko_tinggi: int
    perekrutan_per_tahun: int = 0

    # ---- parameter biaya (opsional; bila 0, dampak biaya tidak dihitung) ----
    biaya_attrition_per_orang_eur: float = 0.0
    payroll_tahunan_eur: float = 0.0

    @property
    def keluar_per_tahun(self) -> float:
        return self.headcount * self.attrition_tahunan


@dataclass(frozen=True)
class Skenario:
    """Perubahan yang diandaikan. Semua nilai adalah ASUMSI, bukan ramalan."""
    nama: str
    perubahan_attrition: float = 0.0      # mis. -0.02 = turun 2 poin persentase
    perubahan_perekrutan: float = 0.0     # proporsi, mis. +0.10 = naik 10%
    horizon_tahun: float = 1.0
    keterangan: str = ""

    def __str__(self) -> str:
        bagian = []
        if self.perubahan_attrition:
            bagian.append(f"attrition {self.perubahan_attrition:+.1%}")
        if self.perubahan_perekrutan:
            bagian.append(f"hiring {self.perubahan_perekrutan:+.0%}")
        return f"{self.nama} ({', '.join(bagian) or 'no change'})"


@dataclass
class HasilSimulasi:
    skenario: Skenario
    awal: KeadaanSekarang
    headcount_akhir: float
    keluar_dicegah: float
    perekrutan_tambahan: float
    attrition_baru: float
    biaya_attrition_eur: float = 0.0
    penghematan_eur: float = 0.0
    asumsi: list[str] = field(default_factory=list)
    peringatan: list[str] = field(default_factory=list)

    @property
    def selisih_headcount(self) -> float:
        return self.headcount_akhir - self.awal.headcount

    def as_dict(self) -> dict:
        return {
            "skenario": str(self.skenario),
            "headcount_awal": self.awal.headcount,
            "headcount_akhir": round(self.headcount_akhir),
            "selisih": round(self.selisih_headcount),
            "attrition_awal": self.awal.attrition_tahunan,
            "attrition_baru": round(self.attrition_baru, 4),
            "keluar_dicegah": round(self.keluar_dicegah),
            "perekrutan_tambahan": round(self.perekrutan_tambahan),
            "biaya_attrition_eur": round(self.biaya_attrition_eur),
            "penghematan_eur": round(self.penghematan_eur),
            "asumsi": self.asumsi,
            "peringatan": self.peringatan,
        }

    def ringkas(self) -> str:
        b = [
            f"SCENARIO: {self.skenario}",
            f"  headcount   {self.awal.headcount:,} → {self.headcount_akhir:,.0f}"
            f"  ({self.selisih_headcount:+,.0f})",
            f"  attrition   {self.awal.attrition_tahunan:.1%} → {self.attrition_baru:.1%}",
        ]
        if self.keluar_dicegah:
            b.append(f"  departures avoided {self.keluar_dicegah:,.0f} people")
        if self.perekrutan_tambahan:
            b.append(f"  additional hires   {self.perekrutan_tambahan:,.0f} people")
        if self.biaya_attrition_eur:
            b.append(f"  attrition cost    EUR {self.biaya_attrition_eur:,.0f}")
        if self.penghematan_eur:
            tanda = "saving" if self.penghematan_eur > 0 else "additional cost"
            b.append(f"  {tanda:17} EUR {abs(self.penghematan_eur):,.0f}")
        if self.asumsi:
            b += ["  ASSUMPTIONS:"] + [f"    - {a}" for a in self.asumsi]
        if self.peringatan:
            b += ["  WARNINGS:"] + [f"    ! {p}" for p in self.peringatan]
        return "\n".join(b)


# ---------------------------------------------------------------------------
class DigitalTwin:
    """
    Mesin simulasi.

    Semua rumus di sini sengaja sederhana dan dapat diperiksa manual.
    Model yang rumit akan terasa lebih meyakinkan tanpa benar-benar lebih benar.
    """

    ASUMSI_DASAR = [
        "Attrition is spread evenly through the year (no seasonality).",
        "Hiring continues at the same rate throughout the period.",
        "No external shocks (acquisitions, redundancies, market shifts).",
    ]

    def simulasi(self, awal: KeadaanSekarang, skenario: Skenario) -> HasilSimulasi:
        attrition_baru = max(0.0, min(1.0,
                                      awal.attrition_tahunan + skenario.perubahan_attrition))

        keluar_dasar = awal.keluar_per_tahun * skenario.horizon_tahun
        keluar_baru = awal.headcount * attrition_baru * skenario.horizon_tahun
        keluar_dicegah = keluar_dasar - keluar_baru

        rekrut_dasar = awal.perekrutan_per_tahun * skenario.horizon_tahun
        rekrut_baru = rekrut_dasar * (1 + skenario.perubahan_perekrutan)
        rekrut_tambahan = rekrut_baru - rekrut_dasar

        headcount_akhir = awal.headcount - keluar_baru + rekrut_baru

        asumsi = list(self.ASUMSI_DASAR)
        if skenario.perubahan_attrition:
            asumsi.insert(0,
                f"Attrition changes by {skenario.perubahan_attrition:+.1%} due to "
                f"intervention — THIS IS AN ASSUMPTION, not a model output.")
        if skenario.perubahan_perekrutan:
            asumsi.insert(0,
                f"Hiring capacity changes by {skenario.perubahan_perekrutan:+.0%} "
                f"and the labour market supports it.")
        if skenario.keterangan:
            asumsi.append(skenario.keterangan)

        peringatan: list[str] = []
        if skenario.horizon_tahun > 2:
            peringatan.append(
                "Horizon beyond two years: uncertainty grows far faster than "
                "a single number can convey."
            )
        if abs(skenario.perubahan_attrition) > 0.05:
            peringatan.append(
                "Attrition changes above five percentage points are rarely "
                "achieved in one year by a single intervention."
            )
        if awal.perekrutan_per_tahun == 0:
            peringatan.append(
                "Hiring is assumed to be ZERO, so headcount can only fall. "
                "Include a hiring figure for a realistic picture."
            )
        elif awal.perekrutan_per_tahun < awal.keluar_per_tahun:
            defisit = awal.keluar_per_tahun - awal.perekrutan_per_tahun
            peringatan.append(
                f"Hiring ({awal.perekrutan_per_tahun:,}/year) is below "
                f"departures ({awal.keluar_per_tahun:,.0f}/year) — a shortfall "
                f"of {defisit:,.0f} people a year before any change at all."
            )

        # ---- dampak biaya (hanya bila parameter biaya tersedia) ----
        biaya_attrition = 0.0
        penghematan = 0.0
        if awal.biaya_attrition_per_orang_eur:
            biaya_attrition = keluar_baru * awal.biaya_attrition_per_orang_eur
            biaya_dasar = keluar_dasar * awal.biaya_attrition_per_orang_eur
            penghematan = biaya_dasar - biaya_attrition
            asumsi.append(
                f"Cost per departure EUR "
                f"{awal.biaya_attrition_per_orang_eur:,.0f} — derived from "
                f"assumptions in seeds/asumsi_biaya.csv, not a measured figure."
            )

        return HasilSimulasi(
            skenario=skenario,
            awal=awal,
            headcount_akhir=headcount_akhir,
            keluar_dicegah=keluar_dicegah,
            perekrutan_tambahan=rekrut_tambahan,
            attrition_baru=attrition_baru,
            biaya_attrition_eur=biaya_attrition,
            penghematan_eur=penghematan,
            asumsi=asumsi,
            peringatan=peringatan,
        )

    # ------------------------------------------------------------------
    def bandingkan(self, awal: KeadaanSekarang,
                   skenario_list: list[Skenario]) -> list[HasilSimulasi]:
        return [self.simulasi(awal, s) for s in skenario_list]

    def sensitivitas(self, awal: KeadaanSekarang,
                     rentang_attrition: tuple[float, float] = (-0.04, 0.02),
                     langkah: float = 0.01,
                     horizon_tahun: float = 1.0) -> list[tuple[float, float]]:
        """
        Seberapa peka hasil terhadap asumsi?

        Analisis sensitivitas lebih jujur daripada satu angka: ia memperlihatkan
        rentang kemungkinan, sehingga pembaca bisa menilai sendiri apakah
        keputusannya tahan terhadap asumsi yang meleset.
        """
        hasil = []
        n_langkah = int(round((rentang_attrition[1] - rentang_attrition[0]) / langkah))
        for i in range(n_langkah + 1):
            delta = round(rentang_attrition[0] + i * langkah, 4)
            sim = self.simulasi(
                awal, Skenario(nama=f"delta {delta:+.0%}",
                               perubahan_attrition=delta,
                               horizon_tahun=horizon_tahun)
            )
            hasil.append((delta, round(sim.headcount_akhir)))
        return hasil


def keadaan_dari_bukti(paket) -> KeadaanSekarang:
    """Bangun titik awal simulasi dari EvidencePackage."""
    from backend.exceptions import ValidationError

    headcount = paket.nilai("headcount")
    attrition = paket.nilai("voluntary_attrition")
    if headcount is None or attrition is None:
        raise ValidationError(
            "simulasi memerlukan headcount dan voluntary_attrition",
            tersedia=[e.sumber for e in paket.bukti],
        )
    # biaya per pengunduran diri = total biaya attrition / jumlah yang keluar
    biaya_total = paket.nilai("attrition_cost_total")
    keluar = float(headcount) * float(attrition)
    biaya_per_orang = (float(biaya_total) / keluar) if biaya_total and keluar else 0.0

    return KeadaanSekarang(
        headcount=int(headcount),
        attrition_tahunan=float(attrition),
        berisiko_tinggi=int(paket.nilai("high_risk_count") or 0),
        perekrutan_per_tahun=int(paket.nilai("completed_hires") or 0),
        biaya_attrition_per_orang_eur=biaya_per_orang,
        payroll_tahunan_eur=float(paket.nilai("total_payroll_eur") or 0),
    )


_twin: DigitalTwin | None = None


def get_twin() -> DigitalTwin:
    global _twin
    if _twin is None:
        _twin = DigitalTwin()
    return _twin
