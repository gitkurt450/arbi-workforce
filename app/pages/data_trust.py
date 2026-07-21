"""
data_trust.py — where the numbers come from, and whether to believe them.

The page exists so that scepticism has somewhere to go. Everything shown here
is generated from the pipeline's own metadata, so it cannot drift away from
what the code actually does.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.filters import render_page_header

from app.components.glossary import tooltip
from app.components.kpi import KPI, render_row
from app.components.technical import raw
from app.config.settings import is_technical
from app.services import (
    connection_health,
    graph_stats,
    lineage_files,
    lineage_tree,
    metric_catalogue,
    metric_detail_rows,
    metric_has_detail,
    quality_by_table,
    policy_documents,
    quality_summary,
    warehouse_proof,
)

render_page_header(
    st, "Data Trust",
    "Where every number comes from, which checks run against it, and whether the warehouse is real.",
    ['174 automated checks'],
)
tabs = st.tabs(["Warehouse", "Metric catalogue", "Lineage", "Data quality"])

# ============================================================= WAREHOUSE
with tabs[0]:
    st.markdown("#### Is this really querying a data warehouse?")
    st.caption(
        "A reasonable question, and one a screenshot cannot answer. Below is "
        "BigQuery describing itself — storage it holds, jobs it ran — plus a "
        "query executed just now."
    )

    if st.button("Run the check", type="primary"):
        st.session_state["proof"] = warehouse_proof()

    bukti = st.session_state.get("proof")
    if bukti is None:
        health = connection_health()
        st.info(
            f"Currently connected to **{health.get('backend', 'unknown')}**. "
            f"Press the button to ask it to describe itself.",
            icon="🔌",
        )
    elif not bukti.get("is_warehouse"):
        st.warning(
            "Running against local DuckDB. There is no warehouse execution to "
            "report — and none is claimed. Job IDs, slot time and storage "
            "metadata do not exist here.",
            icon="ℹ️",
        )
        for n in bukti.get("notes", []):
            st.caption(f"- {n}")
    else:
        lq = bukti.get("live_query") or {}
        st.success(
            f"BigQuery · {bukti['project']}.{bukti['dataset']} · "
            f"{bukti['location']}", icon="✅")

        render_row(st, [
            KPI("Job ID", (lq.get("job_id") or "—")[:20], fmt="auto"),
            KPI("Bytes scanned", lq.get("bytes_processed"), fmt="int"),
            KPI("Duration", lq.get("duration_ms"), fmt="int", note="ms"),
            KPI("Cache hit", str(lq.get("cache_hit")), fmt="auto"),
        ])
        st.caption(
            "Run this again — the job ID changes every time. A static file "
            "cannot do that."
        )

        if bukti.get("tables"):
            st.markdown("###### Physical storage, reported by BigQuery")
            st.dataframe(pd.DataFrame([{
                "Table": t["table"], "Rows": t["rows"], "MB": t["mb"],
                "Created": t["last_modified"],
            } for t in bukti["tables"]]), use_container_width=True, hide_index=True)
            st.caption(
                f"{bukti['total_rows']:,} rows · {bukti['total_mb']:,.1f} MB. "
                "These are storage figures, not the result of counting rows "
                "ourselves."
            )

        if bukti.get("jobs"):
            st.markdown("###### Recent jobs, from BigQuery's own log")
            st.dataframe(pd.DataFrame(bukti["jobs"]),
                         use_container_width=True, hide_index=True)

        for n in bukti.get("notes", []):
            st.caption(f"- {n}")

        raw(st, "Raw proof object", bukti)

    with st.expander("How to verify this independently"):
        st.markdown("""
The queries behind this panel are plain `INFORMATION_SCHEMA` selects. They are
readable in `backend/governance/warehouse_proof.py` — nothing is hidden, so the
claim is not *trust this output* but *here is the query, run it*.

Three signals are hard to fake together:

1. **Job IDs** change on every execution and follow BigQuery's own format.
2. **Bytes scanned** scale with the storage sizes reported separately.
3. **Latency** is 300–2000 ms against BigQuery versus 1–50 ms on local DuckDB.

