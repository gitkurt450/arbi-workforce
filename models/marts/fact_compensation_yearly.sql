{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen per tahun
--
-- Perkembangan gaji dari waktu ke waktu, memakai catatan kompensasi yang
-- BERLAKU pada akhir tiap tahun — bukan hanya yang terbaru.
--
-- CATATAN: dikonversi ke EUR memakai kurs periode aktif (dim_kurs), sehingga
-- perbandingan antar-tahun memakai kurs YANG SAMA. Ini disengaja: perubahan
-- yang terlihat berasal dari gaji, bukan dari pergerakan kurs.
with riwayat as (
    select
        employee_id                                    as employee_key,
        cast(salary as {{ tipe_pecahan() }})           as salary,
        trim(currency)                                 as currency,
        cast(effective_date as date)                   as effective_date
    from {{ source('raw', 'raw_compensation') }}
),

tahun as (
    select distinct extract(year from effective_date) as tahun
    from riwayat
    where extract(year from effective_date) >= 2022
),

-- gaji yang BERLAKU pada akhir tiap tahun: catatan terakhir sampai 31 Des
berlaku as (
    select
        t.tahun,
        r.employee_key,
        r.salary,
        r.currency,
        row_number() over (
            partition by t.tahun, r.employee_key
            order by r.effective_date desc
        ) as urutan
    from tahun t
    join riwayat r
      on extract(year from r.effective_date) <= t.tahun
),

dikonversi as (
    select
        b.tahun,
        dk.department_key,
        b.salary * k.kurs_ke_eur                       as gaji_eur
    from berlaku b
    join {{ ref('dim_kurs') }} k          on k.currency = b.currency
    join {{ ref('stg_employees') }} e     using (employee_key)
    join {{ ref('stg_organizations') }} o using (organization_id)
    join {{ ref('int_department_key') }} dk using (department_name)
    where b.urutan = 1
)

select
    department_key,
    tahun,
    count(*)                                           as karyawan,
    cast(round(sum(gaji_eur)) as bigint)               as payroll_eur,
    cast(round(avg(gaji_eur)) as bigint)               as gaji_rata_eur,
    cast(round({{ persentil('gaji_eur', 0.5) }}) as bigint) as gaji_median_eur

from dikonversi
group by department_key, tahun
order by tahun, department_key
