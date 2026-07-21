"""
technical.py — what the Technical view adds.

THE PROBLEM THIS SOLVES

A toggle that promises a different view and then changes almost nothing is
worse than no toggle: it tells the visitor the platform has depth, then fails
to show any. The switch existed on every page but only two pages did anything
with it.

WHAT DISTINGUISHES THE TWO VIEWS

Not different numbers — that would be two versions of the truth. The same
figures, with the machinery behind them exposed:

    HR Leader    the figure, and what it means for the workforce
    Technical    the figure, the metric that produced it, the SQL, the
                 lineage back to source, the tests guarding it, and proof
                 that the query actually ran

Everything here is read from definitions the platform already holds. Nothing
is written twice, so the technical view cannot drift away from what the
application actually does.
"""
from __future__ import annotations

from typing import Any

from app.config.settings import is_technical


# --------------------------------------------------------------- utilities
def _metric(nama: str):
    try:
        from backend.data_platform.semantic import METRICS
        return METRICS.get(nama)
    except Exception:                                # noqa: BLE001
        return None


def _sql(nama: str) -> str:
    """Metric SQL as the semantic layer defines it — not written here."""
    m = _metric(nama)
    if m is None:
        return ""
    return m.sql.replace("{p}", "")


LAYER_LABEL = {
    "mart": "measured",
    "ml": "model prediction",
    "graph": "org relationships",
    "turunan": "derived",
}


# ------------------------------------------------------------- small notes
def footnote(st, *metrik: str) -> None:
    """
    A one-line note naming the metrics behind a figure.

    Small, always at the foot of the block it describes, and only in the
    Technical view — in HR Leader it would be noise.
    """
    if not is_technical(st) or not metrik:
        return
    bagian = []
    for nama in metrik:
        m = _metric(nama)
        if m is None:
            bagian.append(f"`{nama}`")
        else:
            bagian.append(f"`{nama}` ({m.grain}, {m.additivity})")
    st.caption("Metrics · " + " · ".join(bagian))


def panel(st, *metrik: str, judul: str = "How this is calculated",
          rincian: bool = True) -> None:
    """
    The full technical breakdown for one or more metrics.

    Four things a reviewer would otherwise have to take on trust: the SQL, the
    lineage to source files, the tests guarding those tables, and the rows
    behind the number.
    """
    if not is_technical(st) or not metrik:
        return

    from app.services import (
        lineage_files,
        lineage_tree,
        metric_detail_rows,
        metric_has_detail,
        quality_by_table,
    )

    with st.expander(judul):
        kualitas = {t["tabel"]: t for t in quality_by_table()}

        for i, nama in enumerate(metrik):
            m = _metric(nama)
            if i:
                st.markdown("---")

            st.markdown(f"**`{nama}`**")
            if m is not None:
                st.caption(m.description)
                kolom = st.columns(3)
                kolom[0].caption(f"**Grain**\n\n{m.grain}")
                kolom[1].caption(f"**Additivity**\n\n{m.additivity}")
                kolom[2].caption(
                    f"**Source**\n\n{LAYER_LABEL.get(m.source, m.source)}")
                if m.catatan:
                    st.warning(m.catatan, icon="⚠️")

            sql = _sql(nama)
            if sql:
                st.caption("SQL — as defined in the semantic layer, not here")
                st.code(sql, language="sql")

            pohon = lineage_tree(nama)
            if pohon:
                st.caption("Lineage")
                st.code(pohon, language="text")
                berkas = lineage_files(nama)
                if berkas:
                    st.caption("Source files · " + " · ".join(f"`{b}`" for b in berkas))
                if any("seed" in b for b in berkas):
                    st.info(
                        "This metric depends on a seed — a value set by hand "
                        "rather than measured.", icon="ℹ️")

            # tests guarding the tables this metric reads
            tabel = _tabel_dari(nama)
            if tabel:
                baris = [kualitas[t] for t in tabel if t in kualitas]
                if baris:
                    ringkas = " · ".join(
                        f"`{b['tabel']}` {b['status']}" for b in baris)
                    st.caption("Data quality · " + ringkas)

            if rincian and metric_has_detail(nama):
                data = metric_detail_rows(nama)
                st.caption(f"Underlying rows · {len(data):,}")
                if data:
                    import pandas as pd
                    st.dataframe(pd.DataFrame(data).head(25),
                                 use_container_width=True, hide_index=True)


def _tabel_dari(nama: str) -> list[str]:
    import re
    m = _metric(nama)
    return sorted(set(re.findall(r"\{p\}(\w+)", m.sql))) if m else []


# ----------------------------------------------------------- query proof
def query_proof(st) -> None:
    """
    Metadata for the query that just ran.

    On BigQuery this is a job ID, bytes scanned and server-side duration —
    values that cannot exist unless a query really executed. Locally it says
    so rather than implying otherwise.
    """
    if not is_technical(st):
        return

    try:
        from backend.data_platform.connection import get_connection
        cm = get_connection()
        terakhir = cm.last_query
    except Exception:                                # noqa: BLE001
        return

    if terakhir is None:
        return

    d = terakhir.as_dict()
    if terakhir.is_warehouse_query:
        st.caption(
            f"Last query · job `{d['job_id']}` · {d['bytes_processed']:,} bytes "
            f"· {d['duration_ms']:.0f} ms · cache {d['cache_hit']}"
        )
    else:
        st.caption(
            f"Last query · {d['backend']} (local) · {d['rows']:,} rows · "
            f"{d['duration_ms']:.0f} ms · no job ID exists locally"
        )


def formula(st, judul: str, baris: list[str], catatan: str = "") -> None:
    """
    Show the arithmetic behind a derived figure.

    Used where a number is computed in Python rather than SQL — a simulation
    result, a conversion — and the reader would otherwise have to trust it.
    """
    if not is_technical(st):
        return
    with st.expander(judul):
        st.code("\n".join(baris), language="text")
        if catatan:
            st.caption(catatan)


def raw(st, judul: str, data: Any) -> None:
    """The underlying object, for anyone who wants to check the rendering."""
    if not is_technical(st):
        return
    with st.expander(judul):
        st.json(data, expanded=False)
