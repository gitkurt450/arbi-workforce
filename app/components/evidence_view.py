"""
evidence_view.py — render an evidence package.

The layout follows a deliberate order: the answer, then the charts that
support it, then the raw evidence, then where it all came from. A reader who
stops after the first block still gets something true; a reader who continues
can check every claim.
"""
from __future__ import annotations

from app.components import charts
from app.components.glossary import tooltip

LAYER_LABEL = {
    "mart": "measured",
    "ml": "prediction",
    "graph": "org relationships",
    "dokumen": "policy document",
    "turunan": "derived",
}


def _layer_caption(e) -> str:
    lapisan = LAYER_LABEL.get(getattr(e, "lapisan", ""), getattr(e, "lapisan", ""))
    bagian = [f"source: {lapisan}"]
    if getattr(e, "grain", ""):
        bagian.append(f"grain: {e.grain}")
    if getattr(e, "aditivitas", "") == "non-additive":
        bagian.append("non-additive")
    return " · ".join(bagian)


def render_answer(st, jawaban) -> None:
    """The narrative answer, with its validation verdict."""
    st.markdown("#### Answer")
    st.markdown(jawaban.teks)

    v = getattr(jawaban, "validasi", None)
    if v is None:
        return

    if jawaban.layak:
        st.success(
            f"Validated · {len(v.sitasi_dipakai)} citations · "
            f"{v.angka_ditemukan} figures checked against evidence",
            icon="✅",
        )
    else:
        pesan = "This answer was rejected."
        if v.angka_tak_terlacak:
            pesan += (" It contains figures not present in the evidence: "
                      + ", ".join(v.angka_tak_terlacak))
        st.error(pesan, icon="⚠️")
        with st.expander("Why it was rejected"):
            for t in v.temuan:
                st.write(f"- {t}")


def render_supporting_charts(st, paket, max_charts: int = 4) -> int:
    """
    Charts drawn from the cited evidence — not from fresh queries.

    Only evidence the answer actually used appears here. A question about
    retention does not produce a compensation chart to fill space.
    """
    seri = [e for e in paket.bukti
            if getattr(e, "jenis", "") == "seri" and isinstance(e.nilai, list)
            and len(e.nilai) >= 2]
    if not seri:
        return 0

    st.markdown("#### Supporting charts")
    dipakai = 0
    for baris in range(0, min(len(seri), max_charts), 2):
        kolom = st.columns(2)
        for col, e in zip(kolom, seri[baris:baris + 2]):
            fig = charts.from_evidence(e)
            if fig is None:
                continue
            with col:
                st.plotly_chart(fig, use_container_width=True,
                                key=f"chart_{e.id}_{baris}")
                st.caption(f"{e.sitasi} · {_layer_caption(e)}")
                if getattr(e, "catatan", ""):
                    st.caption(f"⚠ {e.catatan}")
            dipakai += 1
    return dipakai


def render_policy_evidence(st, paket) -> int:
    """
    Policy quotations, kept apart from the figures.

    Separate because they answer a different question: the numbers show what
    happened, the policy shows what was supposed to. Presenting them in one
    list blurs that, and blurring it is how a fictional document starts looking
    like a fact.
    """
    dokumen = [e for e in paket.bukti if getattr(e, "lapisan", "") == "dokumen"]
    if not dokumen:
        return 0

    st.markdown("#### What the policies say")
    st.warning(
        "These documents are **fictional** — written for this demo dataset. "
        "They describe no real organisation and carry no legal weight.",
        icon="📄",
    )

    for e in dokumen:
        judul = e.pernyataan.removeprefix("Policy: ")
        with st.expander(f"{judul}  ·  {e.sitasi}"):
            st.markdown(str(e.nilai))
            st.caption(
                f"Source · `{e.berkas_asal[0] if e.berkas_asal else 'unknown'}`"
                f"  ·  confidence {e.keyakinan:.0%}"
            )
            if getattr(e, "catatan", ""):
                st.caption(e.catatan)
    return len(dokumen)


def render_evidence_list(st, paket, technical: bool = False) -> None:
    """Every piece of evidence, with provenance."""
    angka = [e for e in paket.bukti if getattr(e, "lapisan", "") != "dokumen"]
    with st.expander(f"Evidence ({len(angka)})", expanded=False):
        st.caption(tooltip("evidence"))
        for e in angka:
            nilai = e.nilai
            if isinstance(nilai, list):
                tampil = f"{len(nilai)} rows"
            elif isinstance(nilai, float) and 0 < nilai <= 1:
                tampil = f"{nilai:.1%}"
            elif isinstance(nilai, (int, float)):
                tampil = f"{nilai:,}"
            else:
                tampil = str(nilai)

            st.markdown(f"**{e.id}** · {e.pernyataan} — `{tampil}`")
            st.caption(_layer_caption(e))

            if getattr(e, "catatan", ""):
                st.caption(f"⚠ {e.catatan}")

            if technical:
                rincian = []
                if getattr(e, "kualitas", ""):
                    rincian.append(f"quality: {e.kualitas}")
                if getattr(e, "berkas_asal", ()):
                    rincian.append("from: " + ", ".join(e.berkas_asal[:3]))
                rincian.append(f"metric: `{e.sumber}`")
                st.caption(" · ".join(rincian))
            st.markdown("")

    if paket.sumber_tidak_tersedia:
        with st.expander(f"Unavailable sources ({len(paket.sumber_tidak_tersedia)})"):
            st.caption(
                "These were expected but could not be read. The answer above is "
                "built from incomplete evidence — which is why its confidence "
                "score is lower."
            )
            for s in paket.sumber_tidak_tersedia:
                st.write(f"- {s}")


def render_warnings(st, paket) -> None:
    """Usage warnings that travelled up from the metric definitions."""
    if not paket.peringatan:
        return
    with st.expander(f"How to read these numbers ({len(paket.peringatan)})"):
        st.caption(
            "These notes come from the metric definitions themselves, not from "
            "the answer — they apply however the number is used."
        )
        for w in paket.peringatan:
            st.write(f"- {w}")
