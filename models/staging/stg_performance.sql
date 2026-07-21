with source as (
    select
        employee_id                          as employee_key,
        cast(year as int64)                    as review_year,
        cast(performance_rating as {{ tipe_pecahan() }})   as performance_rating,
        cast(potential_rating as {{ tipe_pecahan() }})     as potential_rating,
        cast(competency_score as {{ tipe_pecahan() }})     as competency_score
    from {{ source('raw', 'raw_performance_reviews') }}
)

select *
from source
qualify row_number() over (partition by employee_key order by review_year desc) = 1
