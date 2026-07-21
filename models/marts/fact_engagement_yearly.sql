{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen per tahun survei
--
-- Memakai stg_engagement_riwayat yang menyimpan SELURUH tahun, bukan
-- stg_engagement yang hanya menyimpan survei terakhir. Tanpa ini, tren
-- keterikatan antar-tahun tidak terlihat sama sekali.
select
    dk.department_key,
    g.tahun,
    count(*)                                              as responden,
    round(avg(g.engagement_score), 2)                     as engagement_rata,
    round(avg(g.leadership_score), 2)                     as leadership_rata,
    round(avg(g.collaboration_score), 2)                  as collaboration_rata,

    -- eNPS: %promoter (>=80) dikurangi %detractor (<=60)
    cast(round(
        100.0 * countif(g.engagement_score >= 80) / count(*)
      - 100.0 * countif(g.engagement_score <= 60) / count(*)
    ) as int64)                                           as enps

from {{ ref('stg_engagement_riwayat') }} g
join {{ ref('stg_employees') }}      e  using (employee_key)
join {{ ref('stg_organizations') }}  o  using (organization_id)
join {{ ref('int_department_key') }} dk using (department_name)
group by dk.department_key, g.tahun
order by g.tahun, dk.department_key
