-- Headcount di dim_department, dim_location, dan dim_employee harus konsisten.
-- LULUS bila tidak ada baris dikembalikan.

with sumber as (
    select
        (select count(*) from {{ ref('dim_employee') }} where is_active) as dari_employee,
        (select sum(headcount) from {{ ref('dim_department') }})         as dari_department,
        (select sum(headcount) from {{ ref('dim_location') }})           as dari_location
)
select *
from sumber
where dari_employee <> dari_department
   or dari_employee <> dari_location
