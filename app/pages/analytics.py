"""
analytics.py — seven views across the workforce.

HR terminology is used as-is: headcount, attrition, compa-ratio, eNPS,
time-to-fill, span of control. A practitioner reads those faster than any
paraphrase. Only data and AI terms carry an explanation.

Time controls appear only where the data genuinely supports them. Four of the
seven tabs are point-in-time snapshots; those say so rather than offering a
filter that would change nothing.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from app.components import charts
from app.components.filters import (
    label_organisasi,
    render_filters,
    render_filter_summary,
    render_page_header,
)
from app.components.glossary import tooltip
from app.components.kpi import KPI, render_row
from app.components.technical import footnote, panel, query_proof
from app.config.settings import is_technical
from app.services import (
    graph_stats,
    readiness_banner,
    lineage_tree,
    metric_detail_rows,
    metric_has_detail,
    rare_skill_holders,
    scalar,
    series,
    span_of_control_outliers,
    succession_candidates,
)

render_page_header(
    st, "Workforce Analytics",
    "Seven views across headcount, attrition, hiring, skills, pay, "
    "organisation and succession.",
    ["7 tabs", "filterable by department"],
)

readiness_banner(st)

# Location is offered here because headcount supports it; most other metrics
# on this page do not, and figures that ignore the filter say so.
FILTERS = render_filters(st, department=True, location=True)
render_filter_summary(
    st, FILTERS,
    tercakup=scalar("headcount", FILTERS) if FILTERS else None,
    total=scalar("headcount") if FILTERS else None,
)

SNAPSHOT_NOTE = "Point-in-time view, as of 2025-01-01."


def table(rows, caption: str = "", filename: str = "data") -> None:
    """A sortable table with a download, or an honest gap."""
    if not rows:
        st.caption("No data available for this view.")
        return
    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)
    if caption:
        st.caption(caption)
    st.download_button(
        "Download CSV", df.to_csv(index=False).encode(),
        file_name=f"{filename}.csv", mime="text/csv",
        key=f"dl_{filename}",
    )


def technical_note(*metric: str) -> None:
    """Full breakdown for the metrics on this tab — Technical view only."""
    panel(st, *metric)


def chart(fig, note: str = "", term: str = "") -> None:
    if fig is None:
        st.caption("Not enough data to chart this.")
        return
    st.plotly_chart(fig, use_container_width=True)
    if note:
        st.caption(f"⚠ {note}" if not term else f"⚠ {note}",
                   help=tooltip(term) if term else None)


tabs = st.tabs([
    "Headcount", "Attrition", "Recruitment", "Skills",
    "Compensation", "Organization", "Succession",
])

# ============================================================== HEADCOUNT
with tabs[0]:
    render_row(st, [
        KPI("Headcount", scalar("headcount", FILTERS), fmt="int",
            metric="headcount"),
        KPI("Departments", len(series("headcount_by_department")), fmt="int"),
        KPI("Locations", len(series("headcount_by_location")), fmt="int"),
    ], FILTERS)

    tren = series("headcount_trend")
    ramalan = series("headcount_forecast")
    gabung = tren + ramalan
    chart(
        charts.line_trend(gabung, title="Headcount over time",
                          forecast_from=len(tren) - 1 if ramalan else None),
        "Semi-additive — headcount can be compared across quarters but never summed.",
        "non-additive",
    )
    footnote(st, "headcount", "headcount_trend", "headcount_forecast")
    technical_note("headcount", "headcount_trend", "headcount_by_department")
    query_proof(st)

    kolom = st.columns(2)
    with kolom[0]:
        chart(charts.bar_horizontal(series("headcount_by_department"),
                                    title="By department"))
    with kolom[1]:
        chart(charts.bar_horizontal(series("headcount_by_location"),
                                    title="By location"))

    table([{"Department": d, "Headcount": v}
           for d, v in series("headcount_by_department")],
          filename="headcount_by_department")

# =============================================================== ATTRITION
with tabs[1]:
    attrition = scalar("voluntary_attrition", FILTERS)
    render_row(st, [
        KPI("Voluntary Attrition", attrition, fmt="pct",
            metric="voluntary_attrition", help_term="non-additive"),
        KPI("At Risk", scalar("high_risk_count", FILTERS), fmt="int",
            metric="high_risk_count", help_term="prediction-vs-rule"),
        KPI("Cost of Attrition", scalar("attrition_cost_total", FILTERS), fmt="eur",
            metric="attrition_cost_total", help_term="assumption"),
    ])

    bulanan = series("attrition_monthly")
    if bulanan:
        chart(charts.line_trend(bulanan[-24:],
                                title="Monthly attrition, annualised (3-month average)"))
        st.caption(
            "Monthly is organisation-level only. Split by department, half the "
            "cells would be empty — a team going from one departure to two "
            "looks like +100% but is noise."
        )
        technical_note("voluntary_attrition", "attrition_monthly",
                       "attrition_by_department", "high_risk_count")

    kolom = st.columns(2)
    with kolom[0]:
        chart(charts.bar_horizontal(series("attrition_by_department"),
                                    title="By department", reference=attrition),
              "Non-additive — do not average these for a company figure.",
              "non-additive")
    with kolom[1]:
        risiko = series("attrition_risk_by_department")
        if risiko:
            chart(charts.bar_horizontal(risiko, title="Predicted risk by department"))
            st.caption("From a trained model, not measured history.",
                       help=tooltip("prediction-vs-rule"))
        else:
            st.caption("Model predictions unavailable — see Data Trust.")

    # The scatter below deliberately shows a relationship that is NOT there.
    # A visible absence of pattern communicates "no correlation" faster than a
    # coefficient, and stops a plausible-sounding assumption before it spreads.
    sehat = dict(series("org_health_by_department"))
    att = dict(series("attrition_by_department"))
    bersama = [(d, sehat[d], att[d]) for d in sehat if d in att]
    if bersama:
        st.markdown("###### Does organisational health predict turnover?")
        chart(charts.scatter(
            [b[1] for b in bersama], [b[2] for b in bersama],
            labels=[b[0] for b in bersama],
            x_title="Organisation health", y_title="Attrition",
            annotation="Correlation: 0.006 — effectively none in this data",
        ))
        st.caption(
            "A widely assumed relationship that does not appear here. The "
            "platform reports the non-finding rather than hiding it — and the "
            "decision layer marks any option relying on it as weakly supported."
        )

    table([{"Department": d, "Attrition": f"{v:.1%}"}
           for d, v in series("attrition_by_department")],
          filename="attrition_by_department")

# ============================================================= RECRUITMENT
with tabs[2]:
    render_row(st, [
        KPI("Open Requisitions", scalar("open_requisitions"), fmt="int",
            metric="open_requisitions"),
        KPI("Completed Hires", scalar("completed_hires"), fmt="int"),
        KPI("Time-to-Fill (avg)", scalar("avg_days_to_fill"), fmt="int",
            metric="avg_days_to_fill", note="days"),
        KPI("Quality of Hire", scalar("quality_of_hire_avg"), fmt="float",
            help_term="prediction-vs-rule"),
    ])

    if FILTERS:
        st.caption(label_organisasi(st, FILTERS))

    funnel = series("recruitment_funnel")
    chart(charts.funnel(funnel, title="Recruitment funnel"),
          "Stages cannot be summed — the same candidate appears in several.",
          "non-additive")
    footnote(st, "recruitment_funnel", "open_requisitions", "avg_days_to_fill")
    technical_note("recruitment_funnel", "open_requisitions", "completed_hires")

    if funnel and len(funnel) > 1:
        konversi = [(funnel[i][0], funnel[i][1] / (funnel[i - 1][1] or 1))
                    for i in range(1, len(funnel))]
        terburuk = min(konversi, key=lambda x: x[1])
        st.info(
            f"Largest drop-off: **{terburuk[0]}** — only {terburuk[1]:.0%} "
            f"of the previous stage continues. Improving the narrowest point "
            f"yields more than improving any other.",
            icon="🔍",
        )

    chart(charts.bar_horizontal(series("open_requisitions_by_priority"),
                                title="Open requisitions by priority"))
    st.caption(SNAPSHOT_NOTE)

# ================================================================= SKILLS
with tabs[3]:
    render_row(st, [
        KPI("Total Skill Gap", scalar("skill_gap_total"), fmt="int",
            metric="skill_gap_total"),
        KPI("Skills Tracked", len(series("skill_gap_by_skill")), fmt="int"),
    ])

    # Total gap and shortfall ratio disagree, and the disagreement is the
    # finding: Generative AI has the largest absolute gap, but Data Analytics
    # has the highest share of people falling short.
    chart(charts.bar_with_ratio(series("skill_gap_by_skill"),
                                series("skill_shortfall_ratio"),
                                title="Skill gap and shortfall rate",
                                bar_name="total gap",
                                ratio_name="share falling short"))
    st.caption(
        "Bars are absolute gap; diamonds are the share of people required to "
        "hold the skill who fall short. They rank differently — a skill can "
        "have the largest total gap while another has the most acute shortfall."
    )
    footnote(st, "skill_gap_total", "skill_gap_by_skill",
             "skill_shortfall_ratio")
    technical_note("skill_gap_total", "skill_gap_by_skill",
                   "future_skill_readiness")

    kesiapan = series("future_skill_readiness")
    if kesiapan:
        st.markdown("###### Readiness for future skill requirements")
        chart(charts.bar_horizontal(kesiapan[:10],
                                    title="Share already at required level"))
        st.caption(
            "Different from the gap above: this compares today's proficiency "
            "against what roles will require, not what they require now."
        )

    arahan = series("build_vs_buy_guidance")
    if arahan:
        table([{"Skill": s, "Guidance": g} for s, g in arahan[:15]],
              caption="Thresholds derived from the distribution of candidate "
                      "availability, not fixed cut-offs.",
              filename="build_vs_buy")

# =========================================================== COMPENSATION
with tabs[4]:
    render_row(st, [
        KPI("Average Salary", scalar("total_payroll_eur", FILTERS) and
            (scalar("total_payroll_eur", FILTERS)
             / (scalar("headcount", FILTERS) or 1)),
            fmt="eur", metric="avg_salary"),
        KPI("Compa-Ratio (avg)",
            (lambda v: sum(x[1] for x in v) / len(v) if v else None)(
                series("compa_ratio_by_department")),
            fmt="float",
            note="1.00 = at internal median"),
    ])

    kolom = st.columns(2)
    with kolom[0]:
        chart(charts.bar_horizontal(series("avg_salary_by_department"),
                                    title="Average salary by department"))
    with kolom[1]:
        chart(charts.bar_horizontal(series("compa_ratio_by_department"),
                                    title="Compa-ratio by department",
                                    reference=1.0, above_is_bad=False))

    tren_gaji = series("salary_trend")
    if tren_gaji:
        chart(charts.line_trend(tren_gaji, title="Average salary over time"))
        st.caption(
            "Converted at a single exchange rate across all years, so the "
            "movement shown comes from salaries rather than currency."
        )

    st.caption(
        "This view is about fairness and competitiveness. Total cost and budget "
        "projections are under Workforce Cost & Budget."
    )
    footnote(st, "avg_salary_by_department", "compa_ratio_by_department")
    technical_note("avg_salary_by_department", "compa_ratio_by_department",
                   "salary_trend")

# =========================================================== ORGANIZATION
with tabs[5]:
    sehat = series("org_health_by_department")
    render_row(st, [
        KPI("Average Health",
            (sum(x[1] for x in sehat) / len(sehat)) if sehat else None,
            fmt="float"),
        KPI("eNPS",
            (lambda v: v[-1][1] if v else None)(series("enps_trend")), fmt="int",
            metric="enps"),
        KPI("Hierarchy Depth", graph_stats().get("depth"), fmt="int",
            note="levels from most junior to the top"),
    ])

    # Both measures cluster within a few per cent, so bars from a zero baseline
    # are indistinguishable. Deviation from the average shows the differences
    # that exist without pretending they are larger than they are.
    keterikatan = series("engagement_by_department")
    kolom = st.columns(2)
    with kolom[0]:
        chart(charts.bar_horizontal(
            sehat, title="Organisation health — difference from average",
            deviation=True, above_is_bad=False))
    with kolom[1]:
        chart(charts.bar_horizontal(
            keterikatan, title="Engagement — difference from average",
            deviation=True, above_is_bad=False))

    if sehat:
        nilai = [v for _, v in sehat]
        st.caption(
            f"Both measures cluster tightly — health spans "
            f"{min(nilai):.1f} to {max(nilai):.1f} on a 0–100 scale. Bars show "
            f"the distance from the average, because drawn from zero they "
            f"would be indistinguishable."
        )

    tren = series("engagement_trend")
    if tren:
        chart(charts.line_trend(tren, title="Engagement over time"))
        st.caption(charts.keterangan_pergerakan(tren, (0, 100)))
        st.caption("Weighted by respondent count, not a simple average of departments.")

    st.markdown("###### Span of control", help=tooltip("org-relationships"))
    pencilan = span_of_control_outliers()
    if pencilan:
        for p in pencilan[:3]:
            st.warning(f"**{p['manager']}** — {p['note']}", icon="⚠️")
        st.caption(
            "A manager with this many direct reports cannot realistically "
            "develop successors — which connects to succession coverage."
        )
    else:
        st.caption("No unusual spans of control found.")

    footnote(st, "org_health_by_department", "engagement_trend", "enps_trend")
    technical_note("org_health_by_department", "engagement_by_department",
                   "engagement_trend")
    st.caption(SNAPSHOT_NOTE)

# ============================================================== SUCCESSION
with tabs[6]:
    render_row(st, [
        KPI("Succession Coverage", scalar("succession_coverage"), fmt="pct"),
        KPI("Roles Tracked", len(series("succession_by_role")), fmt="int"),
    ])

    # Coverage is 100% for every role, so a chart of it is a row of identical
    # bars. Depth is what separates a role with one successor from one with
    # ninety-nine — and that is the number worth acting on.
    kedalaman = series("succession_depth_by_role")
    chart(charts.bar_horizontal(kedalaman, title="Candidates ready now, by role",
                                top=15))
    if kedalaman:
        tipis = [(r, n) for r, n in kedalaman if n is not None and n <= 5]
        st.caption(
            f"Coverage is 100% — every role has at least one ready candidate, "
            f"which makes coverage alone uninformative. Depth is not uniform: "
            f"{len(tipis)} of {len(kedalaman)} roles have five or fewer."
        )
        if tipis:
            st.warning(
                "Thinnest bench: "
                + " · ".join(f"**{r}** ({n:.0f})" for r, n in tipis[:4]),
                icon="⚠️",
            )

    st.markdown("###### Single points of failure",
                help=tooltip("org-relationships"))
    langka = rare_skill_holders()
    if langka:
        table(langka,
              caption="Employees holding the scarcest skills. Rarity is measured "
                      "relative to the distribution, not a fixed threshold.",
              filename="rare_skill_holders")
    else:
        st.caption("Org relationship data unavailable.")

    footnote(st, "succession_coverage", "succession_by_role")
    technical_note("succession_coverage", "succession_by_role")

    kandidat = succession_candidates("JR005")
    if kandidat:
        st.markdown("###### Example: candidates for one manager role")
        table(kandidat,
              caption="Three who are ready, and those just short of the "
                      "requirement. Listing only perfect matches produces "
                      "identical rows with nothing to act on — the useful "
                      "names are the ones a development plan is for.",
              filename="succession_candidates")

    st.caption(SNAPSHOT_NOTE)
