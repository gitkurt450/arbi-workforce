{{ config(materialized='table') }}

-- GRAIN: satu baris = satu skill
select
    skill_id                                 as skill_key,
    skill_name,
    category,
    strategic_importance,

    -- kritikalitas numerik: dipakai sebagai BOBOT saat menghitung skill gap
    case upper(strategic_importance)
        when 'CRITICAL' then 3
        when 'HIGH'     then 2
        when 'MEDIUM'   then 1
        else 1
    end                                      as criticality

from {{ ref('stg_skills') }}
