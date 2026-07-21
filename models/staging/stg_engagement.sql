with source as (
    select
        employee_id                                  as employee_key,
        cast(survey_year as int64)                     as survey_year,
        cast(engagement_score as {{ tipe_pecahan() }})             as engagement_score,
        cast(leadership_score as {{ tipe_pecahan() }})             as leadership_score,
        cast(collaboration_score as {{ tipe_pecahan() }})          as collaboration_score
    from {{ source('raw', 'raw_engagement_survey') }}
)

-- ambil survei TAHUN TERAKHIR per karyawan -> grain: satu baris per karyawan
select *
from source
qualify row_number() over (partition by employee_key order by survey_year desc) = 1
