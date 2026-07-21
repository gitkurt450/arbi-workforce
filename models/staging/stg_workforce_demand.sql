-- GRAIN: satu baris = satu peran per tahun rencana
select
    cast(year as int64)              as tahun,
    job_role_id,
    cast(required_headcount as int64) as headcount_dibutuhkan

from {{ source('raw', 'raw_workforce_demand_plan') }}
