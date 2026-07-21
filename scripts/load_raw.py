"""
load_raw.py — LAPISAN RAW: memuat 24 CSV Helios ke gudang data apa adanya.

Ini adalah tahap "EL" dari ELT (Extract-Load). Tidak ada transformasi di sini —
data dimuat persis seperti aslinya, termasuk kekurangannya. Transformasi ("T")
dikerjakan dbt di lapisan staging & mart.

Di produksi, tahap ini biasanya dikerjakan Fivetran/Airbyte atau `bq load`.

Jalankan:  python scripts/load_raw.py
"""
from pathlib import Path
import sys

try:
    import duckdb
except ImportError:
    sys.exit("duckdb belum terpasang. Jalankan: pip install -r requirements.txt")

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DB   = ROOT / "helios.duckdb"

def main() -> None:
    files = sorted(DATA.glob("*.csv"))
    if not files:
        sys.exit(f"Tidak ada CSV di {DATA}")

    con = duckdb.connect(str(DB))
    print(f"Memuat {len(files)} file CSV ke {DB.name}\n")

    for f in files:
        # nama tabel: buang awalan '_' dan beri prefiks raw_
        table = "raw_" + f.stem.lstrip("_")
        con.execute(f"""
            CREATE OR REPLACE TABLE {table} AS
            SELECT * FROM read_csv_auto('{f.as_posix()}', header=true, all_varchar=true)
        """)
        n = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table:<34} {n:>7,} baris")

    print(f"\nSelesai. {len(files)} tabel raw siap di {DB.name}")
    print("Langkah berikutnya:  dbt build")
    con.close()

if __name__ == "__main__":
    main()
