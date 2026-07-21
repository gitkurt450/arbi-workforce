select
    l.employee_id                                    as employee_key,
    l.course_id,
    c.course_name,
    c.skill_developed                                as program,
    cast(c.duration_hours as {{ tipe_pecahan() }})                 as duration_hours,
    trim(l.completion_status)                        as completion_status,
    trim(l.completion_status) = 'Completed'          as is_completed,
    {{ cast_aman('l.completion_date', 'date') }}              as completion_date

from {{ source('raw', 'raw_learning_history') }} l
left join {{ source('raw', 'raw_courses') }} c
       on l.course_id = c.course_id
