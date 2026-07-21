"""
settings.py — konfigurasi dibaca dari environment variable.
Tidak ada rahasia yang di-hardcode.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _get(key: str, default: str | None = None) -> str | None:
    return os.environ.get(key, default)


def _bool(key: str, default: bool = False) -> bool:
    return str(os.environ.get(key, default)).lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class BigQuerySettings:
    project:  str  = field(default_factory=lambda: _get("GOOGLE_CLOUD_PROJECT", "helios-workforce"))
    dataset:  str  = field(default_factory=lambda: _get("BQ_DATASET", "analytics_hr"))
    location: str  = field(default_factory=lambda: _get("BQ_LOCATION", "EU"))
    enabled:  bool = field(default_factory=lambda: _bool("BQ_ENABLED", False))


@dataclass(frozen=True)
class DuckDBSettings:
    path: str = field(default_factory=lambda: _get("DUCKDB_PATH", "helios.duckdb"))


@dataclass(frozen=True)
class AppSettings:
    name:     str = "Helios Workforce Intelligence"
    version:  str = "0.4.0"
    env:      str = field(default_factory=lambda: _get("APP_ENV", "local"))
    bigquery: BigQuerySettings = field(default_factory=BigQuerySettings)
    duckdb:   DuckDBSettings   = field(default_factory=DuckDBSettings)


_settings: AppSettings | None = None


def get_settings() -> AppSettings:
    global _settings
    if _settings is None:
        _settings = AppSettings()
    return _settings


def reset_settings() -> None:
    """Dipakai pengujian agar perubahan env var terbaca ulang."""
    global _settings
    _settings = None
