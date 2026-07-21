"""
engine.py — Evidence Engine (Lapisan 5).

Alur kerjanya:

    pertanyaan
        ↓  klasifikasi maksud (retensi / perencanaan / rekrutmen / ...)
        ↓  pilih kolektor bukti yang relevan
        ↓  ambil dari Service Layer (Lapisan 4)
        ↓  bungkus jadi Evidence + metadata dari Semantic Layer
        ↓  validasi paket
    EvidencePackage

PRINSIP YANG DIJAGA:
  - Engine TIDAK menulis SQL. Ia memanggil service.
  - Sumber yang tidak tersedia dicatat, bukan disembunyikan — paket yang
    pincang harus terlihat pincang lewat skor keyakinannya.
  - Catatan pemakaian dari Semantic Layer ikut naik menjadi peringatan,
    sehingga lapisan penalaran tahu apa yang TIDAK boleh dilakukan.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from backend.data_platform.semantic import METRICS
from backend.evidence.evidence import Evidence, EvidencePackage, buat_id
from backend.services.services import Services, get_services

# ---------------------------------------------------------------------------
# KLASIFIKASI MAKSUD
# Kata kunci sengaja sederhana dan terbuka — dapat dibaca, diaudit, dan
# diperdebatkan. Klasifikasi berbasis LLM bisa ditambahkan kelak, tetapi
# aturan eksplisit lebih mudah dipertanggungjawabkan sebagai titik awal.
# ---------------------------------------------------------------------------
# Keywords are BILINGUAL. The application is in English while the platform was
# built in Indonesian, and an English-only question was silently falling through
# to the generic "overview" collector — producing thin answers and, worse,
# depriving the simulation of its hiring figure.
#
# Rules stay explicit rather than model-based: for a system whose answers must
# be defensible, a keyword list can be read, audited and argued with.
POLA_MAKSUD: dict[str, list[str]] = {
    "retensi": [
        # Indonesian
        "attrition", "keluar", "resign", "retensi", "risiko", "turnover",
        "mundur", "bertahan", "pergi",
        # English
        "leaving", "leave", "quit", "retention", "risk", "churn", "exit",
        "stay", "departure", "highest attrition", "lose the most",
        "losing the most",
    ],
    "perencanaan": [
        "headcount", "jumlah karyawan", "tren", "ramalan", "forecast",
        "proyeksi", "pertumbuhan", "kapasitas", "rencana",
        "trend", "projection", "growth", "capacity", "plan", "grow",
        "how many people", "workforce size",
    ],
    "rekrutmen": [
        "rekrut", "funnel", "kandidat", "lamaran", "hire", "perekrutan",
        "lowongan", "seleksi", "wawancara",
        "recruit", "hiring", "candidate", "applicant", "vacancy", "vacancies",
        "requisition", "interview", "offer", "fill",
    ],
    "skill": [
        "skill", "kompetensi", "keahlian", "gap", "reskilling", "upskilling",
        "pelatihan", "belajar", "training",
        "capability", "competency", "learn", "train", "missing", "build or buy",
    ],
    "organisasi": [
        "kesehatan", "engagement", "keterikatan", "moral", "budaya",
        "organisasi", "departemen", "unit",
        "health", "healthy", "culture", "morale", "organisation",
        "organization", "department", "team", "span of control",
    ],
    "suksesi": [
        "suksesi", "pengganti", "kaderisasi", "kepemimpinan", "successor",
        "regenerasi",
        "succession", "replace", "replacement", "leadership", "bench",
        "who could take over",
    ],
    "kompensasi": [
        "gaji", "salary", "kompensasi", "upah", "bayaran", "compa",
        "remunerasi",
        "pay", "compensation", "wage", "reward", "payroll", "cost of",
        "how much does", "budget",
    ],
    # An overview is a real request, distinct from a question the platform
    # cannot place. Conflating the two was a quiet dishonesty: asking "where
    # are you?" produced a full workforce summary at 100% confidence.
    "ikhtisar": [
        "ikhtisar", "ringkasan", "gambaran", "secara keseluruhan",
        "overview", "summary", "summarise", "summarize", "overall",
        "how are we doing", "big picture", "at a glance", "key figures",
        "headline", "dashboard", "state of",
    ],
}

MAKSUD_TIDAK_DIKENALI = "tidak_dikenali"


def klasifikasi(pertanyaan: str) -> str:
    """
    Work out what a question is asking for.

    Returns MAKSUD_TIDAK_DIKENALI when nothing matches. That distinction
    matters: a platform that answers everything with a workforce summary is
    telling the reader it understood when it did not.
    """
    teks = (pertanyaan or "").lower()
    skor: dict[str, int] = {}
    for maksud, kata_kunci in POLA_MAKSUD.items():
        n = sum(1 for k in kata_kunci if re.search(rf"\b{re.escape(k)}", teks))
        if n:
            skor[maksud] = n
    if not skor:
        return MAKSUD_TIDAK_DIKENALI
    return max(skor.items(), key=lambda x: x[1])[0]


def maksud_yang_dikenali() -> list[str]:
    """Intents this platform can serve — used to tell a visitor what to ask."""
    return sorted(POLA_MAKSUD)


# ---------------------------------------------------------------------------
def _provenance(nama_metrik: str) -> dict:
    """
    Kumpulkan asal-usul dan status kualitas sebuah metrik.

    Dibungkus try/except: silsilah dibaca dari artefak dbt yang mungkin belum
    ada (mis. saat berjalan di lingkungan tanpa folder target/). Ketiadaannya
    tidak boleh menggagalkan perakitan bukti.
    """
    hasil = {"berkas_asal": (), "kualitas": "", "punya_rincian": False}
    try:
        from backend.data_platform.semantic import METRICS
        m = METRICS.get(nama_metrik)
        hasil["punya_rincian"] = bool(m and m.sql_rincian)
    except Exception:                                # noqa: BLE001
        pass
    try:
        from backend.governance.lineage import get_lineage
        L = get_lineage()
        if L.tersedia:
            hasil["berkas_asal"] = tuple(L.untuk_metrik(nama_metrik).berkas_asal())
    except Exception:                                # noqa: BLE001
        pass
    try:
        from backend.governance.quality import get_quality
        Q = get_quality()
        if Q.tersedia:
            tabel = Q.untuk_metrik(nama_metrik)
            if tabel:
                lulus = sum(t.tes_lulus for t in tabel)
                gagal = sum(t.tes_gagal for t in tabel)
                hasil["kualitas"] = (f"{lulus} tes lulus"
                                     + (f", {gagal} GAGAL" if gagal else "")
                                     + f" pada {len(tabel)} tabel sumber")
    except Exception:                                # noqa: BLE001
        pass
    return hasil


def _metadata(nama_metrik: str) -> dict:
    """Ambil metadata governance dari Semantic Layer bila metriknya terdaftar."""
    m = METRICS.get(nama_metrik)
    if m is None:
        return {"grain": "n/a", "catatan": "", "aditivitas": "n/a", "lapisan": "turunan"}
    return {
        "grain": m.grain,
        "catatan": m.catatan,
        "aditivitas": m.additivity,
        "lapisan": "ml" if m.source == "ml" else "mart",
    }


@dataclass
class EvidenceEngine:
    """Merakit EvidencePackage dari Service Layer."""

    services: Services = None       # type: ignore[assignment]

    def __post_init__(self):
        if self.services is None:
            self.services = get_services()

    # ------------------------------------------------------------------
    def _bukti(self, paket: EvidencePackage, nomor: int, pernyataan: str,
              nilai, metrik: str, jenis: str = "skalar",
              keyakinan: float = 1.0) -> int:
        """Bungkus satu nilai menjadi Evidence dan masukkan ke paket."""
        if nilai is None or (isinstance(nilai, list) and not nilai):
            # jangan catat dua kali bila _aman() sudah menandainya
            sudah = any(s.startswith(metrik) for s in paket.sumber_tidak_tersedia)
            if not sudah:
                paket.tandai_tidak_tersedia(metrik, "returned no value")
            return nomor
        md = _metadata(metrik)
        pv = _provenance(metrik)
        paket.tambah(Evidence(
            id=f"E{nomor}",
            pernyataan=pernyataan,
            nilai=nilai,
            sumber=metrik,
            lapisan=md["lapisan"],          # type: ignore[arg-type]
            jenis=jenis,                    # type: ignore[arg-type]
            grain=md["grain"],
            aditivitas=md["aditivitas"],
            catatan=md["catatan"],
            keyakinan=keyakinan,
            berkas_asal=pv["berkas_asal"],
            kualitas=pv["kualitas"],
            punya_rincian=pv["punya_rincian"],
        ))
        return nomor + 1

    def _aman(self, fn, metrik: str, paket: EvidencePackage):
        """Panggil service; bila gagal, catat sebagai sumber tidak tersedia."""
        try:
            return fn()
        except Exception as e:                       # noqa: BLE001
            paket.tandai_tidak_tersedia(metrik, str(e).split("\n")[0][:60])
            return None

    # ------------------------------------------------------------------
    def rakit(self, pertanyaan: str, maksud: str | None = None) -> EvidencePackage:
        maksud = maksud or klasifikasi(pertanyaan)
        paket = EvidencePackage(pertanyaan=pertanyaan, maksud=maksud)

        if maksud == MAKSUD_TIDAK_DIKENALI:
            # No metric matches — but the policy documents might. A question
            # like "what is our policy on promotion readiness?" has no numeric
            # answer and a perfectly good documentary one.
            #
            # Retrieval is its own test of relevance here: if BM25 finds
            # nothing above threshold, the question genuinely is outside what
            # this platform covers, and the package stays empty.
            self._bukti_dokumen(paket, 1, batas=4)
            if paket.kosong:
                paket.tandai_tidak_tersedia(
                    "intent",
                    "the question matched no metric and no policy document")
            else:
                paket.maksud = "kebijakan"
            return paket

        kolektor = {
            "retensi": self._retensi,
            "perencanaan": self._perencanaan,
            "rekrutmen": self._rekrutmen,
            "skill": self._skill,
            "organisasi": self._organisasi,
            "suksesi": self._suksesi,
            "kompensasi": self._kompensasi,
            "ikhtisar": self._ikhtisar,
        }.get(maksud, self._ikhtisar)

        kolektor(paket)

        # Documents come last so that figures lead the package — a number with
        # a policy behind it reads better than a policy with a number attached.
        self._bukti_dokumen(paket, len(paket.bukti) + 1)
        return paket

    # -------------------------------------------------------- dokumen
    def _bukti_dokumen(self, paket: EvidencePackage, nomor: int,
                       batas: int = 3) -> int:
        """
        Policy sections relevant to the question.

        Retrieval runs for EVERY question rather than only policy ones. The two
        kinds of evidence answer different halves of the same question — the
        figures show what happened, the policy shows what was supposed to. Where
        they disagree, that gap is the finding, and it only appears if both are
        present.

        Confidence is capped at 0.5. These documents are fictional, and a
        citation that looks authoritative is exactly the kind of thing a reader
        would otherwise take at face value.
        """
        try:
            from backend.knowledge.rag import get_index
            hasil = get_index().cari(paket.pertanyaan, batas=batas)
        except Exception:                            # noqa: BLE001
            return nomor

        for h in hasil:
            paket.tambah(Evidence(
                id=f"E{nomor}",
                pernyataan=f"Policy: {h.chunk.citation}",
                nilai=h.chunk.text[:400],
                sumber=f"policy:{h.chunk.doc_id}",
                lapisan="dokumen",
                jenis="turunan",
                grain="policy section",
                keyakinan=0.5,
                catatan=(
                    "FICTIONAL DOCUMENT — written for this demo dataset. It "
                    "describes no real organisation and carries no legal "
                    "weight. Matched on: "
                    + ", ".join(h.istilah_cocok[:4])
                ),
                berkas_asal=(h.chunk.source_file,),
            ))
            nomor += 1
        return nomor

    # ------------------------------------------------------------ graf
    def _graf(self):
        """Graf dibangun malas — hanya bila memang dibutuhkan kolektor."""
        try:
            from backend.knowledge.graph import get_graph
            return get_graph()
        except Exception:                        # noqa: BLE001
            return None

    def _bukti_graf(self, paket: EvidencePackage, nomor: int, pernyataan: str,
                    nilai, sumber: str, grain: str, catatan: str = "",
                    keyakinan: float = 0.9) -> int:
        if nilai is None or (isinstance(nilai, list) and not nilai):
            paket.tandai_tidak_tersedia(sumber, "the graph returned no result")
            return nomor
        paket.tambah(Evidence(
            id=f"E{nomor}", pernyataan=pernyataan, nilai=nilai, sumber=sumber,
            lapisan="graph", jenis="turunan", grain=grain,
            catatan=catatan, keyakinan=keyakinan,
        ))
        return nomor + 1

    # ---------------------------------------------------------- kolektor
    def _retensi(self, paket: EvidencePackage) -> None:
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Voluntary attrition rate",
                        self._aman(r.attrition.rasio, "voluntary_attrition", paket),
                        "voluntary_attrition")
        n = self._bukti(paket, n, "Employees flagged at high risk",
                        self._aman(r.attrition.jumlah_berisiko, "high_risk_count", paket),
                        "high_risk_count")
        n = self._bukti(paket, n, "Attrition by department",
                        self._aman(r.attrition.per_departemen, "attrition_by_department", paket),
                        "attrition_by_department", jenis="seri")
        n = self._bukti(paket, n, "Average departure risk score (model)",
                        self._aman(r.attrition.skor_risiko_rata, "attrition_risk_avg", paket),
                        "attrition_risk_avg", keyakinan=0.85)
        n = self._bukti(paket, n, "Departure risk by department (model)",
                        self._aman(r.attrition.risiko_per_departemen,
                                   "attrition_risk_by_department", paket),
                        "attrition_risk_by_department", jenis="seri", keyakinan=0.85)
        n = self._bukti(paket, n, "Active headcount",
                        self._aman(r.workforce.headcount, "headcount", paket), "headcount")
        # perekrutan disertakan agar Digital Twin punya angka penyeimbang;
        # tanpa ini simulasi mengasumsikan nol perekrutan dan headcount anjlok
        n = self._bukti(paket, n, "Completed hires",
                        self._aman(r.recruitment.perekrutan_selesai, "completed_hires", paket),
                        "completed_hires")
        # bukti BIAYA — agar rekomendasi punya angka rupiah, bukan hanya jumlah orang
        n = self._bukti(paket, n, "Estimated cost of attrition",
                        self._aman(r.cost.biaya_attrition, "attrition_cost_total", paket),
                        "attrition_cost_total", keyakinan=0.5)
        self._bukti(paket, n, "Total annual payroll",
                    self._aman(r.cost.total_payroll, "total_payroll_eur", paket),
                    "total_payroll_eur", keyakinan=0.9)

    def _perencanaan(self, paket: EvidencePackage) -> None:
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Active headcount",
                        self._aman(r.workforce.headcount, "headcount", paket), "headcount")
        n = self._bukti(paket, n, "Headcount trend",
                        self._aman(r.workforce.tren, "headcount_trend", paket),
                        "headcount_trend", jenis="seri")
        n = self._bukti(paket, n, "Headcount forecast",
                        self._aman(r.workforce.ramalan, "headcount_forecast", paket),
                        "headcount_forecast", jenis="seri", keyakinan=0.6)
        n = self._bukti(paket, n, "Distribution by department",
                        self._aman(r.workforce.per_departemen, "headcount_by_department", paket),
                        "headcount_by_department", jenis="seri")
        self._bukti(paket, n, "Distribution by location",
                    self._aman(r.workforce.per_lokasi, "headcount_by_location", paket),
                    "headcount_by_location", jenis="seri")

    def _rekrutmen(self, paket: EvidencePackage) -> None:
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Recruitment funnel",
                        self._aman(r.recruitment.funnel, "recruitment_funnel", paket),
                        "recruitment_funnel", jenis="seri")
        n = self._bukti(paket, n, "Completed hires",
                        self._aman(r.recruitment.perekrutan_selesai, "completed_hires", paket),
                        "completed_hires")
        n = self._bukti(paket, n, "Average quality of hire (model)",
                        self._aman(r.recruitment.kualitas_rata, "quality_of_hire_avg", paket),
                        "quality_of_hire_avg", keyakinan=0.5)

        # bukti TURUNAN: dihitung service, bukan ada di database
        ringkas = self._aman(self.services.recruitment.ringkasan, "funnel_turunan", paket)
        if ringkas and ringkas.get("kebocoran_terbesar"):
            kb = ringkas["kebocoran_terbesar"]
            paket.tambah(Evidence(
                id=f"E{n}",
                pernyataan="Stage with the largest drop-off",
                nilai=f"{kb.tahap} ({kb.konversi_dari_sebelumnya:.0%} lolos)",
                sumber="funnel_turunan",
                lapisan="turunan",
                jenis="turunan",
                grain="tahap funnel",
                catatan="Computed by comparing stages, not a figure stored in the warehouse.",
            ))

    def _skill(self, paket: EvidencePackage) -> None:
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Total organisational skill gap",
                        self._aman(r.learning.total_skill_gap, "skill_gap_total", paket),
                        "skill_gap_total")
        n = self._bukti(paket, n, "Skill gap by skill",
                        self._aman(r.learning.gap_per_skill, "skill_gap_by_skill", paket),
                        "skill_gap_by_skill", jenis="seri")
        n = self._bukti(paket, n, "Programme completion rate",
                        self._aman(r.learning.penyelesaian_program, "learning_completion", paket),
                        "learning_completion", jenis="seri")

        # ---- bukti dari KNOWLEDGE GRAPH ----
        g = self._graf()
        if g is not None:
            self._bukti_graf(
                paket, n, "Skills with the fewest active holders",
                g.skill_paling_langka(5), "graf_skill_langka", "skill",
                "Scarcity differs from gap: a skill can be rare yet seldom required, "
                "or the reverse.")

    def _organisasi(self, paket: EvidencePackage) -> None:
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Organisation health by department",
                        self._aman(r.organization.kesehatan_per_departemen,
                                   "org_health_by_department", paket),
                        "org_health_by_department", jenis="seri")
        n = self._bukti(paket, n, "Engagement by department",
                        self._aman(r.organization.keterikatan_per_departemen,
                                   "engagement_by_department", paket),
                        "engagement_by_department", jenis="seri")
        n = self._bukti(paket, n, "Organisation risk by department",
                        self._aman(r.organization.risiko_per_departemen,
                                   "org_risk_by_department", paket),
                        "org_risk_by_department", jenis="seri", keyakinan=0.9)
        self._bukti(paket, n, "Attrition by department",
                    self._aman(r.attrition.per_departemen, "attrition_by_department", paket),
                    "attrition_by_department", jenis="seri")

    def _suksesi(self, paket: EvidencePackage) -> None:
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Overall succession coverage",
                        self._aman(r.succession.cakupan, "succession_coverage", paket),
                        "succession_coverage")
        n = self._bukti(paket, n, "Succession coverage by role",
                        self._aman(r.succession.per_peran, "succession_by_role", paket),
                        "succession_by_role", jenis="seri")

        # ---- bukti dari KNOWLEDGE GRAPH (multi-hop) ----
        g = self._graf()
        if g is not None:
            n = self._bukti_graf(
                paket, n, "Managers with unusual spans of control",
                [(a.manager_key, a.bawahan_langsung) for a in g.rentang_kendali(ambang=10)],
                "graf_rentang_kendali", "manajer",
                "Traced through reporting lines. An extreme span of control makes "
                "succession difficult — a manager that stretched cannot develop anyone.")
            n = self._bukti_graf(
                paket, n, "Organisation hierarchy depth",
                g.kedalaman_hierarki(), "graf_kedalaman_hierarki", "organisasi",
                "Levels from the most junior employee to the top of the organisation.")
            self._bukti_graf(
                paket, n, "Holders of the scarcest skills (key-person risk)",
                [(r_.employee_key, r_.skor, ", ".join(r_.skill_langka))
                 for r_ in g.risiko_orang_kunci(5)],
                "graf_risiko_orang_kunci", "karyawan",
                "Scarcity is measured against the distribution of skill holders, "
                "not a fixed threshold.")

    def _kompensasi(self, paket: EvidencePackage) -> None:
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Average salary by department",
                        self._aman(r.compensation.gaji_rata_per_departemen,
                                   "avg_salary_by_department", paket),
                        "avg_salary_by_department", jenis="seri")
        self._bukti(paket, n, "Compa-ratio by department",
                    self._aman(r.compensation.compa_ratio_per_departemen,
                               "compa_ratio_by_department", paket),
                    "compa_ratio_by_department", jenis="seri")

    def _ikhtisar(self, paket: EvidencePackage) -> None:
        """Maksud tidak dikenali — berikan KPI utama."""
        n = 1
        r = self.services.repos
        n = self._bukti(paket, n, "Active headcount",
                        self._aman(r.workforce.headcount, "headcount", paket), "headcount")
        n = self._bukti(paket, n, "Voluntary attrition rate",
                        self._aman(r.attrition.rasio, "voluntary_attrition", paket),
                        "voluntary_attrition")
        n = self._bukti(paket, n, "Employees flagged at high risk",
                        self._aman(r.attrition.jumlah_berisiko, "high_risk_count", paket),
                        "high_risk_count")
        n = self._bukti(paket, n, "Succession coverage",
                        self._aman(r.succession.cakupan, "succession_coverage", paket),
                        "succession_coverage")
        n = self._bukti(paket, n, "Total skill gap",
                        self._aman(r.learning.total_skill_gap, "skill_gap_total", paket),
                        "skill_gap_total")
        # Included even in the generic collector: without a hiring figure the
        # digital twin assumes zero recruitment and headcount collapses.
        self._bukti(paket, n, "Completed hires",
                    self._aman(r.recruitment.perekrutan_selesai, "completed_hires", paket),
                    "completed_hires")


_engine: EvidenceEngine | None = None


def get_engine() -> EvidenceEngine:
    global _engine
    if _engine is None:
        _engine = EvidenceEngine()
    return _engine
