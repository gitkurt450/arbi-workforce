-- shortfall tidak boleh negatif, dan weighted_gap harus konsisten dengan
-- shortfall x criticality. LULUS bila tidak ada baris dikembalikan.

select
    g.employee_key, g.skill_key, g.shortfall, g.weighted_gap, k.criticality
from {{ ref('fact_skill_gap') }} g
join {{ ref('dim_skill') }} k on k.skill_key = g.skill_key
where g.shortfall < 0
   or g.weighted_gap <> g.shortfall * k.criticality
