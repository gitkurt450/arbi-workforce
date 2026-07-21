{{ config(materialized='table') }}

-- GRAIN: satu baris = satu negara
select
    k.location_key,
    e.country,
    countif(e.is_active)      as headcount,
    count(distinct e.city)                   as sites
from {{ ref('stg_employees') }} e
join {{ ref('int_location_key') }} k using (country)
group by k.location_key, e.country
