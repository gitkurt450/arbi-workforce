{{ config(materialized='table') }}

-- GRAIN: satu baris = satu kuartal
-- Headcount direkonstruksi dari hire_date & termination_date:
-- karyawan dihitung aktif bila sudah masuk DAN belum keluar pada akhir kuartal.
with periode as (
    select date_key, tanggal_kuartal from {{ ref('dim_date') }}
),

hitung as (
    select
        p.date_key,
        countif(e.hire_date <= p.tanggal_kuartal
              and (e.termination_date is null or e.termination_date > p.tanggal_kuartal)
        )                                                                as headcount,
        countif(e.termination_date is not null
              and {{ awal_kuartal('e.termination_date') }} = p.tanggal_kuartal
              and e.is_voluntary_exit
        )                                                                as exits_kuartal
    from periode p
    cross join {{ ref('stg_employees') }} e
    group by p.date_key
)

select
    date_key,
    headcount,
    round(exits_kuartal * 1.0 / nullif(headcount, 0), 4) as attrition
from hitung
order by date_key
