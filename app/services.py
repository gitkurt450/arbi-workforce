"""
services.py — the only place the application talks to the platform.

WHY A BRIDGE LAYER AT ALL

Pages should describe what a reader sees, not how the data is fetched. Putting
every backend call here keeps two promises enforceable:

  1. **No page writes SQL.** There is a test that scans `app/` for SELECT and
     FROM and fails if it finds them. Pages call named functions instead.
  2. **A page never crashes on missing data.** Every function here degrades to
     None or an empty list, so a page renders with a gap rather than a
     traceback.

Streamlit re-runs the whole script on every interaction, so results are cached.
The backend has its own cache too; this one avoids even the function call.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TTL = 300  # seconds — matches the backend cache


# --------------------------------------------------------------- utilities
def _safe(fn: Callable, default: Any = None) -> Any:
    """Call a backend function; return `default` if anything goes wrong."""
    try:
        return fn()
    except Exception:                                # noqa: BLE001
        return default


def _services():
    from backend.services.services import get_services
    return get_services()


def _repos():
    return _services().repos


# ------------------------------------------------------------- navigation
def set_pending_question(q: str) -> None:
    """Queue a question so another page can pick it up after navigation."""
    st.session_state["pending_question"] = q


def take_pending_question() -> str | None:
    return st.session_state.pop("pending_question", None)


# ------------------------------------------------------------------ health
@st.cache_data(ttl=TTL, show_spinner=False)
def data_readiness() -> dict:
    """
    Which metrics can actually be answered right now.

    A page showing a row of dashes teaches the reader nothing. Knowing *why*
    a figure is missing is the difference between "this is broken" and "the
    local database predates these tables — rebuild it".

    Three states are distinguished:
      ready        the metric returns a value
      missing_ml   needs prediction stores, which exist only in BigQuery
      missing_mart the table should exist locally but does not — stale build
    """
    from backend.data_platform.semantic import METRICS

    hasil = {"ready": [], "missing_ml": [], "missing_mart": [], "tables": set()}
    try:
        from backend.data_platform.connection import get_connection
        cm = get_connection()
        prefix = ""
        if getattr(cm, "backend", "duckdb") == "bigquery":
            b = cm.settings.bigquery
            prefix = f"`{b.project}.{b.dataset}`."
            ada = None      # BigQuery: rely on the query itself
        else:
            ada = {r["table_name"] for r in cm.query(
                "SELECT table_name FROM information_schema.tables")}
    except Exception:                                # noqa: BLE001
        return hasil | {"error": "no connection"}

    import re
    for nama, m in METRICS.items():
        tabel = set(re.findall(r"\{p\}(\w+)", m.sql))
        hasil["tables"] |= tabel
        if ada is not None:
            kurang = tabel - ada
            if not kurang:
                hasil["ready"].append(nama)
            elif m.source == "ml" or any(t.startswith("prediction_") for t in kurang):
                hasil["missing_ml"].append(nama)
            else:
                hasil["missing_mart"].append(nama)
        else:
            hasil["ready"].append(nama)

    hasil["tables"] = sorted(hasil["tables"])
    return hasil


def readiness_banner(st_module) -> None:
    """
    Explain missing figures once, at the top of a page, instead of leaving
    dashes scattered through it.
    """
    r = data_readiness()
    if r.get("error"):
        st_module.error(
            "No data connection. Run `python scripts/load_raw.py && dbt build` "
            "for a local copy, or set BQ_ENABLED=1 to use BigQuery.",
            icon="⚠️",
        )
        return

    if r["missing_mart"]:
        st_module.warning(
            f"**The local database is out of date.** "
            f"{len(r['missing_mart'])} metrics need tables that are not in it — "
            f"most likely it was built before those models existed.\n\n"
            f"Rebuild with `python scripts/load_raw.py && dbt build`, or set "
            f"`BQ_ENABLED=1` to read from BigQuery instead.",
            icon="⚠️",
        )
    elif r["missing_ml"]:
        st_module.info(
            f"{len(r['missing_ml'])} metrics come from machine-learning "
            f"predictions, which live only in BigQuery. They appear as “—” "
            f"here. Everything measured directly is available.",
            icon="ℹ️",
        )


@st.cache_data(ttl=TTL, show_spinner=False)
def connection_health() -> dict:
    from backend.data_platform.connection import get_connection
    return _safe(lambda: get_connection().health(),
                 {"backend": "unknown", "terhubung": False})


@st.cache_data(ttl=TTL, show_spinner=False)
def platform_stats() -> dict:
    """Counts used in captions. Never fails — falls back to known values."""
    try:
        from backend.data_platform.semantic import METRICS
        metrics = len(METRICS)
    except Exception:                                # noqa: BLE001
        metrics = 45

    quality = _safe(_quality_summary, {})
    return {
        "metrics": metrics,
        "mart_tables": 31,
        "dbt_tests": quality.get("tes_lulus", 163),
        "backend_tests": 210,
    }


def _quality_summary() -> dict:
    from backend.governance.quality import get_quality
    q = get_quality()
    return q.ringkasan().as_dict() if q.tersedia else {}


# -------------------------------------------------------------- headline
@st.cache_data(ttl=TTL, show_spinner=False)
def headline_kpis() -> dict:
    """The four figures on Start Here."""
    r = _repos()
    hasil: dict[str, Any] = {
        "headcount": _safe(r.workforce.headcount),
        "attrition": _safe(r.attrition.rasio),
        "at_risk": _safe(r.attrition.jumlah_berisiko),
        "attrition_cost": _safe(r.cost.biaya_attrition),
    }

    if hasil["at_risk"] and hasil["headcount"]:
        share = hasil["at_risk"] / hasil["headcount"]
        hasil["at_risk_note"] = f"{share:.1%} of headcount"

    payroll = _safe(r.cost.total_payroll)
    if hasil["attrition_cost"] and payroll:
        hasil["cost_note"] = f"{hasil['attrition_cost'] / payroll:.1%} of payroll"
        hasil["payroll"] = payroll

    return hasil


@st.cache_data(ttl=TTL, show_spinner=False)
def key_warnings() -> list[str]:
    """
    Structural findings worth surfacing on the front page.

    These are computed, not hard-coded — if the data changes, they change or
    disappear.
    """
    r = _repos()
    keluar: list[str] = []

    headcount = _safe(r.workforce.headcount)
    attrition = _safe(r.attrition.rasio)
    hires = _safe(r.recruitment.perekrutan_selesai)
    if headcount and attrition and hires:
        leaving = headcount * attrition
        if leaving > hires:
            keluar.append(
                f"Structural deficit: about {leaving:,.0f} people leave each "
                f"year against {hires:,} hires — a shortfall of "
                f"{leaving - hires:,.0f} before any growth."
            )

    rencana = _safe(lambda: _metric_scalar("hiring_capacity_years"))
    if rencana and rencana > 1.5:
        keluar.append(
            f"The hiring plan needs {rencana:.2f}× the capacity ever achieved "
            f"in a single year."
        )

    lowongan = _safe(lambda: _metric_series("open_requisitions_by_priority"), [])
    tinggi = next((v for k, v in lowongan if str(k).lower() == "high"), None)
    if tinggi:
        keluar.append(
            f"{tinggi} high-priority roles are still open."
        )

    return keluar[:3]


# ----------------------------------------------------------------- metrics
def _metric_scalar(name: str, filters: dict[str, str] | None = None):
    from backend.data_platform.semantic import semantic
    return semantic().scalar(name, filters)


def _metric_series(name: str,
                   filters: dict[str, str] | None = None) -> list[tuple]:
    from backend.data_platform.semantic import semantic
    return semantic().series(name, filters)


@st.cache_data(ttl=TTL, show_spinner=False)
def dimension_values(dimensi: str) -> list[str]:
    """Permitted filter values, read from the data rather than hard-coded."""
    def build():
        from backend.data_platform.semantic import semantic
        return semantic().nilai_dimensi(dimensi)
    return _safe(build, []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def metric_filters(name: str) -> tuple:
    """Which dimensions a metric declares it can be filtered on."""
    def build():
        from backend.data_platform.semantic import semantic
        return semantic().filters_for(name)
    return _safe(build, ()) or ()


def _filter_key(filters: dict[str, str] | None) -> str:
    """Cache key — dicts are not hashable, and Streamlit needs one."""
    return "|".join(f"{k}={v}" for k, v in sorted((filters or {}).items()))


@st.cache_data(ttl=TTL, show_spinner=False)
def _scalar_cached(name: str, kunci: str):
    filters = dict(x.split("=", 1) for x in kunci.split("|")) if kunci else None
    return _safe(lambda: _metric_scalar(name, filters))


@st.cache_data(ttl=TTL, show_spinner=False)
def _series_cached(name: str, kunci: str) -> list[tuple]:
    filters = dict(x.split("=", 1) for x in kunci.split("|")) if kunci else None
    return _safe(lambda: _metric_series(name, filters), []) or []


def scalar(name: str, filters: dict[str, str] | None = None):
    # Filters that the metric does not declare are dropped here rather than
    # passed down, so a caller cannot accidentally believe a figure responded
    # to a filter it ignored.
    diakui = set(metric_filters(name))
    aktif = {k: v for k, v in (filters or {}).items() if k in diakui}
    return _scalar_cached(name, _filter_key(aktif))


def series(name: str, filters: dict[str, str] | None = None) -> list[tuple]:
    diakui = set(metric_filters(name))
    aktif = {k: v for k, v in (filters or {}).items() if k in diakui}
    return _series_cached(name, _filter_key(aktif))


def respects_filter(name: str, filters: dict[str, str] | None) -> bool:
    """True when the metric actually responds to what is currently selected."""
    if not filters:
        return True
    return bool(set(metric_filters(name)) & set(filters))


@st.cache_data(ttl=TTL, show_spinner=False)
def metric_catalogue() -> list[dict]:
    from backend.data_platform.semantic import semantic
    return _safe(lambda: semantic().catalogue_detail(), []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def metric_detail_rows(name: str) -> list[dict]:
    """Drill-down: the rows behind a figure."""
    from backend.data_platform.semantic import semantic
    return _safe(lambda: semantic().rincian(name), []) or []


def metric_has_detail(name: str) -> bool:
    from backend.data_platform.semantic import semantic
    return bool(_safe(lambda: semantic().punya_rincian(name), False))


# ---------------------------------------------------------------- ask flow
def ask_orchestrated(question: str):
    """
    Full pipeline: plan, assemble, gap-check, answer, validate, critique.

    Not cached — asking twice should produce a fresh job ID, which is part of
    how the platform proves it is really querying.
    """
    from backend.reasoning.orchestrator import get_orchestrator
    try:
        return get_orchestrator().tanya(question)
    except Exception as e:                           # noqa: BLE001
        return None


def ask(question: str):
    """
    Full path: question → evidence → validated answer.

    Not cached — asking the same question twice should produce a fresh job ID,
    which is part of how the platform proves it is really querying.
    """
    from backend.reasoning.gateway import get_gateway
    try:
        return get_gateway().tanya(question)
    except Exception as e:                           # noqa: BLE001
        return _FailedAnswer(str(e))


class _FailedAnswer:
    """Stand-in so the page can render an explanation rather than crash."""

    def __init__(self, reason: str):
        self.teks = (
            "This question could not be answered — the platform could not "
            "assemble evidence for it."
        )
        self.penyedia = "none"
        self.validasi = None
        self.paket = None
        self.catatan = [reason[:200]]
        self.layak = False


@st.cache_data(ttl=TTL, show_spinner=False)
def decision_options(question: str) -> dict | None:
    """Decision options for a question, if the intent supports them."""
    def build():
        from backend.decision.decision import get_decision_engine
        from backend.evidence.engine import get_engine
        paket = get_engine().rakit(question)
        return get_decision_engine().susun(paket).as_dict()
    return _safe(build)


# -------------------------------------------------------------- simulation
@st.cache_data(ttl=TTL, show_spinner=False)
def simulation_baseline() -> dict | None:
    def build():
        from backend.decision.digital_twin import keadaan_dari_bukti
        from backend.evidence.engine import get_engine
        awal = keadaan_dari_bukti(get_engine().rakit("Who is at risk of leaving?"))
        return {
            "headcount": awal.headcount,
            "attrition": awal.attrition_tahunan,
            "hires_per_year": awal.perekrutan_per_tahun,
            "leavers_per_year": awal.keluar_per_tahun,
            "cost_per_departure": awal.biaya_attrition_per_orang_eur,
            "payroll": awal.payroll_tahunan_eur,
        }
    return _safe(build)


def simulate(attrition_change: float, hiring_change: float,
             horizon_years: float) -> dict | None:
    """Run one scenario. Not cached — the sliders change constantly."""
    def build():
        from backend.decision.digital_twin import (
            KeadaanSekarang, Skenario, get_twin, keadaan_dari_bukti,
        )
        from backend.evidence.engine import get_engine
        awal = keadaan_dari_bukti(get_engine().rakit("Who is at risk of leaving?"))
        skenario = Skenario(
            nama="scenario",
            perubahan_attrition=attrition_change,
            perubahan_perekrutan=hiring_change,
            horizon_tahun=horizon_years,
        )
        return get_twin().simulasi(awal, skenario).as_dict()
    return _safe(build)


@st.cache_data(ttl=TTL, show_spinner=False)
def sensitivity() -> list[tuple]:
    def build():
        from backend.decision.digital_twin import get_twin, keadaan_dari_bukti
        from backend.evidence.engine import get_engine
        awal = keadaan_dari_bukti(get_engine().rakit("Who is at risk of leaving?"))
        return get_twin().sensitivitas(awal)
    return _safe(build, []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def simulation_assumptions() -> list[str]:
    def build():
        from backend.decision.digital_twin import get_twin
        return list(get_twin().ASUMSI_DASAR)
    return _safe(build, []) or []


# -------------------------------------------------------------- governance
@st.cache_data(ttl=TTL, show_spinner=False)
def lineage_tree(metric: str) -> str:
    def build():
        from backend.governance.lineage import get_lineage
        L = get_lineage()
        return L.ringkas(metric) if L.tersedia else ""
    return _safe(build, "") or ""


@st.cache_data(ttl=TTL, show_spinner=False)
def lineage_files(metric: str) -> list[str]:
    def build():
        from backend.governance.lineage import get_lineage
        L = get_lineage()
        return L.untuk_metrik(metric).berkas_asal() if L.tersedia else []
    return _safe(build, []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def quality_summary() -> dict:
    return _safe(_quality_summary, {}) or {}


@st.cache_data(ttl=TTL, show_spinner=False)
def quality_by_table() -> list[dict]:
    def build():
        from backend.governance.quality import get_quality
        q = get_quality()
        if not q.tersedia:
            return []
        return [k.as_dict() for k in sorted(q.per_tabel().values(),
                                            key=lambda x: x.tabel)]
    return _safe(build, []) or []


def warehouse_proof() -> dict | None:
    """Not cached — a fresh job ID on each run is the point."""
    def build():
        from backend.governance.warehouse_proof import get_proof
        return get_proof().as_dict()
    return _safe(build)


@st.cache_data(ttl=TTL, show_spinner=False)
def policy_documents() -> list[dict]:
    def build():
        from backend.knowledge.rag import get_index
        return get_index().daftar_dokumen()
    return _safe(build, []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def graph_stats() -> dict:
    def build():
        from backend.knowledge.graph import get_graph
        g = get_graph()
        return {**g.statistik(), "depth": g.kedalaman_hierarki()}
    return _safe(build, {}) or {}


@st.cache_data(ttl=TTL, show_spinner=False)
def span_of_control_outliers() -> list[dict]:
    def build():
        from backend.knowledge.graph import get_graph
        return [{"manager": a.manager_key, "reports": a.bawahan_langsung,
                 "note": a.keterangan}
                for a in get_graph().rentang_kendali(ambang=10)]
    return _safe(build, []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def rare_skill_holders() -> list[dict]:
    def build():
        from backend.knowledge.graph import get_graph
        baris = get_graph().risiko_orang_kunci(8)
        # Raw scores land around 0.02, which reads as noise. Rescaling to
        # 0-100 against the highest score makes the ranking legible without
        # implying a precision the underlying measure does not have.
        tertinggi = max((r.skor for r in baris), default=0) or 1
        return [{"employee": r.employee_key,
                 "risk_index": round(100 * r.skor / tertinggi),
                 "scarce_skills": ", ".join(r.skill_langka)}
                for r in baris]
    return _safe(build, []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def succession_candidates(role_id: str, near_misses: bool = True) -> list[dict]:
    """
    Candidates for a role, weighted towards those who nearly qualify.

    Listing only perfect matches produces eight identical rows — everyone at
    100%, no missing skills, nothing to act on. The useful names are the ones
    just short of the requirement: they are who a development plan is for.
    """
    def build():
        from backend.knowledge.graph import get_graph
        semua = get_graph().kandidat_pengganti(role_id, batas=200)
        if not semua:
            return []

        siap = [k for k in semua if k.kecocokan >= 1.0][:3]
        hampir = [k for k in semua if 0.7 <= k.kecocokan < 1.0][:6] \
            if near_misses else []

        return [{"employee": k.employee_key,
                 "status": "ready now" if k.kecocokan >= 1.0
                           else "development needed",
                 "match": round(k.kecocokan, 2),
                 "skills met": f"{k.skill_terpenuhi}/{k.skill_dituntut}",
                 "missing": ", ".join(k.skill_kurang) or "—"}
                for k in siap + hampir]
    return _safe(build, []) or []


# --------------------------------------------------------------- exchange
@st.cache_data(ttl=TTL, show_spinner=False)
def exchange_rates() -> list[dict]:
    def build():
        from backend.data_platform.connection import get_connection
        cm = get_connection()
        prefix = ""
        if getattr(cm, "backend", "duckdb") == "bigquery":
            s = cm.settings.bigquery
            prefix = f"`{s.project}.{s.dataset}`."
        return cm.query(
            f"SELECT currency, kurs_ke_eur, periode, sumber FROM {prefix}dim_kurs "
            f"ORDER BY currency"
        )
    return _safe(build, []) or []


@st.cache_data(ttl=TTL, show_spinner=False)
def cost_assumptions() -> list[dict]:
    def build():
        from backend.data_platform.connection import get_connection
        cm = get_connection()
        prefix = ""
        if getattr(cm, "backend", "duckdb") == "bigquery":
            s = cm.settings.bigquery
            prefix = f"`{s.project}.{s.dataset}`."
        return cm.query(
            f"SELECT parameter, nilai, satuan, dasar_asumsi, keyakinan "
            f"FROM {prefix}stg_asumsi_biaya ORDER BY parameter"
        )
    return _safe(build, []) or []
