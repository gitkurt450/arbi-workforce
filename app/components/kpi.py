"""
kpi.py — headline metric cards.

Three rules, each learned from watching dashboards mislead people:

  1. **A number without a comparison is decoration.** Where a previous period
     genuinely exists, show the movement.
  2. **A comparison that does not exist must not be invented.** Point-in-time
     snapshots have no previous period. An arrow beside one would imply a
     history the warehouse does not hold.
  3. **A missing number must look missing.** Rendering "0" or "-" where data is
     unavailable is worse than saying so.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.components.glossary import tooltip

# Which time series carries the history for a headline figure.
#
# Deliberately explicit rather than inferred: the comparison must be the SAME
# measure over time, not a different metric that happens to look similar. An
# earlier sketch paired attrition with exits-per-month, which move together but
# are not the same thing, and the delta would have been quietly wrong.
RIWAYAT: dict[str, str] = {
    "headcount": "headcount_trend",
    "voluntary_attrition": "attrition_monthly",
    "engagement_avg": "engagement_trend",
    "enps": "enps_trend",
    "avg_salary": "salary_trend",
    "internal_mobility": "internal_mobility_by_year",
}

# Figures where an increase is the unwelcome direction. Streamlit colours a
# positive delta green by default, which would congratulate the reader on
# rising attrition.
NAIK_ITU_BURUK = {
    "voluntary_attrition", "high_risk_count", "attrition_cost_total",
    "avg_days_to_fill", "skill_gap_total", "open_requisitions",
}


@dataclass
class KPI:
    label: str
    value: object
    delta: str | None = None
    help_term: str = ""          # glossary key, if the term needs explaining
    note: str = ""               # small print under the value
    fmt: str = "auto"            # auto | int | pct | eur | float
    metric: str = ""             # enables the period comparison
    delta_buruk: bool | None = None

    def formatted(self) -> str:
        v = self.value
        if v is None:
            return "—"
        if self.fmt == "pct" or (self.fmt == "auto" and isinstance(v, float) and 0 < v <= 1):
            return f"{v:.1%}"
        if self.fmt == "eur":
            return f"€{v:,.0f}" if abs(v) < 1_000_000 else f"€{v / 1_000_000:,.1f}M"
        if self.fmt == "int" or isinstance(v, int):
            return f"{v:,}"
        if isinstance(v, float):
            return f"{v:,.2f}"
        return str(v)

    @property
    def unavailable(self) -> bool:
        return self.value is None

    @property
    def arah_terbalik(self) -> bool:
        if self.delta_buruk is not None:
            return self.delta_buruk
        return self.metric in NAIK_ITU_BURUK


# ------------------------------------------------------------- comparison
def _format_delta(sekarang: float, sebelum: float, fmt: str) -> str:
    selisih = sekarang - sebelum
    if fmt == "pct" or (fmt == "auto" and 0 < abs(sekarang) <= 1):
        return f"{selisih:+.1%}"
    if fmt == "eur":
        return (f"€{selisih:+,.0f}" if abs(selisih) < 1_000_000
                else f"€{selisih / 1_000_000:+,.1f}M")
    if abs(selisih) >= 100 or float(selisih).is_integer():
        return f"{selisih:+,.0f}"
    return f"{selisih:+,.2f}"


def periode_sebelumnya(metric: str, fmt: str = "auto",
                       filters: dict | None = None) -> tuple[str | None, str]:
    """
    Movement against the previous period, and what that period was.

    Returns (delta, caption). Both are empty when no history exists — which is
    the common case, and must stay visible rather than being filled in.

    A department filter suppresses the comparison for series that are only
    published organisation-wide. Showing an organisation-wide movement beside a
    departmental figure would be a quiet mismatch of scope.
    """
    seri_nama = RIWAYAT.get(metric)
    if not seri_nama:
        return None, ""

    from app.services import respects_filter, series

    if filters and not respects_filter(seri_nama, filters):
        return None, "no departmental history for this measure"

    data = series(seri_nama, filters)
    if len(data) < 2:
        return None, ""

    (label_sebelum, sebelum), (_, sekarang) = data[-2], data[-1]
    if sebelum in (None, 0) or sekarang is None:
        return None, ""

    from app.components.charts import _rapikan_periode
    return (_format_delta(float(sekarang), float(sebelum), fmt),
            f"vs {_rapikan_periode(str(label_sebelum))}")


def with_comparison(k: KPI, filters: dict | None = None) -> KPI:
    """Attach a period comparison to a card, where one genuinely exists."""
    if k.delta or not k.metric or k.value is None:
        return k
    delta, keterangan = periode_sebelumnya(k.metric, k.fmt, filters)
    if delta:
        k.delta = delta
        if not k.note:
            k.note = keterangan
    elif keterangan and not k.note:
        k.note = keterangan
    return k


# ---------------------------------------------------------------- render
def render_row(st, kpis: list[KPI], filters: dict | None = None,
               compare: bool = True) -> None:
    """Render KPIs across evenly sized columns."""
    if not kpis:
        return

    cols = st.columns(len(kpis))
    for col, k in zip(cols, kpis):
        if compare:
            k = with_comparison(k, filters)
        with col:
            st.metric(
                label=k.label,
                value=k.formatted(),
                delta=k.delta,
                delta_color="inverse" if k.arah_terbalik else "normal",
                help=tooltip(k.help_term) if k.help_term else None,
            )
            if k.note:
                st.caption(k.note)
            elif k.unavailable:
                st.caption("not available — see Data Trust")
