"""
decision.py — Decision Intelligence (Lapisan 6a).

Mengubah EvidencePackage menjadi OPSI KEPUTUSAN yang bisa dibandingkan.

BATAS YANG HARUS JELAS:
Lapisan ini TIDAK memprediksi hasil intervensi. Ia menyusun opsi beserta
ASUMSI yang dinyatakan terbuka, lalu menghitung konsekuensinya bila asumsi
itu benar. Perbedaannya penting:

    prediksi : "menaikkan gaji 5% akan menurunkan attrition 2 poin"
    opsi     : "JIKA menaikkan gaji 5% menurunkan attrition 2 poin
                (asumsi, berdasarkan X), maka biayanya Y dan hasilnya Z"

Yang pertama mengklaim pengetahuan yang tidak kita punya. Yang kedua jujur,
dan justru lebih berguna karena asumsinya bisa diperdebatkan dan diganti.

AI merekomendasikan; manusia memutuskan. Setiap opsi menyertakan tingkat
keyakinan dan daftar asumsinya agar keputusan itu terinformasi.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from backend.evidence.evidence import EvidencePackage

Dampak = Literal["high", "moderate", "low"]
Risiko = Literal["high", "moderate", "low"]
Horizon = Literal["immediate", "one quarter", "one year"]


@dataclass(frozen=True)
class Asumsi:
    """Asumsi yang mendasari perhitungan sebuah opsi — wajib dinyatakan."""
    pernyataan: str
    dasar: str                       # dari mana asumsi ini berasal
    keyakinan: float = 0.5           # 0-1; rendah berarti sangat tidak pasti

    def __str__(self) -> str:
        return f"{self.pernyataan} (basis: {self.dasar}; confidence {self.keyakinan:.0%})"


@dataclass
class Opsi:
    """Satu pilihan tindakan beserta konsekuensi dan asumsinya."""

    kode: str                        # A / B / C
    judul: str
    tindakan: str
    dampak_diharapkan: str
    dampak_tingkat: Dampak
    biaya_relatif: Dampak
    risiko: Risiko
    horizon: Horizon
    asumsi: list[Asumsi] = field(default_factory=list)
    sitasi: list[str] = field(default_factory=list)
    catatan: str = ""

    @property
    def keyakinan(self) -> float:
        """Keyakinan opsi = rata-rata keyakinan asumsinya."""
        if not self.asumsi:
            return 0.5
        return round(sum(a.keyakinan for a in self.asumsi) / len(self.asumsi), 2)

    def as_dict(self) -> dict:
        return {
            "kode": self.kode,
            "judul": self.judul,
            "tindakan": self.tindakan,
            "dampak_diharapkan": self.dampak_diharapkan,
            "dampak_tingkat": self.dampak_tingkat,
            "biaya_relatif": self.biaya_relatif,
            "risiko": self.risiko,
            "horizon": self.horizon,
            "keyakinan": self.keyakinan,
            "asumsi": [str(a) for a in self.asumsi],
            "sitasi": self.sitasi,
            "catatan": self.catatan,
        }


@dataclass
class Rekomendasi:
    """Kumpulan opsi untuk satu situasi keputusan."""

    situasi: str
    maksud: str
    opsi: list[Opsi] = field(default_factory=list)
    bukti_pendukung: list[str] = field(default_factory=list)
    peringatan: list[str] = field(default_factory=list)
    keyakinan_bukti: float = 0.0

    @property
    def opsi_keyakinan_tertinggi(self) -> Opsi | None:
        return max(self.opsi, key=lambda o: o.keyakinan, default=None)

    def as_dict(self) -> dict:
        return {
            "situasi": self.situasi,
            "maksud": self.maksud,
            "keyakinan_bukti": self.keyakinan_bukti,
            "opsi": [o.as_dict() for o in self.opsi],
            "bukti_pendukung": self.bukti_pendukung,
            "peringatan": self.peringatan,
        }

    def ringkas(self) -> str:
        baris = [f"SITUASI: {self.situasi}",
                 f"Keyakinan bukti: {self.keyakinan_bukti}", ""]
        for o in self.opsi:
            baris.append(
                f"  [{o.kode}] {o.judul}"
                f"  · dampak {o.dampak_tingkat} · biaya {o.biaya_relatif}"
                f" · risiko {o.risiko} · keyakinan {o.keyakinan:.0%}"
            )
            baris.append(f"       {o.tindakan}")
        if self.peringatan:
            baris += ["", "PERINGATAN:"] + [f"  ! {p}" for p in self.peringatan]
        return "\n".join(baris)


# ---------------------------------------------------------------------------
class DecisionEngine:
    """Menyusun opsi keputusan dari paket bukti."""

    def susun(self, paket: EvidencePackage) -> Rekomendasi:
        penyusun = {
            "retensi": self._retensi,
            "rekrutmen": self._rekrutmen,
            "skill": self._skill,
            "organisasi": self._organisasi,
            "perencanaan": self._perencanaan,
        }.get(paket.maksud, self._umum)

        rek = penyusun(paket)
        rek.keyakinan_bukti = paket.keyakinan
        rek.bukti_pendukung = paket.sitasi()
        rek.peringatan = list(paket.peringatan)
        if paket.sumber_tidak_tersedia:
            rek.peringatan.append(
                "Some evidence was unavailable — these options are built on "
                "incomplete information: " + ", ".join(paket.sumber_tidak_tersedia)
            )
        return rek

    # ------------------------------------------------------------ retensi
    def _retensi(self, p: EvidencePackage) -> Rekomendasi:
        attrition = p.nilai("voluntary_attrition")
        berisiko = p.nilai("high_risk_count")
        headcount = p.nilai("headcount")
        biaya = p.nilai("attrition_cost_total")
        payroll = p.nilai("total_payroll_eur")

        situasi = "Workforce retention risk"
        if attrition is not None and berisiko is not None and headcount:
            situasi = (
                f"Voluntary attrition {attrition:.1%}; {berisiko:,} of "
                f"{headcount:,} active employees flagged at high risk"
            )
            # angka biaya membuat opsi dapat dibandingkan secara nyata
            if biaya:
                situasi += f"; estimated cost EUR {biaya:,.0f}"
                if payroll:
                    situasi += f" ({biaya / payroll:.1%} of payroll)"

        rek = Rekomendasi(situasi=situasi, maksud="retensi")

        rek.opsi.append(Opsi(
            kode="A",
            judul="Targeted intervention with at-risk employees",
            tindakan="Retention conversations led by line managers with the "
                     "highest-scoring employees, starting in the departments "
                     "with the worst average score.",
            dampak_diharapkan=(
                "Reduces some departures within the targeted group. "
                "Simulation: a two-point fall saves roughly EUR 7.2M a year."
            ),
            dampak_tingkat="moderate",
            biaya_relatif="low",
            risiko="low",
            horizon="immediate",
            asumsi=[
                Asumsi("Retention conversations change some employees' decisions",
                       "common HR practice; the effect size is not measured here", 0.5),
                Asumsi("The model identifies genuinely at-risk people accurately enough",
                       "ROC-AUC 0.899, recall 0.745 on historical data", 0.75),
            ],
            catatan="Cheapest and fastest to test. If it works, the approach "
                    "can be widened.",
        ))

        rek.opsi.append(Opsi(
            kode="B",
            judul="Structural fixes in the weakest units",
            tindakan="Review workload, span of control and leadership quality "
                     "in the departments with the lowest organisation health.",
            dampak_diharapkan="Addresses causes of attrition rather than symptoms",
            dampak_tingkat="high",
            biaya_relatif="moderate",
            risiko="moderate",
            horizon="one quarter",
            asumsi=[
                Asumsi("Low organisation health contributes to attrition",
                       "health-turnover correlation here is only 0.006 — the "
                       "relationship is NOT visible in this data", 0.3),
                Asumsi("Structural change can be delivered within one quarter",
                       "a planning assumption", 0.5),
            ],
            catatan="Note that the first assumption is WEAK in this data. If "
                    "pursued, treat it as an experiment, not a certain fix.",
        ))

        rek.opsi.append(Opsi(
            kode="C",
            judul="Targeted pay adjustment",
            tindakan="Raise compa-ratio for high-risk employees paid below "
                     "the internal median.",
            dampak_diharapkan=(
                "Removes one measurable driver. The cost is permanent, while "
                "the attrition saving depends on how far it actually falls."
            ),
            dampak_tingkat="moderate",
            biaya_relatif="high",
            risiko="moderate",
            horizon="one quarter",
            asumsi=[
                Asumsi("Below-market pay contributes to departure decisions",
                       "the underpaid flag feeds the risk heuristic; its weight "
                       "is not measured", 0.55),
                Asumsi("A rise does not trigger broader claims elsewhere",
                       "a policy risk that has to be managed", 0.4),
            ],
            catatan="Permanent and hard to reverse. Consider after option A "
                    "has been tested.",
        ))
        return rek

    # ---------------------------------------------------------- rekrutmen
    def _rekrutmen(self, p: EvidencePackage) -> Rekomendasi:
        funnel = p.nilai("recruitment_funnel") or []
        situasi = "Recruitment funnel effectiveness"
        if funnel:
            awal, akhir = funnel[0], funnel[-1]
            situasi = (f"Of {awal[1]:,} applications, {akhir[1]:,} became "
                       f"hires ({akhir[1] / awal[1]:.1%})")

        rek = Rekomendasi(situasi=situasi, maksud="rekrutmen")
        rek.opsi.append(Opsi(
            kode="A",
            judul="Fix the stage with the largest drop-off",
            tindakan="Investigate why candidates fall away between offer and "
                     "acceptance; check offer competitiveness and process length.",
            dampak_diharapkan="Raises conversion at the narrowest point",
            dampak_tingkat="high",
            biaya_relatif="low",
            risiko="low",
            horizon="one quarter",
            asumsi=[
                Asumsi("The largest drop-off is the highest-leverage place to intervene",
                       "funnel arithmetic — improving the narrowest stage yields "
                       "the largest gain", 0.8),
            ],
        ))
        rek.opsi.append(Opsi(
            kode="B",
            judul="Improve candidate quality upstream",
            tindakan="Concentrate on sourcing channels producing the highest "
                     "quality-of-hire scores; reduce low-performing ones.",
            dampak_diharapkan="Raises average quality without increasing volume",
            dampak_tingkat="moderate",
            biaya_relatif="moderate",
            risiko="moderate",
            horizon="one year",
            asumsi=[
                Asumsi("Sourcing channel predicts quality of hire",
                       "the quality-of-hire model explains only 18% of variance "
                       "(R2 0.182) — a weak signal", 0.35),
            ],
            catatan="Weak assumption. Gather more post-hire outcome data before "
                    "investing heavily here.",
        ))
        return rek

    # -------------------------------------------------------------- skill
    def _skill(self, p: EvidencePackage) -> Rekomendasi:
        total = p.nilai("skill_gap_total")
        per_skill = p.nilai("skill_gap_by_skill") or []
        situasi = "Capability gap"
        if total is not None:
            teratas = per_skill[0][0] if per_skill else "—"
            situasi = f"Total skill gap {total:,.0f}; largest in {teratas}"

        rek = Rekomendasi(situasi=situasi, maksud="skill")
        rek.opsi.append(Opsi(
            kode="A",
            judul="Focused training on critical skills with the largest gaps",
            tindakan="Prioritise programmes for Critical-rated skills with the "
                     "highest total gap.",
            dampak_diharapkan="Closes shortfalls in the most strategic capabilities",
            dampak_tingkat="high",
            biaya_relatif="moderate",
            risiko="low",
            horizon="one year",
            asumsi=[
                Asumsi("Criticality-weighted gap reflects business priority",
                       "criticality weights are set by the organisation, not measured", 0.6),
                Asumsi("Training raises proficiency levels meaningfully",
                       "completion rates are measured; level gains are not", 0.45),
            ],
        ))
        rek.opsi.append(Opsi(
            kode="B",
            judul="Recruit for the most acute shortfalls",
            tindakan="For skills with the highest shortfall RATIO (not the "
                     "largest total gap), consider recruiting over training.",
            dampak_diharapkan="Closes the most concentrated shortfalls faster",
            dampak_tingkat="moderate",
            biaya_relatif="high",
            risiko="moderate",
            horizon="one quarter",
            asumsi=[
                Asumsi("Those skills are available in the labour market",
                       "not measured in the internal data", 0.4),
            ],
            catatan="Note the difference: total gap favours skills required by "
                    "many people; the ratio reveals the most acute shortfall.",
        ))
        return rek

    # --------------------------------------------------------- organisasi
    def _organisasi(self, p: EvidencePackage) -> Rekomendasi:
        rek = Rekomendasi(situasi="Kesehatan organisasi antar-unit",
                          maksud="organisasi")
        rek.opsi.append(Opsi(
            kode="A",
            judul="Diagnose the weakest units properly",
            tindakan="Run structured interviews in the lowest-scoring "
                     "departments before choosing an intervention.",
            dampak_diharapkan="Finds the cause rather than guessing at it",
            dampak_tingkat="moderate",
            biaya_relatif="low",
            risiko="low",
            horizon="immediate",
            asumsi=[
                Asumsi("A low health score indicates a problem worth investigating",
                       "the score comes from the most recent engagement survey", 0.7),
            ],
            catatan="Diagnose first, intervene second. A low score tells you "
                    "WHERE, not WHY.",
        ))
        return rek

    # -------------------------------------------------------- perencanaan
    def _perencanaan(self, p: EvidencePackage) -> Rekomendasi:
        tren = p.nilai("headcount_trend") or []
        situasi = "Workforce capacity planning"
        if len(tren) >= 2:
            situasi = (f"Headcount moved from {tren[0][1]:,} ({tren[0][0]}) "
                       f"to {tren[-1][1]:,} ({tren[-1][0]})")

        rek = Rekomendasi(situasi=situasi, maksud="perencanaan")
        rek.opsi.append(Opsi(
            kode="A",
            judul="Plan against a RANGE, not a point estimate",
            tindakan="Use the forecast's lower and upper bounds as planning "
                     "scenarios rather than the midpoint alone.",
            dampak_diharapkan="Decisions hold across several possible outcomes",
            dampak_tingkat="moderate",
            biaya_relatif="low",
            risiko="low",
            horizon="one quarter",
            asumsi=[
                Asumsi("The model's confidence interval reflects real uncertainty",
                       "ARIMA trained on 12 points only; the interval is wide and "
                       "seasonality cannot be detected", 0.4),
            ],
            catatan="A forecast built from 12 data points is not dependable for "
                    "high-stakes decisions.",
        ))
        return rek

    # --------------------------------------------------------------- umum
    def _umum(self, p: EvidencePackage) -> Rekomendasi:
        rek = Rekomendasi(situasi="Workforce overview", maksud=p.maksud)
        rek.opsi.append(Opsi(
            kode="A",
            judul="Narrow the question",
            tindakan="Ask something more specific so the relevant evidence can "
                     "be assembled.",
            dampak_diharapkan="A more precisely targeted recommendation",
            dampak_tingkat="low",
            biaya_relatif="low",
            risiko="low",
            horizon="immediate",
            asumsi=[Asumsi("A specific question yields relevant evidence",
                           "how intent classification works", 0.9)],
        ))
        return rek


_decision: DecisionEngine | None = None


def get_decision_engine() -> DecisionEngine:
    global _decision
    if _decision is None:
        _decision = DecisionEngine()
    return _decision
