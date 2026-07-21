{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen
with karyawan as (
    select o.department_name, e.is_active, e.is_voluntary_exit
    from {{ ref('stg_employees') }} e
    join {{ ref('stg_organizations') }} o using (organization_id)
),

agg as (
    select
        department_name,
        countif(is_active)                          as headcount,
        count(*)                                                    as total_pernah,
        countif(is_voluntary_exit)                   as exits_sukarela
    from karyawan
    group by department_name
),

health as (
    -- skor kesehatan organisasi = rata-rata engagement departemen (0-100)
    select o.department_name, round(avg(g.engagement_score), 1) as health
    from {{ ref('stg_employees') }} e
    join {{ ref('stg_organizations') }} o using (organization_id)
    join {{ ref('stg_engagement') }} g using (employee_key)
    group by o.department_name
)

select
    k.department_key,
    a.department_name,
    a.headcount,
    round(a.exits_sukarela * 1.0 / nullif(a.total_pernah, 0), 3) as attrition,
    h.health
from agg a
join {{ ref('int_department_key') }} k using (department_name)
left join health h using (department_name)
