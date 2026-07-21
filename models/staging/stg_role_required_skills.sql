-- GRAIN: satu baris = satu peran per skill yang dituntut
select
    job_role_id,
    skill_id,
    cast(required_level as int64)        as required_level

from {{ source('raw', 'raw_role_required_skills') }}
