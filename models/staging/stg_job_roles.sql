select
    job_role_id,
    trim(job_family)   as job_family,
    trim(job_title)    as job_title,
    trim(job_level)    as job_level,
    trim(career_band)  as career_band,
    trim(salary_grade) as salary_grade

from {{ source('raw', 'raw_job_roles') }}
