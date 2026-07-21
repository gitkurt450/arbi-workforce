{{ config(materialized='table') }}

-- GRAIN: satu baris = satu kuartal
--
-- Kalender dibatasi pada JENDELA ANALISIS (12 kuartal terakhir sampai tanggal
-- snapshot). Tanpa pembatasan ini, kalender akan mundur sampai 1995 mengikuti
-- tanggal masuk karyawan terlama.
--
-- Sintaks generate-series sangat berbeda antara DuckDB dan BigQuery,
-- sehingga dibungkus macro deret_kuartal(). Lihat macros/portable.sql
{% set tanggal_snapshot = "date '2025-01-01'" %}
{% set jumlah_kuartal = 12 %}

with kuartal as (
    {{ deret_kuartal(tanggal_snapshot, jumlah_kuartal) }}
)

select
    row_number() over (order by tanggal_kuartal)                        as date_key,
    tanggal_kuartal,
    'Q' || cast(extract(quarter from tanggal_kuartal) as string) || '-'
         || substr(cast(extract(year from tanggal_kuartal) as string), 3, 2)
                                                                        as quarter,
    extract(year from tanggal_kuartal)                                  as tahun
from kuartal
