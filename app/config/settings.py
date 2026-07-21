"""
settings.py — application configuration.

Deliberately thin. Anything that belongs to the data platform lives in
backend/config/settings.py; this file only holds choices that affect how the
application presents itself.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


# Two audiences, one source of data. The difference is presentation order and
# how much machinery is exposed — never different numbers.
MODE_HR = "HR Leader"
MODE_TECH = "Technical"
MODES = [MODE_HR, MODE_TECH]


@dataclass(frozen=True)
class AppSettings:
    page_title: str = "ARBI Workforce Intelligence"
    page_icon: str = "◆"
    layout: str = "wide"

    # Where the numbers come from. Set BQ_ENABLED=1 to use BigQuery.
    @property
    def using_warehouse(self) -> bool:
        return os.environ.get("BQ_ENABLED", "0") in ("1", "true", "True")

    @property
    def data_source_label(self) -> str:
        return "BigQuery" if self.using_warehouse else "DuckDB (local)"


settings = AppSettings()


def current_mode(st) -> str:
    """Read the display mode from session state, defaulting to HR Leader."""
    return st.session_state.get("mode", MODE_HR)


def is_technical(st) -> bool:
    return current_mode(st) == MODE_TECH
