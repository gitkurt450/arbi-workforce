"""
start_here.py — orientation in seconds.

A visitor arriving cold should learn three things before scrolling: what this
is, what it runs against, and what they can do here. Only then the numbers,
and only at the very bottom, who built it.
"""
from __future__ import annotations

import streamlit as st

from app.components.glossary import tooltip
from app.components.kpi import KPI, render_row
from app.components.profile import render_footer, render_header
from app.components.technical import footnote, panel, query_proof
from app.services import (
    readiness_banner,
    headline_kpis,
    key_warnings,
    platform_stats,
    set_pending_question,
)

render_header(st)

# ------------------------------------------------------------- three doors
st.markdown("#### What would you like to do?")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("##### Ask a question")
    st.caption('"Who is at risk of leaving?"')
    st.write("Get an answer with every figure traced to its source.")
    if st.button("Try this", key="go_ask", use_container_width=True):
        set_pending_question("Who is at risk of leaving?")
        st.switch_page("pages/ask.py")

with col2:
    st.markdown("##### Explore the data")
    st.caption("Attrition, pay, skills, hiring")
    st.write("Seven views across the workforce, with filters and downloads.")
    if st.button("Open", key="go_analytics", use_container_width=True):
        st.switch_page("pages/analytics.py")

with col3:
    st.markdown("##### Try a scenario")
    st.caption('"What if we cut attrition by 2 points?"')
    st.write("Move the assumptions and see what changes — including the cost.")
    if st.button("Open", key="go_scenario", use_container_width=True):
        st.switch_page("pages/scenario.py")

st.markdown("---")

# ------------------------------------------------------------------- KPIs
st.markdown("#### Helios Logistics today")

readiness_banner(st)

kpis = headline_kpis()
render_row(st, [
    KPI("Headcount", kpis.get("headcount"), fmt="int", metric="headcount"),
    KPI("Voluntary Attrition", kpis.get("attrition"), fmt="pct",
        metric="voluntary_attrition", help_term="non-additive"),
    KPI("At Risk", kpis.get("at_risk"), fmt="int", metric="high_risk_count",
        note=kpis.get("at_risk_note", ""), help_term="prediction-vs-rule"),
    KPI("Cost of Attrition", kpis.get("attrition_cost"), fmt="eur",
        metric="attrition_cost_total",
        note=kpis.get("cost_note", ""), help_term="assumption"),
])

footnote(st, "headcount", "voluntary_attrition", "high_risk_count",
         "attrition_cost_total")
panel(st, "headcount", "voluntary_attrition", "attrition_cost_total",
      judul="How these four figures are produced")
query_proof(st)

# --------------------------------------------------------------- warnings
peringatan = key_warnings()
if peringatan:
    st.markdown("#### Worth knowing")
    for w in peringatan:
        st.warning(w, icon="⚠️")

# ------------------------------------------------------------- how it works
with st.expander("New here? How this works in 60 seconds"):
    st.markdown(f"""
**Every number is traceable.** Ask a question and each figure in the answer
carries a citation. Click it and you see the metric it came from, the pipeline
step that produced it, and the raw rows underneath.

**AI answers are checked, not trusted.** The language model only ever sees a
package of verified facts. Any figure in its answer that is not in that package
is treated as invented, and the answer is rejected. *{tooltip('hallucination-check').splitlines()[0]}*

**Assumptions are visible.** Cost figures rest on stated assumptions — 
replacement cost, cost per hire — none of which are measured in the data. They
are written down where you can disagree with them.

**Nothing here is real.** {tooltip('synthetic-data').splitlines()[0]}
""")

stat = platform_stats()
st.caption(
    f"{stat['metrics']} governed metrics · {stat['mart_tables']} warehouse tables · "
    f"{stat['dbt_tests']} data quality checks · {stat['backend_tests']} automated tests"
)

render_footer(st)
