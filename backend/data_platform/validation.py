"""
validation.py — memeriksa hasil SEBELUM sampai ke pengguna.

Pelajaran dari lapisan bawah: kesalahan data jarang memunculkan error —
ia menghasilkan angka yang valid tetapi salah. Validasi di sini menangkap
yang mustahil sebelum dipakai mengambil keputusan.
"""
from __future__ import annotations

from backend.exceptions import ValidationError


def rasio(nilai, nama: str, *, boleh_none: bool = False) -> float | None:
    """Rasio harus berada di [0, 1]."""
    if nilai is None:
        if boleh_none:
            return None
        raise ValidationError(f"{nama} bernilai None", metrik=nama)
    if not 0 <= float(nilai) <= 1:
        raise ValidationError(
            f"{nama} di luar rentang [0,1]", metrik=nama, nilai=nilai
        )
    return float(nilai)


def cacah(nilai, nama: str, *, minimum: int = 0) -> int:
    """Hitungan harus bilangan bulat tak negatif."""
    if nilai is None:
        raise ValidationError(f"{nama} bernilai None", metrik=nama)
    n = int(nilai)
    if n < minimum:
        raise ValidationError(
            f"{nama} di bawah minimum {minimum}", metrik=nama, nilai=n
        )
    return n


def tidak_kosong(baris: list, nama: str) -> list:
    """Seri yang kosong hampir selalu menandakan masalah, bukan hasil sah."""
    if not baris:
        raise ValidationError(f"{nama} tidak mengembalikan baris", metrik=nama)
    return baris


def bagian_dari(nilai, total, nama: str) -> None:
    """Sub-himpunan tidak boleh melebihi keseluruhan."""
    if nilai is not None and total is not None and nilai > total:
        raise ValidationError(
            f"{nama} melebihi totalnya", metrik=nama, nilai=nilai, total=total
        )
