{{ config(materialized='table') }}

-- GRAIN: satu baris = satu tahap funnel
-- CATATAN: jumlah antar-tahap TIDAK BOLEH dijumlahkan (kandidat yang sama
-- melewati beberapa tahap) -> ukuran ini non-additive antar tahap.
with tahapan as (
    select 'Applied'     as stage, 1 as stage_order,
           count(*)                                              as candidates
    from {{ ref('stg_applications') }}

    union all
    select 'Screened', 2, count(*) from {{ ref('stg_applications') }}
    where status in ('Screening','Interview','Offer','Hired')

    union all
    select 'Interviewed', 3, count(*) from {{ ref('stg_applications') }}
    where status in ('Interview','Offer','Hired')

    union all
    select 'Offered', 4, count(*) from {{ ref('stg_applications') }}
    where status in ('Offer','Hired')

    union all
    select 'Hired', 5, count(*) from {{ ref('stg_applications') }}
    where status = 'Hired'
)

select * from tahapan order by stage_order
