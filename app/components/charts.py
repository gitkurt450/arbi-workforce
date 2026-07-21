"""
charts.py — Plotly figures built from evidence, never from fresh queries.

WHY THIS CONSTRAINT MATTERS

Charts are built from `Evidence.nilai` — the same object the answer cites. If a
chart ran its own query, it could disagree with the sentence above it, and the
reader would have no way to know which was right.

Every figure therefore carries the citation of the evidence it was drawn from,
and its additivity warning travels with it rather than being collected at the
bottom of the page where nobody reads it.
"""
from __future__ import annotations

from typing import Any

import re

import plotly.graph_objects as go

# Matched to .streamlit/config.toml. Colour carries meaning here — above or
# below a reference line, measured versus predicted — so the palette stays
# narrow and desaturated. A chart that shouts competes with the number it is
# supposed to explain.
#
# Terracotta rather than red, slate rather than green: the pair stays
# distinguishable in greyscale and for readers with colour vision deficiency,
# which red/green does not.
INK = "#22252A"
MUTED = "#8A857D"
ACCENT = "#2C4A6E"       # slate navy, the theme accent
WARN = "#A8574B"         # terracotta
GOOD = "#5B7B6F"         # sage
GRID = "rgba(34,37,42,.08)"


def _layout(fig: go.Figure, height: int = 320, title: str = "") -> go.Figure:
    fig.update_layout(
        height=height,
        title=dict(text=title, font=dict(size=14)) if title else None,
        margin=dict(l=10, r=10, t=40 if title else 10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(size=12),
        showlegend=False,
        xaxis=dict(gridcolor=GRID, zerolinecolor=GRID),
        yaxis=dict(gridcolor=GRID, zerolinecolor=GRID),
    )
    return fig


# Period labels arrive in several shapes depending on the source: a date from
# a forecast table, a timestamp string from a monthly aggregate, a plain year.
# Left alone they render as "2025-04-01 00:00:00+00:00", which is unreadable on
# an axis and tells the reader nothing they need.
BULAN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
         "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _rapikan_periode(teks: str) -> str:
    """Shorten a date-like label to something an axis can carry."""
    t = str(teks).strip()

    # already short enough: "Q2-24", "2024", "Jan-23"
    if len(t) <= 8 and not t[:4].isdigit() or len(t) == 4:
        return t

    m = re.match(r"^(\d{4})-(\d{2})(?:-(\d{2}))?", t)
    if not m:
        return t
    tahun, bulan, hari = m.group(1), int(m.group(2)), m.group(3)

    # a quarter start reads better as a quarter
    if hari in (None, "01") and bulan in (1, 4, 7, 10):
        return f"Q{(bulan - 1) // 3 + 1}-{tahun[2:]}"
    return f"{BULAN[bulan - 1]}-{tahun[2:]}"


def _pairs(nilai: Any, rapikan: bool = False) -> tuple[list, list]:
    """Split a series of (label, value) pairs into two lists."""
    if not isinstance(nilai, list) or not nilai:
        return [], []
    label, value = [], []
    for item in nilai:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            teks = str(item[0])
            label.append(_rapikan_periode(teks) if rapikan else teks)
            value.append(item[1])
    return label, value


# ---------------------------------------------------------------- builders
# Below this, bars drawn from a zero baseline are visually indistinguishable.
# Organisation health spans 58.6-61.7 — a 5% spread that renders as twelve
# identical bars, telling the reader nothing while appearing to tell them
# something.
AMBANG_RENTANG_SEMPIT = 0.15


def rentang_sempit(nilai: Any) -> bool:
    """True when the values differ too little to show as bars from zero."""
    _, v = _pairs(nilai)
    angka = [x for x in v if isinstance(x, (int, float))]
    if len(angka) < 3:
        return False
    lo, hi = min(angka), max(angka)
    return hi > 0 and (hi - lo) / abs(hi) < AMBANG_RENTANG_SEMPIT


def bar_horizontal(nilai: Any, *, title: str = "", top: int = 12,
                   reference: float | None = None,
                   above_is_bad: bool = True,
                   deviation: bool = False) -> go.Figure | None:
    """
    Ranked comparison across categories.

    A reference line — usually the company average — turns a list of numbers
    into a judgement: which units sit the wrong side of it.

    `deviation` plots the distance from the average rather than the value
    itself. Necessary when values cluster: bars from a zero baseline cannot
    show a 5% spread, and truncating the axis instead would exaggerate it.
    Plotting the difference makes the comparison explicit rather than implied.
    """
    label, value = _pairs(nilai)
    if not label:
        return None

    pasangan = sorted(zip(label, value), key=lambda x: x[1] or 0, reverse=True)[:top]
    label = [p[0] for p in pasangan][::-1]
    value = [p[1] for p in pasangan][::-1]

    asli = list(value)
    rata = None
    if deviation:
        angka = [v for v in value if isinstance(v, (int, float))]
        rata = sum(angka) / len(angka) if angka else 0
        value = [(v - rata) if isinstance(v, (int, float)) else v for v in value]

    if deviation:
        warna = [(WARN if (v < 0) == (not above_is_bad) else ACCENT) for v in value]
    elif reference is not None:
        warna = [(WARN if (v > reference) == above_is_bad else ACCENT) for v in value]
    else:
        warna = [ACCENT] * len(value)

    fig = go.Figure(go.Bar(
        x=value, y=label, orientation="h", marker_color=warna,
        customdata=asli,
        hovertemplate=("%{y}: %{customdata} (%{x:+.3g} vs average)<extra></extra>"
                       if deviation else "%{y}: %{x}<extra></extra>"),
    ))
    if deviation:
        fig.add_vline(x=0, line_color=MUTED, line_width=1,
                      annotation_text=f"average {rata:,.3g}",
                      annotation_position="top")
    elif reference is not None:
        fig.add_vline(x=reference, line_dash="dot", line_color=MUTED,
                      annotation_text="average", annotation_position="top")
    return _layout(fig, height=max(240, 26 * len(label) + 80), title=title)


def line_trend(nilai: Any, *, title: str = "", forecast_from: int | None = None,
               lower: list | None = None, upper: list | None = None,
               recent: int | None = None) -> go.Figure | None:
    """
    A measure over time.

    Where a forecast follows actuals, the line becomes dashed and a confidence
    band is shaded — so the reader can see where measurement ends and
    projection begins without being told.
    """
    label, value = _pairs(nilai, rapikan=True)
    if not label:
        return None

    # Long histories bury the recent shape. Where a caller knows only the last
    # few periods are decision-relevant, trim rather than compress.
    if recent and len(label) > recent:
        dibuang = len(label) - recent
        label, value = label[-recent:], value[-recent:]
        if forecast_from is not None:
            forecast_from = max(0, forecast_from - dibuang)

    fig = go.Figure()

    if forecast_from is None or forecast_from >= len(label):
        fig.add_trace(go.Scatter(x=label, y=value, mode="lines+markers",
                                 line=dict(color=ACCENT, width=2),
                                 marker=dict(size=5),
                                 hovertemplate="%{x}: %{y}<extra></extra>"))
    else:
        fig.add_trace(go.Scatter(
            x=label[:forecast_from + 1], y=value[:forecast_from + 1],
            mode="lines+markers", line=dict(color=ACCENT, width=2),
            marker=dict(size=5), name="actual",
            hovertemplate="%{x}: %{y}<extra></extra>"))
        fig.add_trace(go.Scatter(
            x=label[forecast_from:], y=value[forecast_from:],
            mode="lines+markers", line=dict(color=ACCENT, width=2, dash="dash"),
            marker=dict(size=5, symbol="circle-open"), name="forecast",
            hovertemplate="%{x}: %{y} (forecast)<extra></extra>"))

        if lower and upper:
            x_band = label[forecast_from:]
            fig.add_trace(go.Scatter(
                x=x_band + x_band[::-1],
                y=list(upper) + list(lower)[::-1],
                fill="toself", fillcolor="rgba(41,128,185,.12)",
                line=dict(width=0), hoverinfo="skip", showlegend=False))

    # Period labels are categories, not numbers. Without this a year axis
    # renders midpoints such as "2,025.5", which do not exist.
    fig.update_xaxes(type="category")

    # With many periods, showing every tick turns the axis into a smear.
    if len(label) > 14:
        fig.update_xaxes(tickmode="array",
                         tickvals=label[::max(1, len(label) // 8)])
    return _layout(fig, title=title)


def funnel(nilai: Any, *, title: str = "") -> go.Figure | None:
    """
    Stages that narrow.

    Conversion between stages is shown on the bars, because the drop is the
    finding — not the absolute counts.
    """
    label, value = _pairs(nilai)
    if not label:
        return None

    teks = []
    for i, v in enumerate(value):
        if i == 0:
            teks.append(f"{v:,}")
        else:
            sebelum = value[i - 1] or 1
            teks.append(f"{v:,}  ({v / sebelum:.0%})")

    fig = go.Figure(go.Funnel(
        y=label, x=value, text=teks, textposition="inside",
        marker=dict(color=[ACCENT] * len(value)),
        connector=dict(line=dict(color=MUTED, width=1)),
        hovertemplate="%{y}: %{x}<extra></extra>",
    ))
    return _layout(fig, height=max(260, 46 * len(label) + 60), title=title)


def scatter(x: list, y: list, *, labels: list | None = None, title: str = "",
            x_title: str = "", y_title: str = "",
            annotation: str = "") -> go.Figure | None:
    """
    Two measures against each other.

    Used here mainly to show a relationship that is *not* there — a scatter
    with no visible pattern communicates "no correlation" far faster than a
    coefficient does.
    """
    if not x or not y:
        return None

    fig = go.Figure(go.Scatter(
        x=x, y=y, mode="markers",
        marker=dict(size=9, color=ACCENT, opacity=.7,
                    line=dict(width=1, color="white")),
        text=labels or None,
        hovertemplate=("%{text}<br>%{xaxis.title.text}: %{x}"
                       "<br>%{yaxis.title.text}: %{y}<extra></extra>"
                       if labels else "%{x}, %{y}<extra></extra>"),
    ))
    fig.update_layout(xaxis_title=x_title, yaxis_title=y_title)
    if annotation:
        fig.add_annotation(text=annotation, xref="paper", yref="paper",
                           x=.5, y=1.06, showarrow=False,
                           font=dict(size=12, color=MUTED))
    return _layout(fig, height=340, title=title)


def slope(before: Any, after: Any, *, title: str = "", top: int = 8,
          before_label: str = "now", after_label: str = "required") -> go.Figure | None:
    """
    Two states, one line each — good for readiness gaps.

    Steeper slope means a larger gap; the eye finds the worst cases without
    reading any numbers.
    """
    b_label, b_val = _pairs(before)
    a_label, a_val = _pairs(after)
    if not b_label or not a_label:
        return None

    peta_a = dict(zip(a_label, a_val))
    baris = [(l, v, peta_a[l]) for l, v in zip(b_label, b_val) if l in peta_a]
    baris.sort(key=lambda r: (r[2] or 0) - (r[1] or 0), reverse=True)
    baris = baris[:top]
    if not baris:
        return None

    fig = go.Figure()
    for nama, v1, v2 in baris:
        fig.add_trace(go.Scatter(
            x=[before_label, after_label], y=[v1, v2], mode="lines+markers+text",
            line=dict(color=WARN if v2 > v1 else GOOD, width=2),
            marker=dict(size=7),
            text=[nama, ""], textposition="middle left",
            hovertemplate=f"{nama}: %{{y}}<extra></extra>",
        ))
    return _layout(fig, height=max(300, 34 * len(baris) + 80), title=title)


def bar_with_ratio(nilai: Any, ratio: Any, *, title: str = "", top: int = 10,
                   bar_name: str = "total", ratio_name: str = "rate") -> go.Figure | None:
    """
    Absolute size and relative intensity together.

    Necessary when the two disagree — a skill can have the largest total gap
    while another has the most acute shortfall.
    """
    label, value = _pairs(nilai)
    r_label, r_val = _pairs(ratio)
    if not label:
        return None

    peta_r = dict(zip(r_label, r_val))
    pasangan = sorted(zip(label, value), key=lambda x: x[1] or 0, reverse=True)[:top]
    label = [p[0] for p in pasangan]
    value = [p[1] for p in pasangan]
    rasio = [peta_r.get(l) for l in label]

    fig = go.Figure()
    fig.add_trace(go.Bar(x=label, y=value, marker_color=ACCENT, name=bar_name,
                         hovertemplate="%{x}: %{y}<extra></extra>"))
    if any(r is not None for r in rasio):
        fig.add_trace(go.Scatter(
            x=label, y=rasio, mode="markers", yaxis="y2", name=ratio_name,
            marker=dict(size=11, color=WARN, symbol="diamond"),
            hovertemplate="%{x}: %{y:.0%}<extra></extra>"))
        fig.update_layout(
            yaxis2=dict(overlaying="y", side="right", showgrid=False,
                        tickformat=".0%"),
            showlegend=True,
            legend=dict(orientation="h", y=1.12, x=0),
        )
    fig.update_xaxes(tickangle=-30)
    return _layout(fig, height=360, title=title)


def heatmap(rows: list[str], cols: list[str], values: list[list],
            *, title: str = "") -> go.Figure | None:
    """Categories against dimensions — useful for spotting a weak unit quickly."""
    if not rows or not cols:
        return None
    fig = go.Figure(go.Heatmap(
        z=values, x=cols, y=rows, colorscale="RdYlGn",
        hovertemplate="%{y} · %{x}: %{z}<extra></extra>",
        colorbar=dict(thickness=10),
    ))
    return _layout(fig, height=max(280, 24 * len(rows) + 80), title=title)


# ------------------------------------------------------- evidence dispatch
def from_evidence(e) -> go.Figure | None:
    """
    Choose a chart for a piece of evidence based on its shape and grain.

    Returns None when a chart would add nothing — a scalar needs a number, not
    a picture.
    """
    if getattr(e, "jenis", "") != "seri" or not isinstance(e.nilai, list):
        return None
    if len(e.nilai) < 2:
        return None

    grain = (getattr(e, "grain", "") or "").lower()
    sumber = (getattr(e, "sumber", "") or "").lower()

    if "funnel" in sumber or "funnel" in grain:
        return funnel(e.nilai, title=e.pernyataan)
    if any(k in grain for k in ("bulan", "kuartal", "tahun")):
        return line_trend(e.nilai, title=e.pernyataan)
    return bar_horizontal(e.nilai, title=e.pernyataan)


def keterangan_pergerakan(nilai: Any, skala: tuple[float, float] | None = None) -> str:
    """
    Describe how much a series actually moved.

    Plotly autoscales the y-axis to the data, which is right for reading detail
    and misleading for judging magnitude: engagement moving from 60.0 to 60.9
    renders as a steep climb. The axis is not wrong — the reader simply has no
    way to calibrate it without being told the scale.
    """
    _, v = _pairs(nilai)
    angka = [x for x in v if isinstance(x, (int, float))]
    if len(angka) < 2:
        return ""

    gerak = angka[-1] - angka[0]
    teks = f"Moved {gerak:+.3g} in total, from {angka[0]:.3g} to {angka[-1]:.3g}"
    if skala:
        lo, hi = skala
        teks += f" — on a {lo:g}–{hi:g} scale"
        rentang = hi - lo
        if rentang and abs(gerak) / rentang < 0.05:
            teks += (". The vertical axis is zoomed to the data, so a small "
                     "movement fills the chart")
    return teks + "."
