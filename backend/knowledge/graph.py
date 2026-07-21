"""
graph.py — Knowledge Graph (Lapisan 4).

Membangun graf pengetahuan dari data mart, lalu menjawab pertanyaan yang
menuntut BEBERAPA LOMPATAN — jenis pertanyaan yang mahal atau berbelit
bila ditulis sebagai SQL.

    SQL unggul  : "berapa banyak", "rata-rata", "kelompokkan menurut"
    Graf unggul : "bagaimana A terhubung ke B", "siapa yang bisa
                  menggantikan siapa", "berapa lompatan dari sini ke sana"

MENGAPA NetworkX, BUKAN Neo4j:
Graf ini berukuran ~4.100 node dan ~30.000 edge — muat di memori dengan
mudah, dan dibangun ulang dalam hitungan detik. Neo4j menambah server yang
harus dipasang, diamankan, dan dirawat, tanpa memberi kemampuan tambahan
pada skala ini. Neo4j baru masuk akal bila graf tumbuh ke jutaan node atau
diakses banyak aplikasi sekaligus.

Struktur graf:
    Karyawan  --MELAPOR_KE-->  Karyawan     (hierarki organisasi)
    Karyawan  --PUNYA_SKILL--> Skill        (dengan tingkat penguasaan)
    Karyawan  --DI_PERAN-->    Peran
    Peran     --MENUNTUT-->    Skill        (dengan level yang dituntut)
    Peran     --JALUR_KE-->    Peran        (jalur karier)
    Karyawan  --DI_DEPARTEMEN--> Departemen
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import networkx as nx


# ---------------------------------------------------------------- keluaran
@dataclass
class KandidatPengganti:
    employee_key: str
    skill_terpenuhi: int
    skill_dituntut: int
    kecocokan: float
    skill_kurang: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "employee_key": self.employee_key,
            "skill_terpenuhi": self.skill_terpenuhi,
            "skill_dituntut": self.skill_dituntut,
            "kecocokan": self.kecocokan,
            "skill_kurang": self.skill_kurang,
        }


@dataclass
class AnomaliRentangKendali:
    manager_key: str
    bawahan_langsung: int
    keterangan: str


@dataclass
class RisikoOrangKunci:
    employee_key: str
    skill_langka: list[str]
    skor: float
    keterangan: str


# ---------------------------------------------------------------------------
class HeliosGraph:
    """Graf pengetahuan organisasi Helios."""

    def __init__(self) -> None:
        self.g = nx.DiGraph()
        self._terbangun = False

    # ------------------------------------------------------------ pembangunan
    def bangun(self, conn) -> "HeliosGraph":
        """
        Bangun graf dari koneksi gudang data.

        `conn` adalah ConnectionManager — graf dibangun dari tabel mart,
        bukan dari SQL ad-hoc di sini.
        """
        p = self._prefiks(conn)

        # ---- node: skill ----
        for r in conn.query(f"SELECT skill_key, skill_name, category, "
                            f"strategic_importance, criticality FROM {p}dim_skill"):
            self.g.add_node(f"S:{r['skill_key']}", tipe="Skill",
                            nama=r["skill_name"], kategori=r["category"],
                            kritikalitas=r["criticality"])

        # ---- node: departemen ----
        for r in conn.query(f"SELECT department_key, department_name, headcount, "
                            f"health FROM {p}dim_department"):
            self.g.add_node(f"D:{r['department_key']}", tipe="Departemen",
                            nama=r["department_name"], headcount=r["headcount"],
                            kesehatan=r["health"])

        # ---- node: peran ----
        for r in conn.query(f"SELECT job_role_id, job_title, job_level, "
                            f"career_band FROM {p}stg_job_roles"):
            self.g.add_node(f"R:{r['job_role_id']}", tipe="Peran",
                            nama=r["job_title"], level=r["job_level"],
                            band=r["career_band"])

        # ---- node: karyawan + edge ke departemen & peran ----
        for r in conn.query(
            f"SELECT e.employee_key, e.job_role_id, e.manager_id, e.is_active, "
            f"       d.department_key "
            f"FROM {p}stg_employees e "
            f"LEFT JOIN {p}dim_employee d ON d.employee_key = e.employee_key"
        ):
            k = f"E:{r['employee_key']}"
            self.g.add_node(k, tipe="Karyawan", aktif=bool(r["is_active"]))
            if r.get("department_key") is not None:
                self.g.add_edge(k, f"D:{r['department_key']}", relasi="DI_DEPARTEMEN")
            if r.get("job_role_id"):
                self.g.add_edge(k, f"R:{r['job_role_id']}", relasi="DI_PERAN")
            mgr = (r.get("manager_id") or "").strip()
            if mgr:
                self.g.add_edge(k, f"E:{mgr}", relasi="MELAPOR_KE")

        # ---- edge: karyawan punya skill ----
        for r in conn.query(f"SELECT employee_key, skill_id, proficiency_level "
                            f"FROM {p}stg_employee_skills"):
            self.g.add_edge(f"E:{r['employee_key']}", f"S:{r['skill_id']}",
                            relasi="PUNYA_SKILL", level=r["proficiency_level"])

        # ---- edge: peran menuntut skill ----
        for r in conn.query(f"SELECT job_role_id, skill_id, required_level "
                            f"FROM {p}stg_role_required_skills"):
            self.g.add_edge(f"R:{r['job_role_id']}", f"S:{r['skill_id']}",
                            relasi="MENUNTUT", level=r["required_level"])

        # ---- edge: jalur karier ----
        for r in conn.query(f"SELECT from_role, to_role, required_readiness "
                            f"FROM {p}stg_career_paths"):
            self.g.add_edge(f"R:{r['from_role']}", f"R:{r['to_role']}",
                            relasi="JALUR_KE", kesiapan=r["required_readiness"])

        self._terbangun = True
        return self

    @staticmethod
    def _prefiks(conn) -> str:
        if getattr(conn, "backend", "duckdb") == "bigquery":
            s = conn.settings.bigquery
            return f"`{s.project}.{s.dataset}`."
        return ""

    # ------------------------------------------------------------- ringkasan
    def statistik(self) -> dict:
        tipe: dict[str, int] = {}
        for _, d in self.g.nodes(data=True):
            tipe[d.get("tipe", "?")] = tipe.get(d.get("tipe", "?"), 0) + 1
        relasi: dict[str, int] = {}
        for _, _, d in self.g.edges(data=True):
            relasi[d.get("relasi", "?")] = relasi.get(d.get("relasi", "?"), 0) + 1
        return {"node": self.g.number_of_nodes(), "edge": self.g.number_of_edges(),
                "per_tipe": tipe, "per_relasi": relasi}

    # -------------------------------------------------------------- kueri
    def _tetangga(self, simpul: str, relasi: str) -> list[tuple[str, dict]]:
        return [(t, d) for _, t, d in self.g.out_edges(simpul, data=True)
                if d.get("relasi") == relasi]

    def kandidat_pengganti(self, role_id: str, batas: int = 5,
                           hanya_aktif: bool = True) -> list[KandidatPengganti]:
        """
        Siapa yang bisa mengisi sebuah peran, dan skill apa yang masih kurang.

        Jalur graf: Peran --MENUNTUT--> Skill <--PUNYA_SKILL-- Karyawan
        Dua lompatan; di SQL memerlukan join bertingkat dan agregasi bersyarat.
        """
        simpul_peran = f"R:{role_id}"
        if simpul_peran not in self.g:
            return []

        dituntut = {t: d.get("level", 0)
                    for t, d in self._tetangga(simpul_peran, "MENUNTUT")}
        if not dituntut:
            return []

        # kumpulkan karyawan yang punya minimal satu skill yang dituntut
        calon: dict[str, dict[str, int]] = {}
        for skill in dituntut:
            for sumber, _, d in self.g.in_edges(skill, data=True):
                if d.get("relasi") != "PUNYA_SKILL":
                    continue
                if hanya_aktif and not self.g.nodes[sumber].get("aktif", False):
                    continue
                calon.setdefault(sumber, {})[skill] = d.get("level", 0)

        hasil: list[KandidatPengganti] = []
        for karyawan, punya in calon.items():
            terpenuhi = [s for s, req in dituntut.items()
                         if punya.get(s, 0) >= req]
            kurang = [self.g.nodes[s].get("nama", s) for s in dituntut
                      if punya.get(s, 0) < req_level(dituntut, s)]
            hasil.append(KandidatPengganti(
                employee_key=karyawan.removeprefix("E:"),
                skill_terpenuhi=len(terpenuhi),
                skill_dituntut=len(dituntut),
                kecocokan=round(len(terpenuhi) / len(dituntut), 3),
                skill_kurang=sorted(kurang)[:5],
            ))
        hasil.sort(key=lambda k: (-k.kecocokan, k.employee_key))
        return hasil[:batas]

    def jalur_karier(self, dari_role: str, ke_role: str) -> list[str] | None:
        """Rute terpendek antar peran melalui jalur karier yang ada."""
        a, b = f"R:{dari_role}", f"R:{ke_role}"
        if a not in self.g or b not in self.g:
            return None
        jalur_saja = nx.DiGraph()
        for u, v, d in self.g.edges(data=True):
            if d.get("relasi") == "JALUR_KE":
                jalur_saja.add_edge(u, v)
        try:
            rute = nx.shortest_path(jalur_saja, a, b)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        return [self.g.nodes[n].get("nama", n) for n in rute]

    def rentang_kendali(self, ambang: int = 10) -> list[AnomaliRentangKendali]:
        """
        Manajer dengan bawahan langsung jauh di atas kebiasaan.

        Jalur graf: hitung derajat masuk relasi MELAPOR_KE.
        """
        hitung: dict[str, int] = {}
        for u, v, d in self.g.edges(data=True):
            if d.get("relasi") == "MELAPOR_KE":
                hitung[v] = hitung.get(v, 0) + 1
        if not hitung:
            return []
        nilai = sorted(hitung.values())
        median = nilai[len(nilai) // 2]
        p90 = nilai[int(len(nilai) * 0.9)]

        hasil = []
        for mgr, n in sorted(hitung.items(), key=lambda x: -x[1]):
            if n < ambang:
                continue
            hasil.append(AnomaliRentangKendali(
                manager_key=mgr.removeprefix("E:"),
                bawahan_langsung=n,
                keterangan=(f"{n} direct reports, while 90% of other managers "
                            f"have {p90} or fewer (median {median})"),
            ))
        return hasil

    def kedalaman_hierarki(self) -> int:
        """Berapa tingkat dari karyawan terbawah sampai puncak organisasi."""
        maksimum = 0
        for n, d in self.g.nodes(data=True):
            if d.get("tipe") != "Karyawan":
                continue
            level, kini, dikunjungi = 0, n, {n}
            while True:
                atasan = self._tetangga(kini, "MELAPOR_KE")
                if not atasan:
                    break
                berikut = atasan[0][0]
                if berikut in dikunjungi or level > 20:   # jaga dari siklus
                    break
                dikunjungi.add(berikut)
                kini = berikut
                level += 1
            maksimum = max(maksimum, level)
        return maksimum

    def risiko_orang_kunci(self, batas: int = 5,
                           persentil_langka: float = 0.25) -> list[RisikoOrangKunci]:
        """
        Karyawan yang memegang skill paling langka — titik kegagalan tunggal.

        Ambang kelangkaan bersifat RELATIF (persentil terbawah dari sebaran
        jumlah pemegang), bukan angka mati. Ambang tetap akan usang begitu
        ukuran organisasi berubah: pada data ini skill terlangka dipegang 138
        orang, sehingga ambang "kurang dari 30" akan menyaring habis semuanya.
        """
        pemegang: dict[str, list[str]] = {}
        for u, v, d in self.g.edges(data=True):
            if d.get("relasi") != "PUNYA_SKILL":
                continue
            if not self.g.nodes[u].get("aktif", False):
                continue
            pemegang.setdefault(v, []).append(u)
        if not pemegang:
            return []

        jumlah = sorted(len(v) for v in pemegang.values())
        ambang = jumlah[max(0, int(len(jumlah) * persentil_langka) - 1)]

        skor_karyawan: dict[str, list[tuple[str, int, int]]] = {}
        for skill, orang in pemegang.items():
            if len(orang) > ambang:
                continue
            kritikalitas = self.g.nodes[skill].get("kritikalitas", 1) or 1
            for k in orang:
                skor_karyawan.setdefault(k, []).append(
                    (self.g.nodes[skill].get("nama", skill), len(orang), kritikalitas)
                )

        hasil = []
        for k, daftar in skor_karyawan.items():
            # skor = jumlah (kritikalitas / jumlah pemegang) — makin langka dan
            # makin kritis sebuah skill, makin besar sumbangannya
            skor = sum(kr / jml for _, jml, kr in daftar)
            hasil.append(RisikoOrangKunci(
                employee_key=k.removeprefix("E:"),
                skill_langka=[nama for nama, _, _ in sorted(daftar, key=lambda x: x[1])[:3]],
                skor=round(skor, 4),
                keterangan=f"holds {len(daftar)} of the scarcest skills "
                           f"(threshold: {ambang} holders or fewer)",
            ))
        hasil.sort(key=lambda r: -r.skor)
        return hasil[:batas]

    def skill_paling_langka(self, batas: int = 5) -> list[tuple[str, int, int]]:
        """(nama skill, jumlah pemegang aktif, kritikalitas)."""
        hitung: dict[str, int] = {}
        for u, v, d in self.g.edges(data=True):
            if d.get("relasi") == "PUNYA_SKILL" and self.g.nodes[u].get("aktif"):
                hitung[v] = hitung.get(v, 0) + 1
        baris = [(self.g.nodes[s].get("nama", s), n,
                  self.g.nodes[s].get("kritikalitas", 1))
                 for s, n in hitung.items()]
        baris.sort(key=lambda x: (x[1], -x[2]))
        return baris[:batas]


def req_level(dituntut: dict[str, Any], skill: str) -> int:
    return dituntut.get(skill, 0) or 0


_graph: HeliosGraph | None = None


def get_graph(conn=None) -> HeliosGraph:
    """Graf dibangun sekali lalu dipakai bersama (mahal untuk dibangun ulang)."""
    global _graph
    if _graph is None or not _graph._terbangun:
        from backend.data_platform.connection import get_connection
        _graph = HeliosGraph().bangun(conn or get_connection())
    return _graph


def reset_graph() -> None:
    global _graph
    _graph = None
