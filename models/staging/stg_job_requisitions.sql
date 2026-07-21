-- GRAIN: satu baris = satu lowongan
select
    requisition_id,
    job_role_id,
    trim(department)                                   as department_name,
    cast(opening_date as date)                         as tanggal_buka,
    {{ cast_aman('closing_date', 'date') }}            as tanggal_tutup,
    trim(priority)                                     as prioritas,

    -- lowongan masih terbuka bila belum punya tanggal tutup
    {{ cast_aman('closing_date', 'date') }} is null    as masih_terbuka

from {{ source('raw', 'raw_job_requisitions') }}
