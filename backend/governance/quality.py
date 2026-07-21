"""
quality.py — kualitas data (Lapisan 10b).

Menjawab pertanyaan kedua yang harus bisa dijawab setiap angka:
**seberapa layak angka ini dipercaya?**

Sumbernya artefak dbt yang dihasilkan setiap `dbt build`:

    run_results.json   status tiap model & tes, beserta waktu jalannya
    manifest.json      tes mana menguji tabel mana

Dengan begitu status kualitas tidak perlu dipelihara terpisah — ia selalu
mencerminkan build terakhir yang benar-benar dijalankan.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "target"


@dataclass
class KualitasTabel:
    """
    Quality summary for one table.

    A partial build — `dbt build --select some_model+` — writes results for the
    selected nodes and marks the rest as skipped. Counting a skipped test as a
    failure produced a contradiction on screen: the summary reported zero
    failures while the table beside it showed several, which undermines the
    whole point of a page about trust.

    Skipped is therefore tracked separately, and "was not part of the last run"
    is stated as such rather than dressed up as a problem.
    """
    tabel: str
    tes_lulus: int = 0
    tes_gagal: int = 0
    tes_peringatan: int = 0
    tes_dilewati: int = 0
    dibangun: bool = False
    dilewati: bool = False          # present in the run, but not executed
    ada_di_run: bool = False        # appeared in the last run at all
    waktu_build: str | None = None
    daftar_tes: list[str] = field(default_factory=list)

    @property
    def total_tes(self) -> int:
        return self.tes_lulus + self.tes_gagal + self.tes_peringatan

    @property
    def sehat(self) -> bool:
        """Skipped is not unhealthy — it simply was not checked this time."""
        return self.tes_gagal == 0

    @property
    def status(self) -> str:
        """
        Three situations that a single label used to blur together:

          - a check genuinely failed
          - the table was outside the last run, so nothing is known about it now
          - the table was run and has no checks defined
        """
        if self.tes_gagal:
            return f"{self.tes_gagal} checks FAILED"
        if self.dilewati or not self.ada_di_run:
            return "not in last run"
        if not self.dibangun:
            return "not built"
        if self.total_tes == 0:
            return "no checks"
        return f"{self.tes_lulus} checks passed"

    def as_dict(self) -> dict:
        return {
            "tabel": self.tabel,
            "status": self.status,
            "sehat": self.sehat,
            "tes_lulus": self.tes_lulus,
            "tes_gagal": self.tes_gagal,
            "tes_dilewati": self.tes_dilewati,
            "ada_di_run": self.ada_di_run,
            "total_tes": self.total_tes,
            "waktu_build": self.waktu_build,
        }


@dataclass
class RingkasanKualitas:
    waktu_build: str | None
    model_sukses: int
    model_gagal: int
    tes_lulus: int
    tes_gagal: int
    tabel_tanpa_tes: list[str] = field(default_factory=list)
    tabel_dilewati: list[str] = field(default_factory=list)

    @property
    def sehat(self) -> bool:
        return self.model_gagal == 0 and self.tes_gagal == 0

    @property
    def cakupan_tes(self) -> float:
        """Berapa proporsi tabel yang punya minimal satu tes."""
        total = self.model_sukses + self.model_gagal
        if not total:
            return 0.0
        teruji = total - len(self.tabel_tanpa_tes)
        return round(teruji / total, 3)

    @property
    def umur_jam(self) -> float | None:
        """Berapa jam sejak build terakhir."""
        if not self.waktu_build:
            return None
        try:
            t = datetime.fromisoformat(self.waktu_build.replace("Z", "+00:00"))
            return round((datetime.now(timezone.utc) - t).total_seconds() / 3600, 1)
        except Exception:                            # noqa: BLE001
            return None

    def as_dict(self) -> dict:
        return {
            "waktu_build": self.waktu_build,
            "umur_jam": self.umur_jam,
            "sehat": self.sehat,
            "model_sukses": self.model_sukses,
            "model_gagal": self.model_gagal,
            "tes_lulus": self.tes_lulus,
            "tes_gagal": self.tes_gagal,
            "cakupan_tes": self.cakupan_tes,
            "tabel_tanpa_tes": self.tabel_tanpa_tes,
            "tabel_dilewati": self.tabel_dilewati,
            "build_parsial": bool(self.tabel_dilewati),
        }


# ---------------------------------------------------------------------------
class DataQuality:
    """Pembaca status kualitas dari artefak dbt."""

    PREFIKS = "model.helios_platform."

    def __init__(self, target_dir: Path | None = None):
        self.target = target_dir or TARGET
        self._manifest: dict | None = None
        self._results: dict | None = None

    @property
    def tersedia(self) -> bool:
        return ((self.target / "run_results.json").exists()
                and (self.target / "manifest.json").exists())

    def _muat(self, nama: str) -> dict:
        berkas = self.target / nama
        if not berkas.exists():
            raise FileNotFoundError(
                f"{berkas} tidak ditemukan. Jalankan `dbt build` lebih dulu — "
                "status kualitas dibaca dari artefak yang dihasilkan dbt."
            )
        return json.loads(berkas.read_text(encoding="utf-8"))

    @property
    def manifest(self) -> dict:
        if self._manifest is None:
            self._manifest = self._muat("manifest.json")
        return self._manifest

    @property
    def results(self) -> dict:
        if self._results is None:
            self._results = self._muat("run_results.json")
        return self._results

    # ------------------------------------------------------------- kueri
    def _tabel_yang_diuji(self, uid_tes: str) -> list[str]:
        node = self.manifest["nodes"].get(uid_tes, {})
        return [d.split(".")[-1]
                for d in node.get("depends_on", {}).get("nodes", [])
                if d.startswith("model.")]

    def per_tabel(self) -> dict[str, KualitasTabel]:
        """Status kualitas seluruh tabel."""
        keluar: dict[str, KualitasTabel] = {}

        for hasil in self.results.get("results", []):
            uid = hasil.get("unique_id", "")
            status = hasil.get("status")
            waktu = hasil.get("timing", [{}])
            selesai = waktu[-1].get("completed_at") if waktu else None

            if uid.startswith(self.PREFIKS):
                nama = uid.split(".")[-1]
                k = keluar.setdefault(nama, KualitasTabel(tabel=nama))
                k.dibangun = status == "success"
                k.dilewati = status == "skipped"
                k.ada_di_run = True
                k.waktu_build = selesai

            elif uid.startswith("test."):
                nama_tes = uid.split(".")[-1]
                for tabel in self._tabel_yang_diuji(uid):
                    k = keluar.setdefault(tabel, KualitasTabel(tabel=tabel))
                    if status == "pass":
                        k.tes_lulus += 1
                    elif status == "warn":
                        k.tes_peringatan += 1
                    elif status == "skipped":
                        # Not run, not failed. Conflating the two was the bug.
                        k.tes_dilewati += 1
                    else:
                        k.tes_gagal += 1
                    k.daftar_tes.append(nama_tes)

        return keluar

    def untuk_tabel(self, nama: str) -> KualitasTabel:
        return self.per_tabel().get(nama, KualitasTabel(tabel=nama))

    def untuk_metrik(self, nama_metrik: str) -> list[KualitasTabel]:
        """Status kualitas seluruh tabel yang dibaca sebuah metrik."""
        from backend.governance.lineage import get_lineage

        semua = self.per_tabel()
        return [semua.get(t, KualitasTabel(tabel=t))
                for t in get_lineage().tabel_dari_metrik(nama_metrik)]

    def ringkasan(self) -> RingkasanKualitas:
        per_tabel = self.per_tabel()
        hasil = self.results.get("results", [])

        model_sukses = sum(1 for h in hasil
                           if h["unique_id"].startswith(self.PREFIKS)
                           and h["status"] == "success")
        model_gagal = sum(1 for h in hasil
                          if h["unique_id"].startswith(self.PREFIKS)
                          and h["status"] not in ("success", "skipped"))
        tes_lulus = sum(1 for h in hasil
                        if h["unique_id"].startswith("test.") and h["status"] == "pass")
        tes_gagal = sum(1 for h in hasil
                        if h["unique_id"].startswith("test.")
                        and h["status"] not in ("pass", "skipped"))

        tanpa_tes = sorted(
            n for n, k in per_tabel.items()
            if k.dibangun and k.total_tes == 0
        )
        dilewati = sorted(n for n, k in per_tabel.items()
                          if k.dilewati or not k.ada_di_run)

        return RingkasanKualitas(
            tabel_dilewati=dilewati,
            waktu_build=self.results.get("metadata", {}).get("generated_at"),
            model_sukses=model_sukses,
            model_gagal=model_gagal,
            tes_lulus=tes_lulus,
            tes_gagal=tes_gagal,
            tabel_tanpa_tes=tanpa_tes,
        )

    def tabel_bermasalah(self) -> list[KualitasTabel]:
        """Only genuine failures — skipped tables are not problems."""
        return sorted(
            (k for k in self.per_tabel().values() if k.tes_gagal),
            key=lambda k: (-k.tes_gagal, k.tabel),
        )


_quality: DataQuality | None = None


def get_quality() -> DataQuality:
    global _quality
    if _quality is None:
        _quality = DataQuality()
    return _quality
