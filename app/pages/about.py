"""
about.py — what this is, what the words mean, and how it was built.

The technical stack appears here and nowhere else. Repeating it across pages
would turn the application into a CV; keeping it in one place lets the work
speak on the other seven.
"""
from __future__ import annotations

import streamlit as st

from app.components.filters import render_page_header

from app.components.glossary import all_terms
from app.components.profile import load_brand, render_about
from app.components.technical import raw
from app.config.settings import is_technical
from app.services import connection_health, platform_stats

brand = load_brand()

render_page_header(
    st, "About & Glossary",
    "What this platform is, what the terms mean, and how it was built.",
    ['ADR · engineering log'],
)

tabs = st.tabs(["What is this?", "Glossary", "How it's built"])

# =========================================================== WHAT IS THIS
with tabs[0]:
    st.markdown(f"### {brand.name}")
    st.write(brand.lead)

    st.markdown("#### What you can do here")
    st.markdown("""
- **Ask a question** in plain language and get an answer where every figure
  carries a citation you can follow to its source file.
- **Explore** seven views across headcount, attrition, hiring, skills, pay,
  organisation and succession.
- **Try a scenario** — move attrition or hiring and see what follows, including
  the cost.
- **Check the plan** against what the organisation can actually deliver.
- **Verify everything** under Data Trust: where numbers come from, which
  checks run, and whether the warehouse is real.
""")

    st.markdown("#### About the data")
    st.info(
        f"{brand.demo_description}\n\n"
        "The statistical relationships between tenure, pay, engagement and "
        "turnover are realistic. The people are not. No real personal data "
        "appears anywhere in this project.",
        icon="ℹ️",
    )

    st.markdown("#### What this project is trying to show")
    st.markdown("""
Most analytics platforms ask to be trusted. This one is built so it can be
checked instead.

Every metric has one definition. Every number can be traced to the file it came
from. Every AI answer is matched against the evidence it was given, and
rejected if it contains a figure that evidence cannot support. Assumptions —
replacement cost, exchange rates — are written down where they can be argued
with rather than buried in SQL.

The limitations are stated too, on this page and in the repository. A project
that lists its gaps is easier to believe than one that claims none.
""")

    if brand.name_origin:
        st.markdown(f"#### Why *{brand.short}*")
        st.caption(brand.name_origin)

    st.markdown("---")
    render_about(st, brand=None)   # brand section already shown above

# ================================================================ GLOSSARY
with tabs[1]:
    st.markdown("### Glossary")
    st.caption(
        "HR terms are used in their standard form and not redefined here — "
        "headcount, attrition, compa-ratio, eNPS, time-to-fill, span of "
        "control. What follows are the data and AI terms, which belong to this "
        "platform rather than to your field."
    )

    for t in all_terms():
        with st.expander(t.term):
            st.write(t.short)
            if t.example:
                st.caption(t.example)
            if t.detail:
                st.write(t.detail)

# ============================================================== HOW BUILT
with tabs[2]:
    st.markdown("### How it's built")
    stat = platform_stats()

    st.markdown(f"""
| Layer | What it does |
|---|---|
| **Data** | BigQuery warehouse, modelled with dbt · {stat['mart_tables']} tables · {stat['dbt_tests']} automated checks |
| **ML** | BigQuery ML — three trained models, two deterministic rules |
| **Semantics** | {stat['metrics']} governed metrics, each with grain, additivity and usage notes |
| **Knowledge** | An in-process graph of reporting lines, skills and career paths |
| **Evidence** | Facts assembled per question, cited and validated before use |
| **AI** | The model sees only verified evidence; answers are checked for invented figures |
| **App** | Streamlit and Plotly |
| **Tests** | {stat['backend_tests']} automated tests across platform and application |
""")

    st.markdown("#### Flow")
    st.code("""
CSV files
   → dbt (portable across DuckDB and BigQuery)
   → warehouse tables
   → BigQuery ML → prediction stores
   → governed metrics
   → evidence packages
   → validated answer
""", language="text")

    st.markdown("#### Decisions worth defending")
    st.markdown("""
- **A graph library, not a graph database.** Four thousand nodes rebuild in
  0.2 seconds; a server would add operations without adding capability.
- **Exchange rates locked per period.** Daily rates would make last month's
  report irreproducible.
- **Organisation risk is a rule, not a model.** The trained version scored a
  perfect 1.0 because its label came from one of its own features.
- **The simulation is deterministic.** The uncertainty is in the assumptions,
  not the arithmetic.
- **The AI never touches the database.** That constraint is what makes
  checking its output possible at all.
""")

    st.markdown("#### Known limitations")
    st.markdown("""
- Test coverage is 59% — some staging tables have no checks.
- The answer validator checks figures, not reasoning. An answer can cite
  correctly and still confuse correlation with causation.
- Cost figures rest on four stated assumptions, none measured in the data.
- The quality-of-hire model is weak (R² 0.18, 196 training rows) and is
  reported as directional only.
- The forecast is built from 12 quarters; confidence intervals are wide and
  seasonality cannot be detected.
- There is no role-based access control.
""")

    if is_technical(st):
        raw(st, "Runtime configuration", {
            "connection": connection_health(),
            **platform_stats(),
        })

    # No count here either. The application is deployed less often than the log
    # grows, so a number on this page would spend most of its life wrong.
    st.caption(
        "The repository includes an engineering log recording every real fault "
        "found while building this — an inverted exchange rate that would have "
        "doubled payroll, a model that scored perfectly through target leakage, "
        "line endings that broke 146 models — and the guard added for each."
    )
