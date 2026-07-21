"""
ask.py — ask a question, get a traceable answer.

This is where the whole platform becomes visible in one screen: a question
becomes evidence, evidence becomes an answer, the answer is checked, and
options follow. Everything below the answer exists so a sceptical reader can
take it apart.
"""
from __future__ import annotations

import streamlit as st

from app.components.filters import render_page_header

from app.components.evidence_view import (
    render_answer,
    render_evidence_list,
    render_policy_evidence,
    render_supporting_charts,
    render_warnings,
)
from app.components.glossary import tooltip
from app.components.technical import panel, query_proof, raw
from app.config.settings import is_technical
from app.services import (
    ask,
    ask_orchestrated,
    decision_options,
    set_pending_question,
    take_pending_question,
)

render_page_header(
    st, "Ask a Question",
    "Answers built only from governed metrics and policy documents. Every figure carries a citation; anything unsupported is rejected.",
    ['46 metrics', '10 policy documents'],
)
st.caption(
    "Answers are built only from verified metrics. Every figure carries a "
    "citation, and any number the model cannot support is rejected."
)

# Questions grouped by what an HR practitioner would actually want to know.
# Each one maps to an intent the evidence engine can serve — asking something
# outside these areas produces an honest "not enough evidence" rather than a
# confident guess.
SUGGESTIONS = {
    "Retention": [
        "Who is at risk of leaving?",
        "Which departments have the highest attrition?",
        "What does turnover cost us?",
    ],
    "Hiring": [
        "Where do we lose candidates?",
        "Can we hire fast enough for our plan?",
    ],
    "Skills": [
        "What skills are we missing?",
        "Should we train or hire?",
    ],
    "People": [
        "Who could replace our managers?",
        "How healthy are our teams?",
    ],
    # Policy questions have no numeric answer. They are served from the
    # document index instead, which is worth showing explicitly — otherwise
    # nobody discovers the platform can do it.
    "Policy": [
        "What is our policy on promotion readiness?",
        "How should retention conversations be handled?",
        "What are the rules on working from another country?",
    ],
}

# ------------------------------------------------------------------ input
#
# Streamlit allows writing to a widget's key BEFORE the widget is created, and
# forbids it after. Both rules matter here:
#
#   - a suggestion button queues its text and reruns; on the next run the value
#     is placed in session state before the widget exists, which is legal
#   - `value=` is NOT passed, because it would overwrite whatever the visitor
#     typed on every rerun — which is exactly why pressing enter appeared to do
#     nothing at all
pending = take_pending_question()
if pending:
    st.session_state["question_input"] = pending

question = st.text_input(
    "Ask anything about this workforce",
    key="question_input",
    placeholder="e.g. Who is at risk of leaving?",
    label_visibility="collapsed",
)

if not question:
    st.markdown("###### Not sure what to ask? Try one of these")
    for kategori, daftar in SUGGESTIONS.items():
        st.caption(kategori.upper())
        kolom = st.columns(len(daftar))
        for col, q in zip(kolom, daftar):
            with col:
                if st.button(q, key=f"s_{q}", use_container_width=True):
                    # Queue rather than assign: the widget already exists on
                    # this run, so writing to its key now would raise.
                    set_pending_question(q)
                    st.rerun()
    st.stop()

# ----------------------------------------------------------------- answer
with st.spinner("Assembling evidence…"):
    hasil = ask_orchestrated(question)
    jawaban = hasil.jawaban if hasil else ask(question)

paket = getattr(jawaban, "paket", None)

if paket is None or getattr(paket, "kosong", True):
    st.warning(
        "There is not enough evidence to answer that. This platform only "
        "answers from governed metrics — it will not guess.",
        icon="⚠️",
    )
    st.markdown("###### Questions it can answer")
    for kategori, daftar in SUGGESTIONS.items():
        st.write(f"**{kategori}** — " + " · ".join(daftar))
    if st.button("Clear and start over"):
        set_pending_question("")
        st.rerun()
    if getattr(jawaban, "catatan", None):
        with st.expander("Technical detail"):
            for c in jawaban.catatan:
                st.code(c)
    st.stop()

render_answer(st, jawaban)

