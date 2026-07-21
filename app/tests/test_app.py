"""
test_app.py — application layer.

Two kinds of test here.

**Structural** — enforced rules that would otherwise decay: no page writes SQL,
no page reaches past the services layer, menu names stay free of jargon.

**Behavioural** — every page renders without error under Streamlit's headless
test runner, so a broken import or a missing key is caught before a reader
meets it.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "app"
PAGES = sorted((APP / "pages").glob("*.py"))


def _source(paths) -> dict[Path, str]:
    return {p: p.read_text(encoding="utf-8") for p in paths}


def _strip_strings_and_comments(code: str) -> str:
    """
    Reduce a page to executable code only.

    Three things are removed, each for a reason:
      - docstrings and literals, because pages legitimately *discuss* SQL in
        explanatory text; the rule is that they must not *execute* it
      - comments, for the same reason
      - Python import lines, because `from app.services import ...` would
        otherwise match a SQL FROM clause
    """
    code = re.sub(r'\"\"\".*?\"\"\"', " ", code, flags=re.S)
    code = re.sub(r"\x27\x27\x27.*?\x27\x27\x27", " ", code, flags=re.S)
    code = re.sub(r'"[^"\n]*"', " ", code)
    code = re.sub(r"\x27[^\x27\n]*\x27", " ", code)
    code = re.sub(r"#[^\n]*", " ", code)
    code = "\n".join(b for b in code.splitlines()
                     if not b.lstrip().startswith(("from ", "import ")))
    return code


# ============================================================== structure
def test_pages_exist():
    assert len(PAGES) == 8, f"expected 8 pages, found {[p.name for p in PAGES]}"


def test_no_page_writes_sql():
    """
    The UI must never construct queries.

    Metric definitions live in one place so that a number means the same thing
    everywhere. A page writing its own SQL quietly opts out of that guarantee.
    """
    pelanggaran = []
    for path, code in _source(PAGES).items():
        bersih = _strip_strings_and_comments(code).upper()
        for pola in (r"\bSELECT\s+\w", r"\bFROM\s+\w+\.", r"\bJOIN\s+\w",
                     r"\bGROUP\s+BY\b", r"\bWHERE\s+\w+\s*="):
            if re.search(pola, bersih):
                pelanggaran.append(f"{path.name}: {pola}")
    assert not pelanggaran, (
        "pages must call services, not write SQL: " + ", ".join(pelanggaran)
    )


def test_pages_do_not_import_backend_directly():
    """
    Pages go through app/services.py.

    That indirection is what keeps failures graceful: services degrade to None,
    a direct backend call would raise into the page.
    """
    pelanggaran = []
    for path, code in _source(PAGES).items():
        for baris in code.splitlines():
            b = baris.strip()
            if b.startswith(("import backend", "from backend")):
                pelanggaran.append(f"{path.name}: {b}")
    assert not pelanggaran, (
        "pages must not import backend directly: " + ", ".join(pelanggaran)
    )


def test_menu_names_avoid_jargon():
    """
    Menu labels describe what a page does, not the technology behind it.

    A visitor should not need to know what a digital twin or a knowledge graph
    is in order to find the scenario tool.
    """
    main = (APP / "main.py").read_text(encoding="utf-8")
    judul = re.findall(r'"pages/[^"]*\.py",\s*"([^"]+)"', main)
    assert len(judul) == 8, f"expected 8 page titles, got {judul}"

    terlarang = ["digital twin", "knowledge graph", "semantic layer",
                 "evidence engine", "etl", "mart", "dbt", "llm"]
    for t in judul:
        for kata in terlarang:
            assert kata not in t.lower(), f"menu title '{t}' contains jargon: {kata}"


def test_glossary_covers_data_terms_not_hr_terms():
    """
    HR terms are used as-is; data and AI terms are explained.

    Explaining what the audience already knows is condescending; leaving your
    own jargon unexplained is careless.
    """
    from app.components.glossary import TERMS

    wajib = {"evidence", "lineage", "non-additive", "hallucination-check",
             "prediction-vs-rule", "synthetic-data"}
    assert wajib <= set(TERMS), f"missing glossary terms: {wajib - set(TERMS)}"

    # HR vocabulary should not be redefined
    for istilah in ("headcount", "attrition", "compa-ratio", "enps",
                    "time-to-fill", "succession"):
        assert istilah not in TERMS, (
            f"'{istilah}' is standard HR vocabulary — redefining it assumes "
            f"the reader knows less than they do"
        )


def test_every_glossary_term_has_an_example():
    """An abstraction without an example slides off."""
    from app.components.glossary import all_terms
    for t in all_terms():
        assert t.short.strip(), f"{t.term} has no short description"
        assert t.example.strip(), f"{t.term} has no concrete example"


def test_charts_module_has_no_data_access():
    """Charts are built from evidence objects, never from their own queries."""
    code = (APP / "components" / "charts.py").read_text(encoding="utf-8")
    for kata in ("import backend", "query(", "SELECT"):
        assert kata not in code, f"charts.py must not access data: {kata}"


# ============================================================== behaviour
def _apptest_available() -> bool:
    try:
        from streamlit.testing.v1 import AppTest  # noqa: F401
        return True
    except Exception:                                # noqa: BLE001
        return False


needs_apptest = pytest.mark.skipif(
    not _apptest_available(),
    reason="streamlit.testing not available",
)

DB = ROOT / "helios.duckdb"
needs_db = pytest.mark.skipif(
    not DB.exists(),
    reason="local database not built — run `python scripts/load_raw.py && dbt build`",
)


@needs_apptest
@needs_db
@pytest.mark.parametrize("page", [p.name for p in PAGES])
def test_page_renders_without_exception(page):
    """
    Every page must render headlessly.

    This catches the failures a reader would otherwise meet first: a bad
    import, a missing session key, a chart handed the wrong shape.
    """
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / page), default_timeout=90)
    at.session_state["mode"] = "HR Leader"
    at.run()
    assert not at.exception, f"{page} raised: {at.exception}"


@needs_apptest
@needs_db
def test_start_here_shows_headline_figures():
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "start_here.py"), default_timeout=90)
    at.session_state["mode"] = "HR Leader"
    at.run()
    assert not at.exception

    nilai = [m.value for m in at.metric]
    assert any("3,360" in str(v) for v in nilai), f"headcount missing from {nilai}"
    assert any("13.1%" in str(v) for v in nilai), f"attrition missing from {nilai}"


@needs_apptest
@needs_db
def test_start_here_names_platform_and_demo_separately():
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "start_here.py"), default_timeout=90)
    at.session_state["mode"] = "HR Leader"
    at.run()

    teks = " ".join(m.value for m in at.markdown)
    assert "ARBI" in teks
    assert "Helios Logistics" in teks


@needs_apptest
@needs_db
def test_technical_mode_renders_too():
    """Both views must work — they differ in presentation, not in data."""
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "analytics.py"), default_timeout=90)
    at.session_state["mode"] = "Technical"
    at.run()
    assert not at.exception


@needs_apptest
@needs_db
def test_ask_page_prompts_before_a_question_is_typed():
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "ask.py"), default_timeout=90)
    at.session_state["mode"] = "HR Leader"
    at.run()
    assert not at.exception
    assert at.button, "suggested questions should be offered"


@needs_apptest
@needs_db
def test_entrypoint_renders_and_offers_both_views():
    """
    The entry point wires navigation and the view switch.

    A broken path here breaks every page at once, so it is worth a test of its
    own rather than relying on the per-page checks.
    """
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "main.py"), default_timeout=90)
    at.run()
    assert not at.exception, f"main.py raised: {at.exception}"

    radio = [r for r in at.sidebar.radio]
    assert radio, "the HR Leader / Technical switch should be present"
    assert set(radio[0].options) == {"HR Leader", "Technical"}


def test_page_paths_are_relative_to_entrypoint():
    """
    Regression: paths were written as `app/pages/...`, which Streamlit resolves
    relative to main.py — so every page failed to load with "file not found".
    """
    main = (APP / "main.py").read_text(encoding="utf-8")
    assert '"app/pages/' not in main, (
        "st.Page paths must be relative to main.py, not the repository root"
    )
    for p in PAGES:
        assert f'"pages/{p.name}"' in main, f"{p.name} not registered in main.py"


def test_switch_page_targets_are_relative():
    code = (APP / "pages" / "start_here.py").read_text(encoding="utf-8")
    assert 'st.switch_page("app/pages/' not in code, (
        "switch_page targets are resolved relative to the entrypoint too"
    )


# ====================================================== regression guards
#
# Each of these came from a bug visible on screen. They exist so the same
# thing cannot quietly return.

def test_no_indonesian_leaks_into_the_interface():
    """
    The interface is English. Platform internals are Indonesian, and several
    strings — metric notes, quality statuses, simulation assumptions — travel
    straight from the backend onto the page.
    """
    from backend.data_platform.semantic import METRICS

    penanda = ["JANGAN", "TIDAK ", "Jumlah ", "Rasio ", "Rata-rata ", "Sebaran ",
               "tes lulus", "belum ", "tidak ada", "karyawan", "departemen",
               "bulanan", "kesenjangan", "perekrutan"]
    pelanggaran = []
    for nama, m in METRICS.items():
        for teks, bidang in ((m.description, "description"),
                             (m.catatan, "note"),
                             (m.grain, "grain")):
            for kata in penanda:
                if kata.lower() in (teks or "").lower():
                    pelanggaran.append(f"{nama}.{bidang}: {kata}")
    assert not pelanggaran, (
        "Indonesian text reaches the interface: " + "; ".join(pelanggaran[:6])
    )


def test_intent_classifier_understands_english():
    """
    Regression: the classifier held Indonesian keywords only, so English
    questions fell through to the generic collector. Answers were thin, and
    the simulation lost its hiring figure entirely.
    """
    from backend.evidence.engine import klasifikasi

    harapan = {
        "Who is at risk of leaving?": "retensi",
        "Which departments have the highest attrition?": "retensi",
        "Where do we lose candidates?": "rekrutmen",
        "What skills are we missing?": "skill",
        "Who could replace our managers?": "suksesi",
        "How healthy are our teams?": "organisasi",
        "What does turnover cost us?": "retensi",
    }
    salah = {q: klasifikasi(q) for q, m in harapan.items() if klasifikasi(q) != m}
    assert not salah, f"misclassified English questions: {salah}"


def test_inline_html_is_not_indented():
    """
    Regression: HTML indented by four or more spaces inside an f-string is
    treated by Markdown as a code block, so the hero and profile rendered as
    visible source instead of markup.
    """
    code = (APP / "components" / "profile.py").read_text(encoding="utf-8")
    for baris in code.splitlines():
        assert not baris.startswith("    <"), (
            f"indented HTML will render as source text: {baris.strip()[:50]}"
        )


def test_time_axis_is_categorical():
    """
    Regression: a year axis drawn as continuous numbers produced midpoints
    such as "2,025.5", which are not periods that exist.
    """
    code = (APP / "components" / "charts.py").read_text(encoding="utf-8")
    assert 'fig.update_xaxes(type="category")' in code


def test_line_trend_can_limit_history():
    """Two decades of career records bury the shape of the last few years."""
    from app.components import charts

    data = [(str(2000 + i), i) for i in range(25)]
    fig = charts.line_trend(data, recent=6)
    assert fig is not None
    assert len(fig.data[0].x) == 6
    assert fig.data[0].x[-1] == "2024"


def test_readiness_explains_missing_figures():
    """
    A row of dashes teaches nothing. The application must distinguish "this
    needs BigQuery" from "your local build is out of date".
    """
    import app.services as S

    fn = S.data_readiness.__wrapped__ if hasattr(S.data_readiness, "__wrapped__") \
        else S.data_readiness
    hasil = fn()
    for kunci in ("ready", "missing_ml", "missing_mart"):
        assert kunci in hasil, f"readiness must report '{kunci}'"


def test_typed_question_is_not_overwritten():
    """
    Regression: passing `value=` to the text input reset it on every rerun, so
    typing a question and pressing enter appeared to do nothing at all.

    Streamlit allows writing to a widget's key before the widget exists; the
    suggestion buttons therefore queue their text and rerun instead.
    """
    code = (APP / "pages" / "ask.py").read_text(encoding="utf-8")
    baris = [b for b in code.splitlines() if not b.lstrip().startswith("#")]
    kode = "\n".join(baris)

    assert 'key="question_input"' in kode
    assert "value=st.session_state" not in kode, (
        "passing value= on every rerun discards what the visitor typed"
    )
    assert "set_pending_question(q)" in kode, (
        "suggestion buttons must queue, not assign to a live widget key"
    )


def test_decision_option_labels_are_english():
    """These appear verbatim on the Ask page: 'impact low · cost low · …'."""
    from backend.decision.decision import Opsi

    o = Opsi(kode="A", judul="x", tindakan="y", dampak_diharapkan="z",
             dampak_tingkat="moderate", biaya_relatif="low", risiko="low",
             horizon="immediate")
    for nilai in (o.dampak_tingkat, o.biaya_relatif, o.risiko, o.horizon):
        assert nilai in ("high", "moderate", "low",
                         "immediate", "one quarter", "one year"), nilai


@pytest.mark.parametrize("mentah, harapan", [
    ("2025-04-01 00:00:00+00:00", "Q2-25"),
    ("2023-01-01 00:00:00", "Q1-23"),
    ("2024-06-01", "Jun-24"),
    ("2025", "2025"),
    ("Q2-24", "Q2-24"),
])
def test_period_labels_are_readable(mentah, harapan):
    """
    Regression: forecast periods rendered as '2025-04-01 00:00:00+00:00',
    which an axis cannot carry and a reader does not need.
    """
    from app.components.charts import _rapikan_periode
    assert _rapikan_periode(mentah) == harapan


def test_dense_time_axis_thins_its_ticks():
    """Thirty-six monthly labels on one axis becomes a smear."""
    from app.components import charts

    data = [(f"2022-{m:02d}-01", m) for m in range(1, 13)] * 3
    fig = charts.line_trend(data)
    assert fig is not None
    assert fig.layout.xaxis.tickmode == "array"


# ============================================================== appearance
#
# Visual choices are usually not worth testing. These three are, because each
# came from a specific criticism and would drift back without a guard.

def test_theme_config_exists_and_is_valid():
    """Without this file Streamlit falls back to its default blue-on-white."""
    import tomllib

    cfg = ROOT / ".streamlit" / "config.toml"
    assert cfg.exists(), ".streamlit/config.toml is missing"

    data = tomllib.loads(cfg.read_text(encoding="utf-8"))
    assert "theme" in data

    from streamlit import config as st_config
    sah = set(st_config.get_options_for_section("theme"))
    tidak_dikenal = set(data["theme"]) - sah
    assert not tidak_dikenal, f"unknown theme options: {sorted(tidak_dikenal)}"

    # The default Streamlit accent is what makes an app look like every other
    # Streamlit app.
    assert data["theme"]["primaryColor"].lower() not in ("#ff4b4b", "#f63366")

    # The generic "serif" keyword resolves to whatever the framework picks, and
    # reads as a default rather than a decision. A named face is a choice.
    judul = data["theme"]["headingFont"]
    assert judul not in ("serif", "sans-serif", "monospace"), (
        "headingFont is a generic keyword — name a face instead"
    )
    assert "Palatino" in judul


def test_heading_font_is_also_stated_in_css():
    """
    How a framework interprets a font stack is its own business. Stating the
    face in CSS as well removes the question, and costs one style block.
    """
    main = (APP / "main.py").read_text(encoding="utf-8")
    assert "Palatino" in main, "the heading face is not declared in CSS"
    assert "font-family" in main
    assert 'unsafe_allow_html=True' in main


def test_heading_font_needs_no_download():
    """
    A self-hosted face means a file to ship and convert; a Google Fonts link
    means an external request on every cold start. A system stack needs
    neither — the trade is that it renders slightly differently per platform,
    which is acceptable here.
    """
    import tomllib

    cfg = tomllib.loads(
        (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert "fontFaces" not in cfg.get("theme", {}), (
        "a font face was added — check whether the file ships with the image"
    )
    main = (APP / "main.py").read_text(encoding="utf-8")
    assert "fonts.googleapis" not in main and "fonts.gstatic" not in main, (
        "an external font request was introduced"
    )


def test_menu_icons_are_not_emoji():
    """
    Emoji arrive with their own colour scheme, render differently on every
    platform, and — speech bubbles and crystal balls in particular — now read
    as the visual signature of AI chat products.
    """
    main = (APP / "main.py").read_text(encoding="utf-8")
    ikon = re.findall(r'"pages/[a-z_]+\.py",\s*"[^"]+",\s*"([^"]+)"', main)
    assert len(ikon) == 8, f"expected 8 icons, found {ikon}"

    for i in ikon:
        assert i.startswith(":material/"), f"not a Material Symbol: {i}"
        assert i.isascii(), f"emoji found in menu: {i}"


def test_brand_links_use_marks_not_bare_text():
    """A LinkedIn link should look like one."""
    from app.components.profile import IKON, render_footer, render_sidebar
    from app.tests.test_profile import FakeStreamlit

    assert {"linkedin", "github"} <= set(IKON)
    for nama, svg in IKON.items():
        assert svg.startswith("<svg"), nama
        assert "currentColor" in svg, (
            f"{nama} should inherit the surrounding text colour"
        )

    st = FakeStreamlit()
    render_footer(st)
    render_sidebar(st)
    rendered = " ".join(st.markdown_calls + st.sidebar.calls)
    assert "<svg" in rendered
    assert "LinkedIn ↗" not in rendered, "the arrow-and-text version was replaced"


def test_chart_palette_matches_the_theme():
    """
    Charts drawn in Streamlit's default palette against a custom theme look
    like a component someone forgot to style.
    """
    import tomllib

    from app.components import charts

    tema = tomllib.loads(
        (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))["theme"]
    assert charts.ACCENT.lower() in [c.lower() for c in tema["chartCategoricalColors"]]

    # Red/green is unreadable for a meaningful share of people.
    assert charts.WARN.lower() not in ("#ff0000", "#c0392b", "#e74c3c")
    assert charts.GOOD.lower() not in ("#00ff00", "#27ae60", "#2ecc71")


# ================================================ the two views must differ
#
# A toggle promising a different view and then changing almost nothing is worse
# than no toggle: it tells the visitor the platform has depth, then shows none.
# The switch existed on every page but only two pages acted on it.

def _hitung_elemen(at) -> int:
    """Roughly how much is on the page — expanders, code, captions, JSON."""
    return len(at.expander) + len(at.code) + len(at.caption) + len(at.json)


@needs_apptest
@needs_db
@pytest.mark.parametrize("page", [
    "start_here.py", "analytics.py", "scenario.py", "cost.py", "planning.py",
])
def test_technical_view_adds_substantially(page):
    """
    Each of these pages must show meaningfully more in the Technical view —
    metric names, SQL, lineage, test status, query proof.
    """
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    jumlah = {}
    for mode in ("HR Leader", "Technical"):
        at = AppTest.from_file(str(APP / "pages" / page), default_timeout=90)
        at.session_state["mode"] = mode
        at.run()
        assert not at.exception, f"{page} raised in {mode}: {at.exception}"
        jumlah[mode] = _hitung_elemen(at)

    tambahan = jumlah["Technical"] - jumlah["HR Leader"]
    assert tambahan >= 10, (
        f"{page}: Technical view adds only {tambahan} elements — "
        f"the toggle is promising more than it delivers"
    )


@needs_apptest
@needs_db
def test_ask_page_technical_view_exposes_the_machinery():
    """
    The flagship page. In Technical view a reviewer should be able to see
    every metric the answer used, how the question was classified, exactly
    what the model received, and how its output was checked.
    """
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "ask.py"), default_timeout=90)
    at.session_state["mode"] = "Technical"
    at.run()
    at.text_input[0].input("Who is at risk of leaving?").run()
    assert not at.exception

    judul = " ".join(e.label for e in at.expander).lower()
    for diharapkan in ("metrics behind this answer", "intent classification",
                       "what the model was given", "validation detail"):
        assert diharapkan in judul, f"Technical view is missing: {diharapkan}"


@needs_apptest
@needs_db
def test_hr_view_stays_uncluttered():
    """
    The other half of the promise. HR Leader must not carry SQL or lineage —
    if both views showed everything, the switch would again mean nothing.
    """
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "start_here.py"), default_timeout=90)
    at.session_state["mode"] = "HR Leader"
    at.run()

    teks = " ".join([c.value for c in at.caption] +
                    [e.label for e in at.expander])
    assert "SELECT" not in teks.upper()
    assert "Metrics ·" not in teks, "metric names belong to the Technical view"


def test_technical_component_reads_definitions_rather_than_restating_them():
    """
    The technical panel must not hold its own copy of any SQL. A second copy
    would drift, and then the page would be describing something the platform
    no longer does.
    """
    code = (APP / "components" / "technical.py").read_text(encoding="utf-8")
    bersih = _strip_strings_and_comments(code).upper()
    for pola in (r"\bSELECT\s+\w", r"\bFROM\s+\w+\."):
        assert not re.search(pola, bersih), (
            "technical.py must read metric SQL from the semantic layer, "
            "not contain any of its own"
        )


# ================================================================= filters
#
# The governing rule: a control that changes nothing must not be offered. A
# reader who selects a department and is shown organisation-wide figures has
# been misled by the interface, not by the data.

def test_filter_values_come_from_the_data():
    """Hard-coded filter options drift away from what the warehouse holds."""
    import app.services as S

    fn = getattr(S.dimension_values, "__wrapped__", S.dimension_values)
    dept = fn("department")
    assert len(dept) >= 10
    assert all(isinstance(d, str) and d for d in dept)


def test_metrics_declare_what_they_can_be_filtered_on():
    from backend.data_platform.semantic import METRICS

    berfilter = [n for n, m in METRICS.items() if m.filters]
    assert berfilter, "no metric declares a filter"

    for nama in berfilter:
        m = METRICS[nama]
        for d in m.filters:
            assert f"{{f_{d}}}" in m.sql, (
                f"{nama} declares a {d} filter but its SQL has no placeholder — "
                f"the filter would silently do nothing"
            )


def test_undeclared_filters_are_dropped_not_passed_through():
    """
    A caller must not be able to believe a figure responded to a filter it
    ignored.
    """
    import app.services as S

    assert S.respects_filter("headcount", {"department": "Data & AI"})
    assert not S.respects_filter("recruitment_funnel", {"department": "Data & AI"})
    assert S.respects_filter("recruitment_funnel", None)


@needs_db
def test_filtering_changes_the_figures():
    import os

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    from backend.data_platform.connection import ConnectionManager
    from backend.data_platform.semantic import semantic
    ConnectionManager.reset()

    sl = semantic()
    semua = sl.scalar("headcount")
    sebagian = sl.scalar("headcount", {"department": "Data & AI"})
    assert sebagian < semua, "the filter had no effect"
    assert sebagian > 0


@needs_db
def test_filter_rejects_values_not_in_the_dimension():
    """
    Whitelisted, not interpolated. An unknown value falls back to unfiltered
    rather than producing an empty result that looks like a real one.
    """
    import os

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    from backend.data_platform.connection import ConnectionManager
    from backend.data_platform.semantic import semantic
    ConnectionManager.reset()

    sl = semantic()
    semua = sl.scalar("headcount")

    assert sl.scalar("headcount", {"department": "No Such Department"}) == semua
    assert sl.scalar("headcount", {"department": "'; DROP TABLE x; --"}) == semua


@needs_db
def test_filtered_attrition_filters_its_denominator_too():
    """
    Regression: filtering exits without filtering headcount divided one
    department's departures by the whole organisation. The figure looked
    plausible and was wrong.

    The same denominator mistake had already been found and fixed at
    organisation level, and never at department level — the two metrics
    disagreed for the same department.
    """
    import os

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    from backend.data_platform.connection import ConnectionManager
    from backend.data_platform.semantic import semantic
    ConnectionManager.reset()

    sl = semantic()
    per_dept = dict(sl.series("attrition_by_department"))

    for d in list(per_dept)[:5]:
        lewat_filter = sl.scalar("voluntary_attrition", {"department": d})
        assert lewat_filter == pytest.approx(per_dept[d], abs=0.002), (
            f"{d}: filtered metric says {lewat_filter}, "
            f"the departmental metric says {per_dept[d]}"
        )


# ============================================================ page headers
def test_every_page_has_a_header():
    """
    A title alone tells a visitor where they are but not what they can get.
    Each page states the question it answers.
    """
    kecuali = {"start_here.py"}          # has its own hero block
    for p in PAGES:
        if p.name in kecuali:
            continue
        code = p.read_text(encoding="utf-8")
        assert "render_page_header(" in code, f"{p.name} has no page header"
        assert "st.title(" not in code, (
            f"{p.name} still uses a bare title — the header replaced it"
        )


def test_page_header_states_a_question_not_a_label():
    """The second line has to say something, not repeat the title."""
    import re

    for p in PAGES:
        code = p.read_text(encoding="utf-8")
        m = re.search(r'render_page_header\(\s*st,\s*"([^"]+)",\s*\n?\s*"([^"]+)"',
                      code)
        if not m:
            continue
        judul, pertanyaan = m.group(1), m.group(2)
        assert len(pertanyaan.split()) >= 8, (
            f"{p.name}: the description is too thin to be useful"
        )
        assert pertanyaan.lower() != judul.lower()


def test_brand_mark_inherits_the_theme():
    from app.components.filters import MARK

    assert MARK.startswith("<svg")
    assert "currentColor" in MARK, "the mark must take the theme colour"
    assert "<image" not in MARK and "http" not in MARK, "no external asset"


# ==================================================== period comparison
#
# A number without a comparison is decoration; a comparison that does not exist
# must not be invented. Both halves matter.

def test_comparison_only_where_history_exists():
    """
    Point-in-time snapshots have no previous period. An arrow beside one would
    imply a history the warehouse does not hold.
    """
    from app.components.kpi import RIWAYAT

    for m in ("headcount", "voluntary_attrition", "enps", "avg_salary"):
        assert m in RIWAYAT, f"{m} has a time series and should compare"

    for m in ("high_risk_count", "skill_gap_total", "succession_coverage",
              "attrition_cost_total"):
        assert m not in RIWAYAT, (
            f"{m} has no history in the warehouse — a delta would be invented"
        )


def test_history_series_actually_exist():
    """A mapping to a metric that does not exist would fail silently."""
    from backend.data_platform.semantic import METRICS
    from app.components.kpi import RIWAYAT

    for kpi, seri in RIWAYAT.items():
        assert seri in METRICS, f"{kpi} maps to unknown series {seri}"
        assert METRICS[seri].kind == "series", (
            f"{seri} is not a time series, so it cannot supply a comparison"
        )


@needs_db
def test_delta_reports_the_period_it_compares_against():
    """
    An arrow with no stated baseline is unreadable — "down 47" against what?
    """
    import os

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    from backend.data_platform.connection import ConnectionManager
    ConnectionManager.reset()

    from app.components.kpi import periode_sebelumnya

    delta, keterangan = periode_sebelumnya("headcount", "int")
    assert delta, "headcount has twelve quarters and should compare"
    assert delta[0] in "+-", "a delta must carry its sign"
    assert keterangan.startswith("vs "), "the baseline period must be named"


@needs_db
def test_no_delta_is_produced_without_history():
    import os

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    from backend.data_platform.connection import ConnectionManager
    ConnectionManager.reset()

    from app.components.kpi import periode_sebelumnya

    delta, _ = periode_sebelumnya("high_risk_count", "int")
    assert delta is None


def test_rising_is_not_always_good():
    """
    Streamlit colours a positive delta green by default — which congratulates
    the reader on rising attrition.
    """
    from app.components.kpi import KPI

    for m in ("voluntary_attrition", "high_risk_count", "attrition_cost_total",
              "avg_days_to_fill", "skill_gap_total"):
        assert KPI(label="x", value=1, metric=m).arah_terbalik, (
            f"an increase in {m} is not good news"
        )

    for m in ("headcount", "avg_salary", "internal_mobility"):
        assert not KPI(label="x", value=1, metric=m).arah_terbalik


def test_departmental_filter_suppresses_org_wide_comparison():
    """
    Showing an organisation-wide movement beside a departmental figure is a
    quiet mismatch of scope.
    """
    import app.services as S
    from app.components.kpi import periode_sebelumnya

    # attrition_monthly is published organisation-wide only
    assert not S.respects_filter("attrition_monthly", {"department": "Data & AI"})

    delta, keterangan = periode_sebelumnya(
        "voluntary_attrition", "pct", {"department": "Data & AI"})
    assert delta is None
    assert "departmental" in keterangan


# ================================================ charts that say something
#
# The failure these guard against is specific: a chart that looks informative
# and is not. Twelve identical bars, a flat line rendered as a steep climb, a
# table where every row is the same. Each conveys nothing while appearing to
# convey something, which is worse than an empty panel.

def test_narrow_ranges_are_detected():
    """
    Organisation health spans 58.6–61.7. Drawn from a zero baseline that is
    twelve indistinguishable bars.
    """
    from app.components.charts import rentang_sempit

    assert rentang_sempit([("a", 58.6), ("b", 60.1), ("c", 61.7)])
    assert rentang_sempit([("a", 0.609), ("b", 0.62), ("c", 0.633)])
    assert not rentang_sempit([("a", 68), ("b", 200), ("c", 382)])


def test_deviation_mode_centres_on_the_average():
    from app.components import charts

    fig = charts.bar_horizontal(
        [("a", 58.6), ("b", 60.1), ("c", 61.7)], deviation=True)
    assert fig is not None
    nilai = list(fig.data[0].x)
    assert min(nilai) < 0 < max(nilai), "deviation must straddle zero"
    # The real values stay available, so a hover still shows the measurement.
    assert 58.6 in list(fig.data[0].customdata)


def test_small_movements_are_described_not_just_drawn():
    """
    Plotly autoscales to the data, so 60.0 to 60.9 renders as a steep climb.
    The axis is not wrong; the reader simply cannot calibrate it unaided.
    """
    from app.components.charts import keterangan_pergerakan

    teks = keterangan_pergerakan(
        [("2022", 59.96), ("2023", 60.27), ("2024", 60.93)], (0, 100))
    assert "0–100 scale" in teks or "0-100 scale" in teks
    assert "zoomed" in teks


def test_succession_reports_depth_not_only_coverage():
    """
    Coverage is 100% for all 59 roles, so a chart of it is a row of identical
    bars. Depth separates a role with one successor from one with ninety-nine.
    """
    from backend.data_platform.semantic import METRICS

    assert "succession_depth_by_role" in METRICS
    m = METRICS["succession_depth_by_role"]
    assert m.kind == "series"
    assert "uninformative" in (m.catatan or "").lower()


@needs_db
def test_depth_actually_varies():
    import os

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    from backend.data_platform.connection import ConnectionManager
    from backend.data_platform.semantic import semantic
    ConnectionManager.reset()

    sl = semantic()
    cakupan = {v for _, v in sl.series("succession_by_role")}
    kedalaman = [v for _, v in sl.series("succession_depth_by_role")]

    assert len(cakupan) == 1, "coverage is uniform, which is why depth was added"
    assert max(kedalaman) > min(kedalaman) * 5, "depth should vary widely"


def test_candidate_list_includes_those_who_nearly_qualify():
    """
    Listing only perfect matches produces identical rows with nothing to act
    on. The useful names are the ones just short of the requirement.
    """
    import app.services as S

    fn = getattr(S.succession_candidates, "__wrapped__", S.succession_candidates)
    baris = fn("JR005")
    if not baris:
        pytest.skip("graph unavailable")

    status = {b["status"] for b in baris}
    assert "development needed" in status, (
        "near-misses are missing — the table has nothing actionable in it"
    )
    perlu = [b for b in baris if b["status"] == "development needed"]
    assert all(b["missing"] != "—" for b in perlu), (
        "a development row must name the skill that is missing"
    )


def test_no_kpi_is_permanently_empty():
    """
    A card that never populates should not be a card. Hierarchy depth sat as a
    dash with the note 'see org relationships' — the value was available all
    along.
    """
    code = (APP / "pages" / "analytics.py").read_text(encoding="utf-8")
    assert 'KPI("Hierarchy Depth", None' not in code


# ================================================== controls and arithmetic
#
# The failure here is subtle and serious: a control that displays one value and
# passes another. The calculation was right; the label was not, and only the
# label is visible.

def test_scenario_sliders_work_in_percentage_points():
    """
    Regression: the sliders held fractions (0.02) with a format string that
    appended a per-cent sign, so 0.02 displayed as "+0.0%" while the simulation
    correctly used +2.0%.
    """
    code = (APP / "pages" / "scenario.py").read_text(encoding="utf-8")

    assert 'format="%+.1f pp"' in code, (
        "the attrition slider must be labelled in percentage points"
    )
    assert "attrition_pp / 100" in code, (
        "conversion must happen once, so display and calculation cannot diverge"
    )
    assert 'format="%+.1f%%"' not in code, (
        "a fraction formatted as a percentage is the bug this replaced"
    )


@needs_apptest
@needs_db
@pytest.mark.parametrize("pp, harapan", [
    (-4.0, "9.1%"),
    (-2.0, "11.1%"),
    (0.0, "13.1%"),
    (2.0, "15.1%"),
])
def test_slider_position_matches_the_result(pp, harapan):
    """The number on the control and the number in the answer must agree."""
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "scenario.py"), default_timeout=120)
    at.session_state["mode"] = "HR Leader"
    at.run()
    at.slider[0].set_value(pp).run()
    assert not at.exception

    hasil = {m.label: m.value for m in at.metric}
    assert hasil.get("Attrition") == harapan, (
        f"slider at {pp:+} pp produced {hasil.get('Attrition')}, expected {harapan}"
    )


@needs_apptest
@needs_db
def test_kpi_label_follows_the_direction():
    """"Departures prevented: -168" reads as a fact about prevention."""
    import os
    from streamlit.testing.v1 import AppTest

    os.environ.setdefault("DUCKDB_PATH", str(DB))
    at = AppTest.from_file(str(APP / "pages" / "scenario.py"), default_timeout=120)
    at.session_state["mode"] = "HR Leader"
    at.run()
    at.slider[0].set_value(2.0).run()          # attrition rises

    label = [m.label for m in at.metric]
    assert "Additional departures" in label
    assert "Departures prevented" not in label

    nilai = {m.label: m.value for m in at.metric}
    assert not str(nilai["Additional departures"]).startswith("-"), (
        "the figure should be positive once the label carries the direction"
    )


def test_page_description_is_not_repeated():
    """The header states what a page answers; saying it twice is clutter."""
    for p in PAGES:
        code = p.read_text(encoding="utf-8")
        m = re.search(r'render_page_header\(\s*st,\s*"[^"]+",\s*\n?\s*"([^"]+)"',
                      code)
        if not m:
            continue
        kalimat = m.group(1)[:40]
        # Split after the call, not after its name — otherwise the call's own
        # arguments count as a repetition of themselves.
        sisa = code[m.end():]
        assert kalimat not in sisa, (
            f"{p.name}: the header description is repeated further down"
        )


def test_no_counts_that_go_stale_in_the_interface():
    """
    A figure that must be edited every time the work continues will spend most
    of its life wrong. The engineering log grows; the application is deployed
    less often.

    Counts belong in the README, which is read next to the thing it counts.
    They do not belong in the profile summary or the About page, which state
    what the project is rather than how much of it there is.
    """
    import re

    berkas = [APP / "config" / "profile.toml", APP / "pages" / "about.py"]
    angka = re.compile(
        r"\b(ten|eleven|twelve|twenty|thirty|forty|\d{1,3})\s+"
        r"(real\s+)?(bugs?|faults?|entries)\b", re.I)

    pelanggaran = []
    for f in berkas:
        teks = f.read_text(encoding="utf-8")
        # Comments explaining this rule necessarily mention the counts it
        # forbids. Third time a check has flagged its own documentation —
        # strip comments before reading anything as content.
        teks = re.sub(r"^\s*#[^\n]*", " ", teks, flags=re.M)
        for m in angka.finditer(teks):
            pelanggaran.append(f"{f.name}: '{m.group(0)}'")

    assert not pelanggaran, (
        "a count that will go stale appears in the interface: "
        + "; ".join(pelanggaran)
    )


def test_repository_links_point_at_the_right_repository():
    """
    A wrong clone URL in the README sends every visitor to a 404, and nothing
    in the application disagrees with it.
    """
    from app.components.profile import load_profile

    p = load_profile()
    for nama, url in {**p.links, **p.internal_links}.items():
        if "github" in url:
            assert "arbi-workforce" in url, f"{nama} points at the old name: {url}"
            assert "gitkurt450/helios" not in url

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "gitkurt450/helios" not in readme
