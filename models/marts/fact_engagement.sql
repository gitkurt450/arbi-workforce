{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen
-- engagement: rata-rata skor 0-1 (dinormalisasi dari skala 0-100)
-- enps: proxy Net Promoter Score = %promoter (>=80) dikurangi %detractor (<=60)
select
    dk.department_key,
    round(avg(g.engagement_score) / 100, 3)                                   as engagement,
    cast(round(
        100.0 * countif(g.engagement_score >= 80) / count(*)
      - 100.0 * countif(g.engagement_score <= 60) / count(*)
    ) as int64)                                                                  as enps

from {{ ref('stg_engagement') }} g
join {{ ref('stg_employees') }}      e  using (employee_key)
join {{ ref('stg_organizations') }}  o  using (organization_id)
join {{ ref('int_department_key') }} dk using (department_name)
where e.is_active
group by dk.department_key