# ------------------------------------------------------------- critique
#
# Shown rather than used to rewrite the answer. A reader who can see the
# objection is better served than one handed a quietly corrected answer.
if hasil and not hasil.kritik.bersih:
    with st.container(border=True):
        st.markdown("**Worth questioning in this answer**")
        for t in hasil.kritik.temuan:
            st.caption(f"· {t}")
        st.caption(
            "These checks look at the reasoning, not the figures. The figures "
            "are verified separately."
        )

if hasil and hasil.rencana.majemuk:
    st.caption(
        "Read as more than one question — "
        + " · ".join(hasil.rencana.sub_pertanyaan)
    )

if hasil and hasil.catatan:
    for c in hasil.catatan:
        st.caption(c)

# Confidence is stated plainly rather than hidden in a tooltip: an answer built
# from partial evidence should look different from a complete one.
kolom = st.columns([2, 1, 1])
with kolom[0]:
    st.caption(f"Interpreted as: **{paket.maksud}**")
with kolom[1]:
    st.caption(f"Confidence · {paket.keyakinan:.0%}",
               help=tooltip("confidence"))
with kolom[2]:
    st.caption(f"Evidence · {len(paket.bukti)}", help=tooltip("evidence"))

st.markdown("---")

# ------------------------------------------------------- supporting charts
render_supporting_charts(st, paket)

# ------------------------------------------------------------- policies
render_policy_evidence(st, paket)

# -------------------------------------------------------------- breakdown
render_warnings(st, paket)
render_evidence_list(st, paket, technical=is_technical(st))

# ---------------------------------------------------------------- options
opsi = decision_options(question)
if opsi and opsi.get("opsi"):
    with st.expander(f"What could be done about it ({len(opsi['opsi'])} options)"):
        st.caption(
            "These are options with stated assumptions — not predictions. "
            "Each carries a confidence score derived from how well its "
            "assumptions are supported by this data."
        )
        st.markdown(f"**Situation.** {opsi['situasi']}")
        st.markdown("")

        for o in opsi["opsi"]:
            st.markdown(f"**[{o['kode']}] {o['judul']}** — confidence "
                        f"{o['keyakinan']:.0%}")
            st.write(o["tindakan"])
            st.caption(
                f"impact {o['dampak_tingkat']} · cost {o['biaya_relatif']} · "
                f"risk {o['risiko']} · horizon {o['horizon']}"
            )
            if o.get("asumsi"):
                with st.expander("Assumptions behind this option", expanded=False):
                    for a in o["asumsi"]:
                        st.write(f"- {a}")
            if o.get("catatan"):
                st.info(o["catatan"], icon="ℹ️")
            st.markdown("")

# ------------------------------------------------------------- technical
if is_technical(st):
    # Every metric the answer drew on, with its SQL and lineage.
    metrik = sorted({e.sumber for e in paket.bukti
                     if not e.sumber.startswith(("graf_", "funnel_"))})
    if metrik:
        panel(st, *metrik, judul=f"The {len(metrik)} metrics behind this answer")

    if hasil:
        raw(st, "Orchestration", hasil.as_dict())

    raw(st, "Intent classification", {
        "question": question,
        "interpreted_as": paket.maksud,
        "confidence": paket.keyakinan,
        "evidence_count": len(paket.bukti),
        "layers_used": paket.lapisan_terpakai,
        "unavailable": paket.sumber_tidak_tersedia,
    })

    with st.expander("What the model was given"):
        st.caption(
            "The language model sees only this. No database access, no SQL, "
            "no table names — which is what makes it possible to check every "
            "figure it produces."
        )
        st.code(paket.untuk_llm(), language="text")

    if getattr(jawaban, "catatan", None):
        with st.expander("System notes"):
            for c in jawaban.catatan:
                st.write(f"- {c}")

    if getattr(jawaban, "validasi", None):
        raw(st, "Validation detail", {
            "accepted": jawaban.layak,
            "citations_used": jawaban.validasi.sitasi_dipakai,
            "figures_checked": jawaban.validasi.angka_ditemukan,
            "untraceable_figures": jawaban.validasi.angka_tak_terlacak,
            "findings": [str(t) for t in jawaban.validasi.temuan],
        })

    st.caption(f"Provider · {getattr(jawaban, 'penyedia', 'unknown')}"
               + (f" ({jawaban.model})" if getattr(jawaban, "model", "") else ""))
    query_proof(st)
