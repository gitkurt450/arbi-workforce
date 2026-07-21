{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen
-- compa_ratio = gaji rata-rata departemen dibagi gaji median seluruh perusahaan.
-- Nilai 1,0 berarti setara pasar internal; <1 di bawah, >1 di atas.
with gaji as (
    select
        dk.department_key,
        c.salary
    from {{ ref('stg_compensation') }} c
    join {{ ref('stg_employees') }}      e  using (employee_key)
    join {{ ref('stg_organizations') }}  o  using (organization_id)
    join {{ ref('int_department_key') }} dk using (department_name)
    where e.is_active
),

acuan as (
    select {{ median_dari('salary') }} as median_perusahaan from gaji
)

select
    g.department_key,
    cast(round(avg(g.salary)) as bigint)                          as avg_salary_eur,
    round(avg(g.salary) / max(a.median_perusahaan), 3)            as compa_ratio
from gaji g
cross join acuan a
group by g.department_key
