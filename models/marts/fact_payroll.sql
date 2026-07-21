{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen
--
-- Biaya kompensasi tahunan, DIKONVERSI ke EUR memakai kurs dari dim_kurs.
-- Tanpa konversi, penjumlahan lintas mata uang (SGD/EUR/USD) menghasilkan
-- angka yang tidak sah.
with gaji as (
    select
        dk.department_key,
        c.currency,
        c.salary,
        c.bonus
    from {{ ref('stg_compensation') }} c
    join {{ ref('stg_employees') }}      e  using (employee_key)
    join {{ ref('stg_organizations') }}  o  using (organization_id)
    join {{ ref('int_department_key') }} dk using (department_name)
    where e.is_active
),

dikonversi as (
    select
        g.department_key,
        g.salary * k.kurs_ke_eur                     as gaji_eur,
        g.bonus  * k.kurs_ke_eur                     as bonus_eur
    from gaji g
    join {{ ref('dim_kurs') }} k on k.currency = g.currency
)

select
    department_key,
    count(*)                                          as karyawan,
    cast(round(sum(gaji_eur))  as bigint)             as gaji_tahunan_eur,
    cast(round(sum(bonus_eur)) as bigint)             as bonus_tahunan_eur,
    cast(round(sum(gaji_eur + bonus_eur)) as bigint)  as total_kompensasi_eur,
    cast(round(avg(gaji_eur))  as bigint)             as gaji_rata_eur

from dikonversi
group by department_key
