"""
services.py — Lapisan Service (Lapisan 4b).

Inilah yang dipanggil Evidence Engine, Digital Twin, dan UI.

Empat hal yang ditambahkan di atas Repository:

  1. KOMPOSISI     — satu panggilan menggabungkan beberapa metrik, sehingga
                     dashboard tidak perlu tiga kali bolak-balik ke BigQuery.
  2. CACHING       — panggilan identik dalam 5 menit hanya menyentuh gudang
                     sekali. BigQuery menagih per byte; ini menghemat nyata.
  3. VALIDASI      — hasil yang mustahil ditolak sebelum sampai ke pengguna.
  4. WAWASAN TURUNAN — angka yang dihitung dari beberapa metrik, misalnya
                     konversi antar tahap funnel atau rasio defisiensi skill.
                     Dihitung SEKALI di sini, bukan diulang di setiap halaman.

Keluarannya berupa dataclass, bukan tuple mentah — agar pemanggil membaca
`ringkasan.attrition` alih-alih `hasil[1]`.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from backend.data_platform.cache import TTLCache, get_cache
from backend.data_platform.validation import cacah, rasio, tidak_kosong
from backend.repositories.repositories import Repositories, get_repositories



def _opsional(fn, bawaan=None):
    """
    Ambil nilai yang BOLEH tidak ada.

    Metrik dari prediction store (Lapisan 2) belum tentu tersedia — misalnya
    saat pengembangan lokal sebelum model dilatih. Platform harus tetap
    berjalan dengan metrik mart saja, bukan gagal total.
    """
    try:
        return fn()
    except Exception:                        # noqa: BLE001
        return bawaan


# =========================================================== bentuk keluaran
@dataclass
class RingkasanKetenagakerjaan:
    headcount: int
    attrition: float
    berisiko_tinggi: int
    proporsi_berisiko: float
    tren: list[tuple]
    ramalan: list[tuple] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class TahapFunnel:
    tahap: str
    jumlah: int
    konversi_dari_sebelumnya: float | None
    konversi_dari_awal: float


@dataclass
class PrioritasSkill:
    skill: str
    total_gap: float
    peringkat: int


@dataclass
class DepartemenBerisiko:
    departemen: str
    skor_risiko_org: float
    attrition: float
    kesehatan: float


# =============================================================== induk service
@dataclass
class _Service:
    repos: Repositories = None       # type: ignore[assignment]
    cache: TTLCache = None           # type: ignore[assignment]

    def __post_init__(self):
        if self.repos is None:
            self.repos = get_repositories()
        if self.cache is None:
            self.cache = get_cache()


# =============================================================== service nyata
class WorkforceService(_Service):
    """Gambaran ketenagakerjaan untuk dashboard eksekutif."""

    def ringkasan(self, sertakan_ramalan: bool = True) -> RingkasanKetenagakerjaan:
        def hitung() -> RingkasanKetenagakerjaan:
            w, a = self.repos.workforce, self.repos.attrition

            headcount = cacah(w.headcount(), "headcount", minimum=1)
            attrition = rasio(a.rasio(), "voluntary_attrition")
            berisiko = cacah(a.jumlah_berisiko(), "high_risk_count")
            tren = tidak_kosong(w.tren(), "headcount_trend")

            ramalan: list[tuple] = []
            if sertakan_ramalan:
                try:
                    ramalan = w.ramalan()
                except Exception:            # noqa: BLE001
                    ramalan = []             # prediction store belum ada — bukan error fatal

            return RingkasanKetenagakerjaan(
                headcount=headcount,
                attrition=attrition,
                berisiko_tinggi=berisiko,
                # wawasan turunan: proporsi, bukan hanya angka mutlak
                proporsi_berisiko=round(berisiko / headcount, 3),
                tren=tren,
                ramalan=ramalan,
            )

        return self.cache.bungkus(f"workforce.ringkasan.{sertakan_ramalan}", hitung)

    def sebaran(self) -> dict:
        def hitung():
            w = self.repos.workforce
            return {
                "per_departemen": tidak_kosong(w.per_departemen(), "headcount_by_department"),
                "per_lokasi": tidak_kosong(w.per_lokasi(), "headcount_by_location"),
            }
        return self.cache.bungkus("workforce.sebaran", hitung)


class TalentRiskService(_Service):
    """Risiko retensi — menggabungkan attrition, skor model, dan konteks unit."""

    def gambaran(self) -> dict:
        def hitung():
            a = self.repos.attrition
            hasil = {
                "attrition": rasio(a.rasio(), "voluntary_attrition"),
                "berisiko_tinggi": cacah(a.jumlah_berisiko(), "high_risk_count"),
                "attrition_per_departemen": tidak_kosong(
                    a.per_departemen(), "attrition_by_department"
                ),
            }
            # metrik model bersifat opsional — platform tetap jalan tanpanya
            try:
                hasil["skor_risiko_rata"] = rasio(a.skor_risiko_rata(), "attrition_risk_avg")
                hasil["risiko_per_departemen"] = a.risiko_per_departemen()
                hasil["sumber_risiko"] = "model"
            except Exception:                # noqa: BLE001
                hasil["sumber_risiko"] = "heuristik"
            return hasil

        return self.cache.bungkus("talent.gambaran", hitung)

    def departemen_paling_berisiko(self, n: int = 5) -> list[DepartemenBerisiko]:
        """Gabungkan tiga sudut pandang menjadi satu daftar prioritas."""
        def hitung():
            org = self.repos.organization
            att = dict(self.repos.attrition.per_departemen())
            sehat = dict(org.kesehatan_per_departemen())
            try:
                risiko = dict(org.risiko_per_departemen())
            except Exception:                # noqa: BLE001
                risiko = {}

            baris = [
                DepartemenBerisiko(
                    departemen=d,
                    skor_risiko_org=float(risiko.get(d, 0) or 0),
                    attrition=float(att.get(d, 0) or 0),
                    kesehatan=float(sehat.get(d, 0) or 0),
                )
                for d in sehat
            ]
            # urut menurut risiko organisasi, lalu attrition
            baris.sort(key=lambda b: (-b.skor_risiko_org, -b.attrition))
            return baris[:n]

        return self.cache.bungkus(f"talent.departemen_berisiko.{n}", hitung)


class RecruitmentService(_Service):
    """Funnel rekrutmen beserta konversi antar tahap."""

    def funnel(self) -> list[TahapFunnel]:
        def hitung():
            baris = tidak_kosong(self.repos.recruitment.funnel(), "recruitment_funnel")
            awal = float(baris[0][1]) or 1.0
            keluar: list[TahapFunnel] = []
            sebelumnya = None
            for tahap, jumlah in baris:
                jumlah = int(jumlah)
                keluar.append(
                    TahapFunnel(
                        tahap=tahap,
                        jumlah=jumlah,
                        # wawasan turunan: konversi dihitung di sini, sekali
                        konversi_dari_sebelumnya=(
                            round(jumlah / sebelumnya, 3) if sebelumnya else None
                        ),
                        konversi_dari_awal=round(jumlah / awal, 3),
                    )
                )
                sebelumnya = jumlah
            return keluar

        return self.cache.bungkus("recruitment.funnel", hitung)

    def ringkasan(self) -> dict:
        def hitung():
            r = self.repos.recruitment
            tahapan = self.funnel()
            hasil = {
                "tahapan": tahapan,
                "perekrutan_selesai": cacah(r.perekrutan_selesai(), "open_vacancies"),
                # tahap dengan penurunan terbesar — tempat perbaikan paling berdampak
                "kebocoran_terbesar": min(
                    (t for t in tahapan if t.konversi_dari_sebelumnya is not None),
                    key=lambda t: t.konversi_dari_sebelumnya,
                    default=None,
                ),
            }
            try:
                hasil["kualitas_rata"] = r.kualitas_rata()
            except Exception:                # noqa: BLE001
                hasil["kualitas_rata"] = None
            return hasil

        return self.cache.bungkus("recruitment.ringkasan", hitung)


class SkillService(_Service):
    """Kesenjangan skill dan prioritas reskilling."""

    def prioritas(self, n: int = 10) -> list[PrioritasSkill]:
        def hitung():
            baris = _opsional(self.repos.learning.gap_per_skill, []) or []
            return [
                PrioritasSkill(skill=s, total_gap=float(g), peringkat=i)
                for i, (s, g) in enumerate(baris[:n], start=1)
            ]
        return self.cache.bungkus(f"skill.prioritas.{n}", hitung)

    def ringkasan(self) -> dict:
        def hitung():
            lr = self.repos.learning
            return {
                "total_gap": _opsional(lr.total_skill_gap),
                "prioritas": self.prioritas(),
                "penyelesaian_program": lr.penyelesaian_program(),
                "tersedia": _opsional(lr.total_skill_gap) is not None,
            }
        return self.cache.bungkus("skill.ringkasan", hitung)


class ExecutiveService(_Service):
    """KPI utama untuk halaman depan — satu panggilan, semua angka penting."""

    def kpi(self) -> dict:
        def hitung():
            w = WorkforceService(self.repos, self.cache).ringkasan()
            s = self.repos.succession
            return {
                # ---- selalu tersedia (dari mart) ----
                "headcount": w.headcount,
                "attrition": w.attrition,
                "berisiko_tinggi": w.berisiko_tinggi,
                "proporsi_berisiko": w.proporsi_berisiko,
                "cakupan_suksesi": rasio(s.cakupan(), "succession_coverage"),
                "perekrutan_selesai": self.repos.recruitment.perekrutan_selesai(),
                # ---- opsional (dari prediction store) ----
                "total_skill_gap": _opsional(self.repos.learning.total_skill_gap),
                "kualitas_rekrutan": _opsional(self.repos.recruitment.kualitas_rata),
            }
        return self.cache.bungkus("executive.kpi", hitung)


# =============================================================== titik masuk
@dataclass
class Services:
    workforce:   WorkforceService
    talent:      TalentRiskService
    recruitment: RecruitmentService
    skill:       SkillService
    executive:   ExecutiveService
    # dibuka agar lapisan di atasnya (Evidence Engine) bisa mengakses
    # repository secara langsung untuk bukti yang tidak perlu komposisi
    repos:       Repositories = None      # type: ignore[assignment]
    cache:       TTLCache = None          # type: ignore[assignment]

    @classmethod
    def buat(cls, repos: Repositories | None = None,
             cache: TTLCache | None = None) -> "Services":
        repos = repos or get_repositories()
        cache = cache or get_cache()
        return cls(
            repos=repos,
            cache=cache,
            workforce=WorkforceService(repos, cache),
            talent=TalentRiskService(repos, cache),
            recruitment=RecruitmentService(repos, cache),
            skill=SkillService(repos, cache),
            executive=ExecutiveService(repos, cache),
        )


_services: Services | None = None


def get_services() -> Services:
    global _services
    if _services is None:
        _services = Services.buat()
    return _services
