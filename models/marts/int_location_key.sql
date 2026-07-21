{{ config(materialized='table') }}

select
    row_number() over (order by country) as location_key,
    country
from (
    select distinct country
    from {{ ref('stg_employees') }}
    where country is not null
)
