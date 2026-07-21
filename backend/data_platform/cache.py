"""
cache.py — cache sederhana berbasis waktu (TTL).

MENGAPA PERLU:
BigQuery menagih per byte yang dipindai. Dashboard yang menampilkan headcount
di lima tempat akan memanggil query yang sama lima kali — dan ditagih lima kali.
Cache membuat panggilan identik dalam rentang waktu tertentu hanya menyentuh
BigQuery sekali.

Sengaja dibuat sederhana (dict + timestamp), bukan Redis: data ini kecil,
proses tunggal, dan hidupnya sependek sesi. Menambah infrastruktur untuk ini
akan berlebihan.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class _Entri:
    nilai: Any
    kedaluwarsa: float


@dataclass
class TTLCache:
    ttl_detik: float = 300.0          # 5 menit
    _data: dict[str, _Entri] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    hit: int = 0
    miss: int = 0

    def ambil(self, kunci: str) -> Any | None:
        with self._lock:
            e = self._data.get(kunci)
            if e is None or e.kedaluwarsa < time.time():
                if e is not None:
                    del self._data[kunci]        # buang yang basi
                self.miss += 1
                return None
            self.hit += 1
            return e.nilai

    def simpan(self, kunci: str, nilai: Any) -> None:
        with self._lock:
            self._data[kunci] = _Entri(nilai, time.time() + self.ttl_detik)

    def bungkus(self, kunci: str, fn: Callable[[], Any]) -> Any:
        """Ambil dari cache; bila tidak ada, jalankan fn lalu simpan."""
        hasil = self.ambil(kunci)
        if hasil is not None:
            return hasil
        hasil = fn()
        self.simpan(kunci, hasil)
        return hasil

    def bersihkan(self) -> None:
        with self._lock:
            self._data.clear()
            self.hit = self.miss = 0

    def statistik(self) -> dict:
        total = self.hit + self.miss
        return {
            "entri": len(self._data),
            "hit": self.hit,
            "miss": self.miss,
            "rasio_hit": round(self.hit / total, 3) if total else 0.0,
            "ttl_detik": self.ttl_detik,
        }


_cache: TTLCache | None = None


def get_cache() -> TTLCache:
    global _cache
    if _cache is None:
        _cache = TTLCache()
    return _cache
