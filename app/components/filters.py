"""
filters.py — dashboard filters and page headers.

TWO RULES FOR FILTERS

**A filter that does nothing must not appear.** Offering a department selector
beside a figure that ignores it is worse than offering nothing: the reader
believes they are looking at one department and are shown the whole
organisation. Each control is drawn only where the metrics beneath it declare
they can be filtered.

**What is excluded must be visible.** When a filter is active, the page says so
and says what it covers — 266 of 3,360 people, not a quiet subset.

PAGE HEADERS

Every page opens with the same three things: what it answers, what it is
currently showing, and where the numbers came from. That is more useful than a
logo, and it removes the empty band that used to sit under each title.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.components.profile import IKON, load_brand

# Keys are shared across pages, so a department chosen on one tab is still
# chosen on the next. Losing the selection on every navigation is a small
# annoyance that compounds quickly.
KUNCI_DEPARTEMEN = "filter_department"
KUNCI_LOKASI = "filter_location"
KUNCI_PERIODE = "filter_period"

SEMUA = "All"


# ---------------------------------------------------------------- header
_HEADER_CSS = """
<style>
.arbi-pagehead {
    display: flex; align-items: flex-start; gap: .9rem;
    padding: .1rem 0 1.1rem 0; margin-bottom: 1.2rem;
    border-bottom: 1px solid rgba(128,128,128,.18);
}
.arbi-mark {
    width: 34px; height: 34px; flex-shrink: 0; opacity: .85; margin-top: .15rem;
}
.arbi-pagehead h2 {
    font-size: 1.5rem; margin: 0 0 .2rem 0; letter-spacing: -.01em;
}
.arbi-pagehead .arbi-q {
    font-size: .95rem; opacity: .78; margin: 0 0 .5rem 0; max-width: 66ch;
}
.arbi-pagehead .arbi-meta {
    font-size: .78rem; opacity: .55; margin: 0;
    display: flex; gap: 1.1rem; flex-wrap: wrap;
}
.arbi-pagehead .arbi-meta strong { font-weight: 600; opacity: .85; }
</style>
"""

# A wordmark rather than a picture: four bars of unequal height, which is what
# every chart in this application is made of. Drawn with currentColor so it
# takes the theme rather than sitting on top of it.
MARK = (
    '<svg class="arbi-mark" viewBox="0 0 32 32" fill="none" '
    'stroke="currentColor" stroke-width="2.4" stroke-linecap="round" '
    'aria-hidden="true">'
    '<path d="M5 26V14"/><path d="M13 26V7"/>'
    '<path d="M21 26V18"/><path d="M29 26V11"/>'
    '</svg>'
)


@dataclass
class Ringkasan:
    """What the header reports about the current view."""
    baris: list[str]

    def html(self) -> str:
        return " ".join(f"<span>{b}</span>" for b in self.baris)


def render_page_header(st, judul: str, pertanyaan: str,
                       meta: list[str] | None = None) -> None:
    """
    The band at the top of every page.

    `pertanyaan` states what the page answers, in one sentence. A title alone
    tells a visitor where they are but not what they can get.
    """
    brand = load_brand()
    bagian = list(meta or [])
    bagian.append(f"<strong>{brand.short}</strong>")

    st.markdown(
        _HEADER_CSS +
        f'<div class="arbi-pagehead">{MARK}<div>'
        f'<h2>{judul}</h2>'
        f'<p class="arbi-q">{pertanyaan}</p>'
        f'<p class="arbi-meta">{Ringkasan(bagian).html()}</p>'
        f'</div></div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------- filters
def _nilai(dimensi: str) -> list[str]:
    from app.services import dimension_values
    return dimension_values(dimensi)


def aktif(st) -> dict[str, str]:
    """The filters currently selected, as the semantic layer expects them."""
    keluar: dict[str, str] = {}
    for dimensi, kunci in (("department", KUNCI_DEPARTEMEN),
                           ("location", KUNCI_LOKASI)):
        nilai = st.session_state.get(kunci, SEMUA)
        if nilai and nilai != SEMUA:
            keluar[dimensi] = nilai
    return keluar


def periode_aktif(st) -> str | None:
    nilai = st.session_state.get(KUNCI_PERIODE, SEMUA)
    return None if nilai == SEMUA else nilai


def render_filters(st, *, department: bool = True, location: bool = False,
                   period: list[str] | None = None) -> dict[str, str]:
    """
    Draw the filter row and return the active selection.

    Each control is drawn only when the caller says the metrics on that page
    support it. A page that cannot filter by location does not show a location
    selector.
    """
    kolom = st.columns([1, 1, 1, 2])
    i = 0

    if department:
        with kolom[i]:
            pilihan = [SEMUA] + _nilai("department")
            st.selectbox("Department", pilihan, key=KUNCI_DEPARTEMEN,
                         help="Applies to the figures on this page that "
                              "support it. Anything organisation-wide is "
                              "labelled as such.")
        i += 1

    if location:
        with kolom[i]:
            st.selectbox("Location", [SEMUA] + _nilai("location"),
                         key=KUNCI_LOKASI)
        i += 1

    if period:
        with kolom[i]:
            st.selectbox("Period", [SEMUA] + list(period), key=KUNCI_PERIODE,
                         help="Applies to time series only. Point-in-time "
                              "figures are unaffected.")

    return aktif(st)


def render_filter_summary(st, filters: dict[str, str],
                          tercakup: int | None = None,
                          total: int | None = None) -> None:
    """
    State plainly what the current view covers.

    A filtered dashboard that looks identical to an unfiltered one is how a
    reader ends up quoting a departmental figure as an organisational one.
    """
    if not filters:
        return

    bagian = [f"**{v}**" for v in filters.values()]
    pesan = "Filtered to " + " · ".join(bagian)

    if tercakup is not None and total:
        pesan += f" — {tercakup:,} of {total:,} people ({tercakup / total:.0%})"

    pesan += (
        "\n\nFigures that cannot be filtered are marked *organisation-wide*."
    )
    st.info(pesan, icon="🔎")


def label_organisasi(st, filters: dict[str, str]) -> str:
    """Caption for a figure that ignores the current filter."""
    return "organisation-wide — this figure cannot be filtered" if filters else ""


def saring_seri(seri: list[tuple], periode: str | None) -> list[tuple]:
    """
    Trim a time series to a chosen period.

    Applied to the returned series rather than pushed into SQL: the labels
    already carry the period, and filtering here keeps the metric definition
    single.
    """
    if not periode or not seri:
        return seri
    return [(l, v) for l, v in seri if str(periode) in str(l)] or seri


def tahun_tersedia(seri: list[tuple]) -> list[str]:
    """Distinct years present in a series, newest first."""
    tahun = set()
    for label, _ in seri:
        teks = str(label)
        for potong in (teks[:4], teks[-2:]):
            if potong.isdigit() and len(potong) == 4:
                tahun.add(potong)
    return sorted(tahun, reverse=True)
