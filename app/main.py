"""
main.py — application entry point.

    streamlit run app/main.py

Navigation uses st.Page so that page titles are chosen for the reader rather
than derived from filenames. None of them contain jargon: "Scenario Planning",
not "Digital Twin"; "Data Trust", not "Lineage & Governance".
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.components.profile import render_sidebar, render_sidebar_brand  # noqa: E402
from app.config.settings import MODE_HR, MODES, settings  # noqa: E402

st.set_page_config(
    page_title=settings.page_title,
    page_icon=settings.page_icon,
    layout=settings.layout,
    initial_sidebar_state="expanded",
)

# Paths are relative to this file, which is how st.Page resolves them.
#
# Icons are Material Symbols rather than emoji. Emoji arrive with a colour
# scheme of their own, render differently on every platform, and — crystal
# balls and speech bubbles especially — now read as the visual signature of AI
# chat products. Material Symbols are monochrome, inherit the theme colour,
# and describe function rather than decorate it.
# The theme file names the heading font, but how a framework interprets a font
# stack is its own business. Stating it in CSS as well removes the question —
# and costs one style block.
GAYA = """
<style>
h1, h2, h3, h4,
[data-testid="stMetricValue"],
.arbi-hero h1, .arbi-pagehead h2 {
    font-family: "Palatino Linotype", Palatino, Palladio,
                 "URW Palladio L", Georgia, serif;
}
/* Metric values inherit the heading face but not its looser spacing —
   figures should sit tightly enough to compare at a glance. */
[data-testid="stMetricValue"] { letter-spacing: -.01em; }
</style>
"""


PAGES = [
    ("pages/start_here.py", "Start Here", ":material/flag:"),
    ("pages/ask.py", "Ask a Question", ":material/help:"),
    ("pages/analytics.py", "Workforce Analytics", ":material/bar_chart:"),
    ("pages/scenario.py", "Scenario Planning", ":material/tune:"),
    ("pages/cost.py", "Workforce Cost & Budget", ":material/euro:"),
    ("pages/planning.py", "Strategic Workforce Planning", ":material/timeline:"),
    ("pages/data_trust.py", "Data Trust", ":material/fact_check:"),
    ("pages/about.py", "About & Glossary", ":material/menu_book:"),
]


def sidebar() -> None:
    render_sidebar_brand(st)

    st.sidebar.markdown("---")
    st.sidebar.radio(
        "View",
        MODES,
        key="mode",
        help=("HR Leader shows conclusions first. Technical adds metric names, "
              "lineage and SQL under every figure. Same data either way."),
    )

    st.sidebar.markdown("---")
    st.sidebar.caption(f"Data source · {settings.data_source_label}")

    render_sidebar(st)


def main() -> None:
    st.markdown(GAYA, unsafe_allow_html=True)
    st.session_state.setdefault("mode", MODE_HR)
    sidebar()

    halaman = [st.Page(p, title=t, icon=i, default=(idx == 0))
               for idx, (p, t, i) in enumerate(PAGES)]
    st.navigation(halaman).run()


if __name__ == "__main__":
    main()
