-- Deteksi fan-out: jumlah baris dim_employee harus SAMA dengan stg_employees.
-- LULUS bila tidak ada baris dikembalikan.

with hitung as (
    select
        (select count(*) from {{ ref('stg_employees') }}) as n_staging,
        (select count(*) from {{ ref('dim_employee') }})  as n_mart
)
select * from hitung where n_staging <> n_mart
