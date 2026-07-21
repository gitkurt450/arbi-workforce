{{ config(materialized='table') }}

-- GRAIN: satu baris = satu karyawan aktif per skill yang dituntut perannya
--
-- Skill gap dihitung DETERMINISTIK (bukan model ML terlatih):
--   shortfall    = kekurangan level, minimal 0
--   weighted_gap = shortfall x kritikalitas skill
--
-- Lihat Panduan 5 Model ML Bab 6 untuk alasan mengapa ini SQL, bukan CREATE MODEL.
with tuntutan as (
    select
        e.employee_key,
        e.department_key,
        r.skill_id,
        r.required_level
    from {{ ref('dim_employee') }} e
    join {{ ref('stg_employees') }} s using (employee_key)
    join {{ ref('stg_role_required_skills') }} r on r.job_role_id = s.job_role_id
    where e.is_active
),

dimiliki as (
    select employee_key, skill_id, proficiency_level
    from {{ ref('stg_employee_skills') }}
)

select
    t.employee_key,
    t.department_key,
    t.skill_id                                              as skill_key,
    t.required_level,
    coalesce(d.proficiency_level, 0)                        as proficiency_level,

    greatest(t.required_level - coalesce(d.proficiency_level, 0), 0)
                                                            as shortfall,

    greatest(t.required_level - coalesce(d.proficiency_level, 0), 0) * k.criticality
                                                            as weighted_gap

from tuntutan t
left join dimiliki d
       on d.employee_key = t.employee_key
      and d.skill_id     = t.skill_id
join {{ ref('dim_skill') }} k on k.skill_key = t.skill_id
