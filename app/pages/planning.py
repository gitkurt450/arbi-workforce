"""
planning.py — supply, demand, and whether the two can meet.

Most workforce dashboards only show supply: how many people there are. The
demand side — how many the plan calls for — is what turns a headcount report
into a planning tool.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.filters import render_page_header

from app.components import charts
from app.components.kpi import KPI, render_row
from app.components.technical import footnote, panel, query_proof
from app.services import scalar, series

render_page_header(
    st, "Strategic Workforce Planning",
    "What the plan requires, against what the organisation has ever been able to deliver.",
    ['demand vs capacity'],
)
kebutuhan = scalar("hiring_need_total")
kapasitas_tahun = scalar("hiring_capacity_years")
hires = scalar("completed_hires")

render_row(st, [
    KPI("Hiring need, next year", kebutuhan, fmt="int",
        note="new roles + replacements"),
    KPI("Historical capacity", hires, fmt="int", metric="completed_hires",
        note="hires completed"),
    KPI("Capacity required", kapasitas_tahun, fmt="float",
        note="× a normal year"),
])

if kapasitas_tahun and kapasitas_tahun > 1.5:
    st.error(
        f"The plan calls for **{kapasitas_tahun:.2f}× the hiring capacity ever "
        f"achieved in a single year**. Adding headcount targets without "
        f"addressing recruitment throughput lengthens the queue rather than "
        f"filling it.",
        icon="⚠️",
    )

footnote(st, "hiring_need_total", "hiring_capacity_years", "completed_hires")
panel(st, "hiring_need_total", "hiring_capacity_years",
      judul="How the capacity figure is derived", rincian=False)
query_proof(st)

st.markdown("---")

# ------------------------------------------------------------ hiring plan
rencana = series("hiring_plan_by_year")
if rencana:
    st.markdown("#### Hiring requirement by year")
    fig = charts.line_trend(rencana, title="Total hires needed")
    if fig:
        st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "New positions plus expected replacements. The plan figure counts "
        "*additional* roles, not total headcount for each role — reading it "
        "the other way round produces nonsense."
    )

panel(st, "hiring_plan_by_year", judul="Hiring plan metric", rincian=False)

# ------------------------------------------------------- future readiness
kesiapan = series("future_skill_readiness")
if kesiapan:
    st.markdown("#### Readiness for the skills the plan requires")
    fig = charts.bar_horizontal(kesiapan[:12],
                                title="Share already at the required level")
    if fig:
        st.plotly_chart(fig, use_container_width=True)

    terendah = kesiapan[0] if kesiapan else None
    if terendah and terendah[1] is not None and terendah[1] < 0.2:
        st.warning(
            f"**{terendah[0]}** sits at {terendah[1]:.1%} readiness. Closing a "
            f"gap that wide through training alone takes years — which is the "
            f"case for deciding early whether to build or buy.",
            icon="⚠️",
        )

panel(st, "future_skill_readiness", judul="Readiness metric", rincian=False)

# --------------------------------------------------------- build vs buy
arahan = series("build_vs_buy_guidance")
if arahan:
    st.markdown("#### Build or buy")
    df = pd.DataFrame([{"Skill": s, "Guidance": g} for s, g in arahan])
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption(
        "Guidance compares the internal gap against how many capable "
        "candidates exist externally. Thresholds come from the distribution "
        "of that ratio, not from a round number — an earlier version used a "
        "fixed cut-off of 50 candidates and put every skill in one bucket."
    )
    st.download_button("Download CSV", df.to_csv(index=False).encode(),
                       file_name="build_vs_buy.csv", mime="text/csv")

panel(st, "build_vs_buy_guidance", judul="Build-vs-buy metric", rincian=False)

# ------------------------------------------------------ internal mobility
mobilitas = series("internal_mobility_by_year")
if mobilitas:
    st.markdown("#### Internal mobility")
    fig = charts.line_trend(mobilitas, title="Promotions per year", recent=6)
    if fig:
        st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "Last six years only. Career records reach back two decades, but "
        "movement that old says nothing about the organisation today.\n\n"
        "Internal movement is the cheapest way to fill a role, and a signal "
        "for retention — organisations without visible progression tend to "
        "lose their strongest people."
    )
