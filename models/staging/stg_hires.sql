select
    candidate_id,
    employee_id                              as employee_key,
    cast(hire_date as date)                  as hire_date,
    cast(quality_of_hire_score as {{ tipe_pecahan() }})    as quality_of_hire_score

from {{ source('raw', 'raw_hires') }}
