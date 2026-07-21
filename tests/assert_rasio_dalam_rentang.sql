-- Semua kolom rasio harus berada di rentang [0, 1].
-- LULUS bila tidak ada baris dikembalikan.

select 'fact_attrition.attrition' as metrik, attrition as nilai
from {{ ref('fact_attrition') }} where attrition < 0 or attrition > 1 or attrition is null

union all
select 'fact_learning.completion', completion
from {{ ref('fact_learning') }} where completion < 0 or completion > 1 or completion is null

union all
select 'fact_engagement.engagement', engagement
from {{ ref('fact_engagement') }} where engagement < 0 or engagement > 1 or engagement is null

union all
select 'fact_succession.coverage', coverage
from {{ ref('fact_succession') }} where coverage < 0 or coverage > 1 or coverage is null
