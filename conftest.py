"""
conftest.py — memastikan folder project ada di sys.path saat pytest berjalan,
sehingga `import backend...` selalu berhasil dari mana pun pytest dipanggil.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Tes tersebar di dua tempat:
#   backend/tests/  — platform data & AI
#   app/tests/      — komponen aplikasi
# Keduanya dijalankan dengan `python -m pytest`.
