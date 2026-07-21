{{ config(materialized='table') }}

-- GRAIN: satu baris = satu program pembelajaran (skill yang dikembangkan)
select
    coalesce(s.skill_name, l.program)                           as program,
    s.category                                                  as kategori,
    count(*)                                                    as enrolled,
    countif(l.is_completed)                      as completed,
    round(countif(l.is_completed) * 1.0
          / nullif(count(*), 0), 3)                             as completion

from {{ ref('stg_learning') }} l
left join {{ ref('stg_skills') }} s on s.skill_id = l.program
where l.program is not null
group by 1, 2
