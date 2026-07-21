select
    skill_id,
    trim(skill_name)           as skill_name,
    trim(category)             as category,
    trim(strategic_importance) as strategic_importance

from {{ source('raw', 'raw_skills') }}
