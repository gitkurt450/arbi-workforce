-- Funnel rekrutmen harus MENURUN dari tahap ke tahap berikutnya.
-- (Applied >= Screened >= Interviewed >= Offered >= Hired)
-- LULUS bila tidak ada baris dikembalikan.

with berurut as (
    select
        stage, stage_order, candidates,
        lag(candidates) over (order by stage_order) as tahap_sebelumnya
    from {{ ref('fact_recruitment_funnel') }}
)
select *
from berurut
where tahap_sebelumnya is not null
  and candidates > tahap_sebelumnya
