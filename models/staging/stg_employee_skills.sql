-- GRAIN: satu baris = satu karyawan per skill
select
    employee_id                          as employee_key,
    skill_id,
    cast(proficiency_level as int64)     as proficiency_level,
    cast(certification as int64) = 1     as has_certification,
    {{ cast_aman('last_assessed_date', 'date') }} as last_assessed_date

from {{ source('raw', 'raw_employee_skills') }}
