"""
lineage.py — silsilah data (Lapisan 10a).

Menjawab pertanyaan yang harus bisa dijawab setiap sistem yang angkanya
dipakai mengambil keputusan: **angka ini berasal dari mana?**

Rantai yang ditelusuri:

    metrik              voluntary_attrition
      ↓ (baca SQL)      cari pola {p}<nama_tabel>
    tabel mart          fact_attrition · dim_employee
      ↓ (manifest dbt)  depends_on.nodes
    model staging       stg_employees · stg_organizations
      ↓ (manifest dbt)  depends_on.nodes -> source.*
    tabel raw           raw_employees · raw_organizations
      ↓ (konvensi)      raw_<nama> berasal dari data/<nama>.csv
    berkas asal         employees.csv · organizations.csv

Sumber datanya adalah artefak yang SUDAH dihasilkan dbt setiap kali `dbt build`
dijalankan — tidak ada yang perlu dipelihara terpisah, sehingga silsilah tidak
bisa basi tanpa ketahuan.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "target"


# --------------------------------------------------------------- keluaran
@dataclass
class SimpulSilsilah:
    """Satu simpul dalam rantai silsilah."""
    nama: str
    jenis: str                    # metrik | mart | staging | intermediate | raw | berkas
    keterangan: str = ""
    anak: list["SimpulSilsilah"] = field(default_factory=list)

    def datar(self, tingkat: int = 0) -> list[tuple[int, "SimpulSilsilah"]]:
        hasil = [(tingkat, self)]
        for a in self.anak:
            hasil += a.datar(tingkat + 1)
        return hasil

    def as_dict(self) -> dict:
        return {
            "nama": self.nama,
            "jenis": self.jenis,
            "keterangan": self.keterangan,
            "anak": [a.as_dict() for a in self.anak],
        }

    def berkas_asal(self) -> list[str]:
        """Kumpulkan seluruh berkas CSV di ujung rantai."""
        keluar = []
        for _, n in self.datar():
            if n.jenis == "file":
                keluar.append(n.nama)
        return sorted(set(keluar))


# ---------------------------------------------------------------------------
class Lineage:
    """Pembaca silsilah dari artefak dbt."""

    PREFIKS = "model.helios_platform."

    def __init__(self, target_dir: Path | None = None):
        self.target = target_dir or TARGET
        self._manifest: dict | None = None

    # ------------------------------------------------------------ artefak
    @property
    def tersedia(self) -> bool:
        return (self.target / "manifest.json").exists()

    @property
    def manifest(self) -> dict:
        if self._manifest is None:
            berkas = self.target / "manifest.json"
            if not berkas.exists():
                raise FileNotFoundError(
                    f"{berkas} tidak ditemukan. Jalankan `dbt build` lebih dulu — "
                    "silsilah dibaca dari artefak yang dihasilkan dbt."
                )
            self._manifest = json.loads(berkas.read_text(encoding="utf-8"))
        return self._manifest

    # ------------------------------------------------------- metrik→tabel
    @staticmethod
    def tabel_dari_metrik(nama_metrik: str) -> list[str]:
        """Ekstrak nama tabel dari SQL metrik lewat placeholder {p}."""
        from backend.data_platform.semantic import METRICS

        m = METRICS.get(nama_metrik)
        if m is None:
            return []
        return sorted(set(re.findall(r"\{p\}(\w+)", m.sql)))

    # ------------------------------------------------------ telusuri model
    def _jenis_model(self, nama: str) -> str:
        if nama.startswith("stg_"):
            return "staging"
        if nama.startswith("int_"):
            return "intermediate"
        if nama.startswith("raw_"):
            return "raw"
        return "mart"

    def _telusuri_model(self, nama: str, terlihat: set[str] | None = None) -> SimpulSilsilah:
        terlihat = terlihat if terlihat is not None else set()
        simpul = SimpulSilsilah(nama=nama, jenis=self._jenis_model(nama))

        kunci = f"{self.PREFIKS}{nama}"
        if kunci in terlihat:
            simpul.keterangan = "(already traced)"
            return simpul
        terlihat.add(kunci)

        node = self.manifest["nodes"].get(kunci)
        if node is None:
            # bukan model dbt — kemungkinan tabel hasil BigQuery ML
            simpul.jenis = "prediction" if nama.startswith("prediction_") else "external"
            simpul.keterangan = ("created outside dbt (BigQuery ML)"
                                 if nama.startswith("prediction_") else "external source")
            return simpul

        for dep in node.get("depends_on", {}).get("nodes", []):
            if dep.startswith("model."):
                simpul.anak.append(self._telusuri_model(dep.split(".")[-1], terlihat))
            elif dep.startswith("source."):
                nama_raw = dep.split(".")[-1]
                raw = SimpulSilsilah(nama=nama_raw, jenis="raw")
                raw.anak.append(SimpulSilsilah(
                    nama=self._berkas_untuk(nama_raw), jenis="file",
                    keterangan="loaded by scripts/load_raw.py",
                ))
                simpul.anak.append(raw)
            elif dep.startswith("seed."):
                nama_seed = dep.split(".")[-1]
                simpul.anak.append(SimpulSilsilah(
                    nama=nama_seed, jenis="seed",
                    keterangan="values set by hand (a stated assumption)",
                    anak=[SimpulSilsilah(nama=f"seeds/{nama_seed}.csv", jenis="file")],
                ))
        return simpul

    @staticmethod
    def _berkas_untuk(nama_raw: str) -> str:
        """raw_employees -> data/employees.csv (mengikuti konvensi load_raw.py)."""
        inti = nama_raw.removeprefix("raw_")
        return f"data/{inti}.csv"

    # ---------------------------------------------------------- antarmuka
    def untuk_metrik(self, nama_metrik: str) -> SimpulSilsilah:
        """Silsilah lengkap sebuah metrik, dari definisi sampai berkas CSV."""
        from backend.data_platform.semantic import METRICS

        m = METRICS.get(nama_metrik)
        akar = SimpulSilsilah(
            nama=nama_metrik,
            jenis="metric",
            keterangan=(m.description if m else "unknown metric"),
        )
        for tabel in self.tabel_dari_metrik(nama_metrik):
            akar.anak.append(self._telusuri_model(tabel))
        return akar

    def untuk_tabel(self, nama_tabel: str) -> SimpulSilsilah:
        return self._telusuri_model(nama_tabel)

    def hilir_dari(self, nama_tabel: str) -> list[str]:
        """
        Apa saja yang akan terpengaruh bila tabel ini berubah?

        Pertanyaan ini yang harus dijawab SEBELUM mengubah sebuah model —
        dan mustahil dijawab tanpa grafik ketergantungan.
        """
        kunci = f"{self.PREFIKS}{nama_tabel}"
        anak = self.manifest.get("child_map", {}).get(kunci, [])
        return sorted(
            d.split(".")[-1] for d in anak
            if d.startswith("model.")
        )

    def metrik_yang_memakai(self, nama_tabel: str) -> list[str]:
        """Metrik mana saja yang membaca tabel ini."""
        from backend.data_platform.semantic import METRICS

        return sorted(
            n for n in METRICS
            if nama_tabel in self.tabel_dari_metrik(n)
        )

    def ringkas(self, nama_metrik: str) -> str:
        """Silsilah dalam bentuk teks berjenjang."""
        akar = self.untuk_metrik(nama_metrik)
        baris = []
        for tingkat, n in akar.datar():
            awalan = "  " * tingkat + ("└─ " if tingkat else "")
            label = f"[{n.jenis}]".ljust(14)
            baris.append(f"{awalan}{label} {n.nama}")
        return "\n".join(baris)


_lineage: Lineage | None = None


def get_lineage() -> Lineage:
    global _lineage
    if _lineage is None:
        _lineage = Lineage()
    return _lineage
