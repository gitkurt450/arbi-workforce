"""
repositories.py — Lapisan Repository (Lapisan 4a).

Membungkus Semantic Layer menjadi API per DOMAIN BISNIS.

Perbedaannya dengan Semantic Layer:
    Semantic  : "beri saya metrik bernama attrition_by_department"
    Repository: "beri saya attrition per departemen untuk domain retensi"

Repository TIDAK menulis SQL. Ia hanya memanggil metrik lewat nama, lalu
menyusun hasilnya menjadi bentuk yang bermakna bagi domainnya. Inilah yang
membuat lapisan di atasnya tidak perlu menghafal nama metrik.
"""
from __future__ import annotations

from dataclasses import dataclass

from backend.data_platform.semantic import SemanticLayer, semantic


@dataclass
class _Repo:
    """Induk semua repository. Menyimpan satu rujukan ke Semantic Layer."""
    sl: SemanticLayer = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.sl is None:
            self.sl = semantic()

    # pintasan agar repository turunan ringkas
    def _s(self, nama: str):
        return self.sl.scalar(nama)

    def _r(self, nama: str):
        return self.sl.series(nama)


# ---------------------------------------------------------------------------
class WorkforceRepository(_Repo):
    """Ketenagakerjaan: jumlah, sebaran, dan tren."""

    def headcount(self) -> int:
        return self._s("headcount")

    def per_departemen(self) -> list[tuple]:
        return self._r("headcount_by_department")

    def per_lokasi(self) -> list[tuple]:
        return self._r("headcount_by_location")

    def tren(self) -> list[tuple]:
        return self._r("headcount_trend")

    def ramalan(self) -> list[tuple]:
        return self._r("headcount_forecast")


class AttritionRepository(_Repo):
    """Pengunduran diri dan risiko keluar."""

    def rasio(self) -> float:
        return self._s("voluntary_attrition")

    def per_departemen(self) -> list[tuple]:
        return self._r("attrition_by_department")

    def jumlah_berisiko(self) -> int:
        return self._s("high_risk_count")

    def jumlah_berisiko_model(self) -> int:
        return self._s("high_risk_count_ml")

    def skor_risiko_rata(self) -> float:
        return self._s("attrition_risk_avg")

    def risiko_per_departemen(self) -> list[tuple]:
        return self._r("attrition_risk_by_department")

    # ---- deret waktu ----
    def tren_bulanan(self) -> list[tuple]:
        return self._r("attrition_monthly")

    def keluar_bulanan(self) -> list[tuple]:
        return self._r("attrition_exits_monthly")

    def tren_kuartalan_per_departemen(self) -> list[tuple]:
        return self._r("attrition_quarterly_by_department")


class RecruitmentRepository(_Repo):
    """Rekrutmen: funnel dan kualitas rekrutan."""

    def funnel(self) -> list[tuple]:
        return self._r("recruitment_funnel")

    def perekrutan_selesai(self) -> int:
        return self._s("completed_hires")

    def kualitas_rata(self) -> float:
        return self._s("quality_of_hire_avg")


class LearningRepository(_Repo):
    """Pembelajaran dan kesenjangan skill."""

    def penyelesaian_program(self) -> list[tuple]:
        return self._r("learning_completion")

    def total_skill_gap(self) -> float:
        return self._s("skill_gap_total")

    def gap_per_skill(self) -> list[tuple]:
        return self._r("skill_gap_by_skill")


class CompensationRepository(_Repo):
    """Kompensasi."""

    def gaji_rata_per_departemen(self) -> list[tuple]:
        return self._r("avg_salary_by_department")

    def compa_ratio_per_departemen(self) -> list[tuple]:
        return self._r("compa_ratio_by_department")

    def tren_gaji(self) -> list[tuple]:
        return self._r("salary_trend")


class CostRepository(_Repo):
    """Biaya dan anggaran. Seluruh angka sudah dikonversi ke EUR."""

    def total_payroll(self) -> int:
        return self._s("total_payroll_eur")

    def payroll_per_departemen(self) -> list[tuple]:
        return self._r("payroll_by_department")

    def biaya_attrition(self) -> int:
        return self._s("attrition_cost_total")

    def biaya_attrition_per_departemen(self) -> list[tuple]:
        return self._r("attrition_cost_by_department")

    def proyeksi_anggaran(self) -> list[tuple]:
        return self._r("budget_projection_by_year")

    def biaya_rekrutmen(self) -> int:
        return self._s("recruitment_cost_next_year")


class OrganizationRepository(_Repo):
    """Kesehatan organisasi."""

    def kesehatan_per_departemen(self) -> list[tuple]:
        return self._r("org_health_by_department")

    def keterikatan_per_departemen(self) -> list[tuple]:
        return self._r("engagement_by_department")

    def tren_keterikatan(self) -> list[tuple]:
        return self._r("engagement_trend")

    def tren_enps(self) -> list[tuple]:
        return self._r("enps_trend")

    def risiko_per_departemen(self) -> list[tuple]:
        return self._r("org_risk_by_department")


class SuccessionRepository(_Repo):
    """Suksesi kepemimpinan."""

    def cakupan(self) -> float:
        return self._s("succession_coverage")

    def per_peran(self) -> list[tuple]:
        return self._r("succession_by_role")


# ---------------------------------------------------------------------------
@dataclass
class Repositories:
    """Kumpulan semua repository — satu titik masuk bagi lapisan service."""
    workforce:    WorkforceRepository
    attrition:    AttritionRepository
    recruitment:  RecruitmentRepository
    learning:     LearningRepository
    compensation: CompensationRepository
    cost:         CostRepository
    organization: OrganizationRepository
    succession:   SuccessionRepository

    @classmethod
    def buat(cls, sl: SemanticLayer | None = None) -> "Repositories":
        sl = sl or semantic()
        return cls(
            workforce=WorkforceRepository(sl),
            attrition=AttritionRepository(sl),
            recruitment=RecruitmentRepository(sl),
            learning=LearningRepository(sl),
            compensation=CompensationRepository(sl),
            cost=CostRepository(sl),
            organization=OrganizationRepository(sl),
            succession=SuccessionRepository(sl),
        )


_repos: Repositories | None = None


def get_repositories() -> Repositories:
    global _repos
    if _repos is None:
        _repos = Repositories.buat()
    return _repos
