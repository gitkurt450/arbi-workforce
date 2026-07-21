{{ config(materialized='table') }}

-- GRAIN: satu baris = satu peran target (to_role) dalam jalur karier
--
-- coverage = 1 bila peran itu punya minimal satu kandidat "ready now",
--            0 bila tidak ada. Rata-ratanya = proporsi peran yang tercakup.
--
-- "ready now" = karyawan aktif di peran sumber (from_role) yang kinerjanya
--               memenuhi ambang kesiapan yang dituntut jalur tersebut.
with jalur as (
    select
        from_role,
        to_role,
        -- required_readiness berupa teks bertingkat; petakan ke skala kinerja 1-5
        case upper(required_readiness)
            when 'HIGH'   then 4
            when 'MEDIUM' then 3
            else 3
        end                                              as ambang_kinerja
    from {{ ref('stg_career_paths') }}
),

kandidat as (
    select
        j.to_role,
        countif(p.performance_rating >= j.ambang_kinerja)                                                as ready_now,
        count(*)                                         as kandidat_potensial
    from jalur j
    join {{ ref('stg_employees') }} e
      on e.job_role_id = j.from_role          -- from_role berisi job_role_id
    left join {{ ref('stg_performance') }} p using (employee_key)
    where e.is_active
    group by j.to_role
)

select
    coalesce(r.job_title, k.to_role)                     as role,
    k.to_role                                            as role_id,
    k.ready_now,
    k.kandidat_potensial,
    case when k.ready_now > 0 then 1.0 else 0.0 end      as coverage
from kandidat k
left join {{ ref('stg_job_roles') }} r on r.job_role_id = k.to_role