Running the same code locally reports honestly that no warehouse was used.
""")

# ====================================================== METRIC CATALOGUE
with tabs[1]:
    st.markdown("#### Every metric, and how it may be used")
    st.caption(
        "Metric definitions live in one place. The notes below travel with the "
        "number wherever it appears — including into the prompt the AI receives."
    )

    katalog = metric_catalogue()
    if not katalog:
        st.caption("Catalogue unavailable.")
    else:
        sumber = st.radio("Source", ["all", "mart", "ml"], horizontal=True,
                          help=tooltip("prediction-vs-rule"))
        tersaring = [m for m in katalog
                     if sumber == "all" or m["source"] == sumber]
        st.caption(f"{len(tersaring)} metrics")

        for m in tersaring:
            with st.expander(f"`{m['name']}` — {m['description'][:70]}"):
                st.write(m["description"])
                kolom = st.columns(3)
                kolom[0].caption(f"**Grain**\n\n{m['grain']}")
                kolom[1].caption(f"**Additivity**\n\n{m['additivity']}")
                kolom[2].caption(f"**Source**\n\n"
                                 f"{'measured' if m['source'] == 'mart' else 'prediction'}")
                if m.get("catatan"):
                    st.warning(m["catatan"], icon="⚠️")

# ============================================================== LINEAGE
with tabs[2]:
    st.markdown("#### Trace a number to its source file")
    st.caption(tooltip("lineage"))

    katalog = metric_catalogue()
    nama = [m["name"] for m in katalog] or ["voluntary_attrition"]
    pilihan = st.selectbox("Metric", nama,
                           index=nama.index("voluntary_attrition")
                           if "voluntary_attrition" in nama else 0)

    pohon = lineage_tree(pilihan)
    if pohon:
        st.code(pohon, language="text")
        berkas = lineage_files(pilihan)
        if berkas:
            st.caption("Source files: " + " · ".join(f"`{b}`" for b in berkas))
        if any("seed" in b or "seeds/" in b for b in berkas):
            st.info(
                "This metric depends on a seed file — a value set by hand, not "
                "measured. Worth knowing before quoting the number.",
                icon="ℹ️",
            )
    else:
        st.caption("Lineage unavailable — it is generated during `dbt build`.")

    if metric_has_detail(pilihan):
        st.markdown("###### The rows behind this number")
        baris = metric_detail_rows(pilihan)
        st.caption(f"{len(baris):,} rows")
        if baris:
            df = pd.DataFrame(baris)
            st.dataframe(df.head(100), use_container_width=True, hide_index=True)
            st.download_button("Download CSV", df.to_csv(index=False).encode(),
                               file_name=f"{pilihan}_detail.csv", mime="text/csv")

    dok = policy_documents()
    if dok:
        st.markdown("###### Policy documents", help=tooltip("policy-document"))
        st.warning(
            "These documents are **fictional** — written for this demo dataset. "
            "They describe no real organisation.", icon="📄")
        st.dataframe(pd.DataFrame([{
            "Document": d["title"], "Sections": d["sections"],
            "File": d["source_file"],
        } for d in dok]), use_container_width=True, hide_index=True)
        st.caption(
            "Retrieved with BM25 over section-level chunks — no embeddings, no "
            "vector store. See ADR 007 for why."
        )

    graf = graph_stats()
    if graf:
        st.markdown("###### Org relationships", help=tooltip("org-relationships"))
        st.caption(
            f"{graf.get('node', 0):,} entities · {graf.get('edge', 0):,} "
            f"relationships · hierarchy {graf.get('depth', '?')} levels deep"
        )

# ========================================================= DATA QUALITY
with tabs[3]:
    st.markdown("#### Automated checks")
    st.caption(tooltip("data-quality"))

    ringkas = quality_summary()
    if not ringkas:
        st.caption("Quality metadata unavailable — run `dbt build`.")
    else:
        render_row(st, [
            KPI("Checks passed", ringkas.get("tes_lulus"), fmt="int"),
            KPI("Checks failed", ringkas.get("tes_gagal"), fmt="int"),
            KPI("Models built", ringkas.get("model_sukses"), fmt="int"),
            KPI("Test coverage", ringkas.get("cakupan_tes"), fmt="pct",
                note="tables with at least one check"),
        ])

        if ringkas.get("sehat"):
            st.success("Last build passed every check.", icon="✅")
        else:
            st.error("The last build had failures.", icon="⚠️")

        if ringkas.get("build_parsial"):
            st.info(
                f"The last run covered only part of the project — "
                f"{len(ringkas['tabel_dilewati'])} tables were outside it and "
                f"appear as *not in last run*. That is not a failure; it means "
                f"nothing current is known about them.\n\n"
                f"Run `dbt build` without `--select` for a complete picture.",
                icon="ℹ️",
            )

        umur = ringkas.get("umur_jam")
        if umur is not None:
            st.caption(f"Last built {umur:.1f} hours ago "
                       f"({ringkas.get('waktu_build', '')[:19]})")

        tanpa = ringkas.get("tabel_tanpa_tes", [])
        if tanpa:
            with st.expander(f"{len(tanpa)} tables have no checks"):
                st.caption(
                    "Coverage is not complete, and pretending otherwise would "
                    "undermine the point of this page. Mostly staging and "
                    "intermediate models."
                )
                st.write(", ".join(f"`{t}`" for t in tanpa))

    if ringkas:
        raw(st, "Raw quality summary", ringkas)

    per_tabel = quality_by_table()
    if per_tabel:
        with st.expander("Every table"):
            st.dataframe(pd.DataFrame([{
                "Table": t["tabel"], "Status": t["status"],
                "Passed": t["tes_lulus"], "Failed": t["tes_gagal"],
            } for t in per_tabel]), use_container_width=True, hide_index=True)
