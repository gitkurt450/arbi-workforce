with source as (
    select
        employee_id                        as employee_key,
        cast(salary as {{ tipe_pecahan() }})             as salary,
        cast(bonus as {{ tipe_pecahan() }})             as bonus,
        trim(currency)                     as currency,
        trim(salary_grade)                 as salary_grade,
        cast(effective_date as date)       as effective_date
    from {{ source('raw', 'raw_compensation') }}
)

-- Satu karyawan punya banyak riwayat gaji. Ambil yang BERLAKU TERAKHIR
-- agar grain menjadi "satu baris = satu karyawan" (mencegah fan-out di mart).
select *
from source
qualify row_number() over (partition by employee_key order by effective_date desc) = 1
