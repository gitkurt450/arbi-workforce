"""Exception khusus domain, agar bisa ditangani terpisah dari error umum."""


class HeliosError(Exception):
    def __init__(self, message: str, **konteks):
        super().__init__(message)
        self.konteks = konteks

    def __str__(self) -> str:
        dasar = super().__str__()
        if self.konteks:
            detail = " · ".join(f"{k}={v}" for k, v in self.konteks.items())
            return f"{dasar} ({detail})"
        return dasar


class NotFoundError(HeliosError):
    """Metrik / entitas tidak ditemukan."""


class ValidationError(HeliosError):
    """Data tidak memenuhi kontrak."""
