-- GRAIN: satu baris = satu peristiwa perpindahan karier
select
    employee_id                          as employee_key,
    cast(effective_date as date)         as tanggal_berlaku,
    trim(previous_role)                  as peran_sebelumnya,
    trim(new_role)                       as peran_baru,
    cast(promotion_flag as int64) = 1    as is_promosi,
    cast(transfer_flag as int64) = 1     as is_transfer

from {{ source('raw', 'raw_employment_history') }}
