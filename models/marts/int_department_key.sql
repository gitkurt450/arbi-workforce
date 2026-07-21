{{ config(materialized='table') }}

-- Kunci surrogate untuk departemen. Dibuat sekali di sini agar SEMUA mart
-- memakai kunci yang sama (conformed dimension).
select
    row_number() over (order by department_name) as department_key,
    department_name
from (
    select distinct department_name
    from {{ ref('stg_organizations') }}
)
