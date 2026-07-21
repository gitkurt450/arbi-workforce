"""
scenario.py — move the assumptions, see what changes.

The distinction this page has to hold onto: it does not predict what an
intervention will achieve. It calculates what follows *if* an assumption holds.
Those are different claims, and only the second one is honest here.
"""
from __future__ import annotations

import streamlit as st

from app.components.filters import render_page_header

from app.components import charts
from app.components.kpi import KPI, render_row
from app.components.technical import formula, footnote, panel, raw
from app.services import (
    sensitivity,
    simulate,
    simulation_assumptions,
    simulation_baseline,
)

render_page_header(
    st, "Scenario Planning",
    "What follows if attrition or hiring changes. These are assumptions you set, not forecasts the platform is making.",
    ['deterministic', 'assumptions stated'],
)
dasar = simulation_baseline()
if not dasar:
    st.warning("Baseline data unavailable. Check Data Trust.", icon="⚠️")
    st.stop()

# ------------------------------------------------------------- baseline
st.markdown("#### Where things stand")
render_row(st, [
    KPI("Headcount", dasar["headcount"], fmt="int", metric="headcount"),
    KPI("Voluntary Attrition", dasar["attrition"], fmt="pct",
        metric="voluntary_attrition"),
    KPI("Leavers per year", dasar["leavers_per_year"], fmt="int"),
    KPI("Hires per year", dasar["hires_per_year"], fmt="int"),
])

selisih = dasar["hires_per_year"] - dasar["leavers_per_year"]
if selisih < 0:
    st.warning(
        f"Before any change, the organisation is short {abs(selisih):,.0f} "
        f"people a year — more leave than are hired.",
        icon="⚠️",
    )

footnote(st, "headcount", "voluntary_attrition", "completed_hires")
panel(st, "headcount", "voluntary_attrition", "attrition_cost_total",
      judul="Where the starting position comes from", rincian=False)

st.markdown("---")

# --------------------------------------------------------------- controls
st.markdown("#### Set your assumptions")

# Sliders work in PERCENTAGE POINTS, not fractions.
#
# They previously held fractions (0.02) with a format string that appended a
# per-cent sign — so 0.02 displayed as "+0.0%" while the simulation correctly
# used +2.0%. The control said one thing and the arithmetic did another, and
# only the arithmetic was right.
kolom = st.columns(3)
with kolom[0]:
    attrition_pp = st.slider(
        "Change in attrition", -4.0, 2.0, -2.0, 0.5,
        format="%+.1f pp",
        help="Percentage points. Negative means fewer people leave. "
             "Current rate is 13.1%, so -2.0 pp gives 11.1%.",
    )
with kolom[1]:
    hiring_pct = st.slider(
        "Change in hiring capacity", -20, 50, 0, 5,
        format="%+d%%",
        help="Relative change to hires completed per year. +50% on 316 hires "
             "means 474.",
    )
with kolom[2]:
    horizon = st.slider("Horizon (years)", 1.0, 3.0, 1.0, 0.5)

# Converted once, here, so the display and the calculation cannot disagree.
delta_attrition = attrition_pp / 100
delta_hiring = hiring_pct / 100

hasil = simulate(delta_attrition, delta_hiring, horizon)
if not hasil:
    st.error("Simulation failed. Check Data Trust.")
    st.stop()

# ---------------------------------------------------------------- result
st.markdown("#### What follows")

render_row(st, [
    KPI("Headcount", hasil["headcount_akhir"], fmt="int",
        delta=f"{hasil['selisih']:+,}"),
    KPI("Attrition", hasil["attrition_baru"], fmt="pct",
        delta=f"{delta_attrition:+.1%}" if delta_attrition else None),
    KPI("Departures prevented" if (hasil["keluar_dicegah"] or 0) >= 0
        else "Additional departures",
        abs(hasil["keluar_dicegah"] or 0), fmt="int"),
    KPI("Cost impact", hasil.get("penghematan_eur"), fmt="eur",
        note="saving" if (hasil.get("penghematan_eur") or 0) > 0 else "additional cost"),
])

if hasil.get("peringatan"):
    for w in hasil["peringatan"]:
        st.warning(w, icon="⚠️")

# The arithmetic is simple enough to check by hand, which is the point of
# keeping it deterministic. Showing it removes any need to take it on trust.
formula(
    st, "The arithmetic",
    [
        f"attrition_new     = {dasar['attrition']:.4f} + ({delta_attrition:+.4f})"
        f" = {hasil['attrition_baru']:.4f}",
        f"leavers           = {dasar['headcount']:,} × {hasil['attrition_baru']:.4f}"
        f" × {horizon} = {dasar['headcount'] * hasil['attrition_baru'] * horizon:,.0f}",
        f"hires             = {dasar['hires_per_year']:,} × {horizon}"
        f" × (1 + {delta_hiring:+.2f})"
        f" = {dasar['hires_per_year'] * horizon * (1 + delta_hiring):,.0f}",
        f"headcount_end     = {dasar['headcount']:,} − leavers + hires"
        f" = {hasil['headcount_akhir']:,.0f}",
        "",
        f"cost_per_departure = {dasar.get('cost_per_departure', 0):,.0f} EUR"
        "   (from seeds/asumsi_biaya.csv)",
        f"attrition_cost     = leavers × cost_per_departure"
        f" = {hasil.get('biaya_attrition_eur', 0):,.0f} EUR",
    ],
    "No random component. The same inputs always produce the same output, and "
    "a test asserts it.",
)

raw(st, "Simulation output", hasil)

# --------------------------------------------------------- sensitivity
sens = sensitivity()
if sens:
    st.markdown("#### How much does the assumption matter?")
    chart_data = [(f"{d:+.0%}", v) for d, v in sens]
    fig = charts.line_trend(chart_data, title="Headcount after one year")
    if fig:
        st.plotly_chart(fig, use_container_width=True)
    st.caption(
        "A range is more honest than a single number: it shows how much the "
        "conclusion depends on a guess that may not hold."
    )

# --------------------------------------------------------------- assumptions
st.markdown("#### Assumptions in force")
st.caption(
    "Stated in full because the arithmetic is certain and the assumptions are "
    "not. The uncertainty lives here, not in the calculation."
)
for a in hasil.get("asumsi", []) or simulation_assumptions():
    st.write(f"- {a}")

with st.expander("Why this simulation is deterministic"):
    st.markdown("""
Running the same inputs twice gives the same answer — there is no random
component, and a test enforces that.

That is deliberate. The uncertainty in this problem is not in the arithmetic;
it is in whether an intervention moves attrition at all. Adding statistical
noise on top of an unvalidated assumption would make the output *feel* more
rigorous without being more correct.

A formula you can check by hand is worth more here than a model you cannot.
""")
