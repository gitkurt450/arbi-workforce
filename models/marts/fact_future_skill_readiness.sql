{{ config(materialized='table') }}

-- GRAIN: satu baris = satu skill
--
-- Kesiapan menghadapi tuntutan MASA DEPAN, bukan tuntutan hari ini.
-- Membandingkan berapa karyawan aktif yang sudah menguasai skill tersebut
-- dengan berapa yang akan dituntut menguasainya.
with dituntut_depan as (
    select
        f.skill_id,
        sum(f.bobot_masa_depan)                     as bobot_total,
        count(distinct f.job_role_id)               as peran_menuntut
    from {{ ref('stg_future_skills') }} f
    group by f.skill_id
),

penguasaan as (
    select
        es.skill_id,
        count(distinct case when es.proficiency_level >= 3 then es.employee_key end)
                                                    as menguasai
    from {{ ref('stg_employee_skills') }} es
    join {{ ref('stg_employees') }} e using (employee_key)
    where e.is_active
    group by es.skill_id
),

karyawan_terdampak as (
    select f.skill_id, count(distinct e.employee_key) as karyawan_dituntut
    from {{ ref('stg_future_skills') }} f
    join {{ ref('stg_employees') }} e on e.job_role_id = f.job_role_id
    where e.is_active
    group by f.skill_id
)

select
    k.skill_key,
    k.skill_name,
    k.strategic_importance,
    d.peran_menuntut,
    coalesce(t.karyawan_dituntut, 0)                            as karyawan_dituntut,
    coalesce(p.menguasai, 0)                                    as karyawan_menguasai,
    greatest(coalesce(t.karyawan_dituntut, 0) - coalesce(p.menguasai, 0), 0)
                                                                as kekurangan,
    round(coalesce(p.menguasai, 0) * 1.0
          / nullif(coalesce(t.karyawan_dituntut, 0), 0), 3)     as rasio_kesiapan

from dituntut_depan d
join {{ ref('dim_skill') }} k on k.skill_key = d.skill_id
left join penguasaan p         on p.skill_id = d.skill_id
left join karyawan_terdampak t on t.skill_id = d.skill_id
