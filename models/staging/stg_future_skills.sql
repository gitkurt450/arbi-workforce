-- GRAIN: satu baris = satu peran per skill yang dituntut DI MASA DEPAN
-- Berbeda dari stg_role_required_skills yang menyatakan tuntutan SEKARANG.
select
    job_role_id,
    skill_id,
    trim(importance_level)           as tingkat_kepentingan,

    -- petakan ke bobot numerik, sejalan dengan criticality di dim_skill
    case upper(trim(importance_level))
        when 'CRITICAL' then 3
        when 'HIGH'     then 2
        else 1
    end                              as bobot_masa_depan

from {{ source('raw', 'raw_future_skill_requirements') }}
