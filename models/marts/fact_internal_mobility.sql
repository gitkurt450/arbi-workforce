{{ config(materialized='table') }}

-- GRAIN: satu baris = satu tahun
--
-- Mobilitas internal: promosi dan transfer. Sinyal penting untuk retensi —
-- organisasi tanpa jalur naik cenderung kehilangan orang terbaiknya.
select
    extract(year from tanggal_berlaku)                       as tahun,
    count(*)                                                 as peristiwa,
    countif(is_promosi)                                      as promosi,
    countif(is_transfer)                                     as transfer,
    count(distinct employee_key)                             as karyawan_terlibat

from {{ ref('stg_employment_history') }}
group by 1
order by 1
