"""
cost.py — what the workforce costs, and what the plan will cost.

Every figure on this page depends on an assumption or an exchange rate. Both
are shown rather than buried, because a cost number whose basis is invisible
cannot be argued with — and one that cannot be argued with should not be
trusted.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components.filters import render_page_header

from app.components import charts
from app.components.glossary import tooltip
from app.components.kpi import KPI, render_row
from app.components.technical import footnote, formula, panel, query_proof
from app.services import (
    readiness_banner,
    cost_assumptions,
    exchange_rates,
    scalar,
    series,
)

render_page_header(
    st, "Workforce Cost & Budget",
    "What the workforce costs today, what turnover costs, and what the hiring plan will cost.",
    ['converted to EUR', 'four stated assumptions'],
)

readiness_banner(st)

payroll = scalar("total_payroll_eur")
biaya_attrition = scalar("attrition_cost_total")
headcount = scalar("headcount")

render_row(st, [
    KPI("Total Compensation", payroll, fmt="eur"),
    KPI("Per Head", (payroll / headcount) if payroll and headcount else None,
        fmt="eur", metric="avg_salary"),
    KPI("Cost of Attrition", biaya_attrition, fmt="eur",
        metric="attrition_cost_total", help_term="assumption"),
    KPI("As share of payroll",
        (biaya_attrition / payroll) if biaya_attrition and payroll else None,
        fmt="pct"),
])

# ------------------------------------------------------------ conversion
kurs = exchange_rates()
if kurs:
    periode = kurs[0].get("periode", "")
    baris = " · ".join(f"{k['currency']} {k['kurs_ke_eur']:.4f}" for k in kurs)
    st.info(
        f"**Converted to EUR** — {baris}"
        + (f"  ·  period {periode}" if periode else "")
        + "\n\nSalaries are recorded in three currencies. Adding them without "
          "conversion gives €436.3M, which mixes three units and means nothing. "
          "Rates are locked per reporting period so past figures reproduce exactly.",
        icon="💱",
    )

footnote(st, "total_payroll_eur", "attrition_cost_total")
panel(st, "total_payroll_eur", "attrition_cost_total",
      judul="How these cost figures are built")

if kurs:
    formula(
        st, "The currency conversion",
        ["payroll_eur = Σ (salary × rate_for_that_currency)", ""]
        + [f"  {k['currency']}  × {k['kurs_ke_eur']:.4f}"
           f"   (period {k.get('periode', '—')})" for k in kurs]
        + ["",
           "Summing the three currencies without conversion gives EUR 436.3M,",
           "which mixes three units and means nothing."],
        "Rates are locked per reporting period so past figures reproduce exactly.",
    )

query_proof(st)
st.markdown("---")

# --------------------------------------------------------------- payroll
st.markdown("#### Where the money goes")
kolom = st.columns(2)
with kolom[0]:
    fig = charts.bar_horizontal(series("payroll_by_department"),
                                title="Payroll by department")
    if fig:
        st.plotly_chart(fig, use_container_width=True)
with kolom[1]:
    fig = charts.bar_horizontal(series("attrition_cost_by_department"),
                                title="Cost of attrition by department")
    if fig:
        st.plotly_chart(fig, use_container_width=True)
    st.caption("Replacement, recruitment and lost productivity combined.")

# ------------------------------------------------------------ projection
panel(st, "payroll_by_department", "attrition_cost_by_department",
      judul="The two charts above", rincian=False)

proyeksi = series("budget_projection_by_year")
if proyeksi:
    st.markdown("#### Budget projection")
    fig = charts.line_trend(proyeksi, title="Projected payroll")
    if fig:
        st.plotly_chart(fig, use_container_width=True)

    rekrut = scalar("recruitment_cost_next_year")
    if rekrut:
        st.caption(f"Plus roughly €{rekrut:,.0f} in recruitment cost next year.")

    st.caption(
        "Uses today's average salary across all years. It does not account for "
        "pay rises, inflation, or the fact that new roles may sit in "
        "higher-paid functions — three simplifications worth remembering "
        "before quoting the figure."
    )

# ------------------------------------------------------------ assumptions
st.markdown("#### The assumptions behind these numbers")
st.caption(tooltip("assumption"))

asumsi = cost_assumptions()
if asumsi:
    df = pd.DataFrame([{
        "Parameter": a["parameter"].replace("_", " "),
        "Value": a["nilai"],
        "Unit": a["satuan"].replace("_", " "),
        "Confidence": a["keyakinan"],
        "Basis": a["dasar_asumsi"],
    } for a in asumsi])
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.caption(
        "None of these are measured in the source data. They are written down "
        "in a seed file so they can be changed and argued with, rather than "
        "buried in SQL."
    )
else:
    st.caption("Assumption table unavailable.")

with st.expander("Why exchange rates are locked, not live"):
    st.markdown("""
Daily rates would make payroll change every day with no change in the workforce
itself — and last month's report would stop reproducing.

Standard reporting practice is to fix one rate per period, usually the previous
month's average. That keeps figures stable while still tracking the market.

The update script refuses to overwrite a past period unless told explicitly,
and rejects any rate that moves more than 15% from the previous period. That
second guard caught a real bug: the source returns *1 EUR = 1.41 SGD* while the
column needs *1 SGD = 0.71 EUR*. Uncorrected, Singapore payroll would have
doubled.
""")
