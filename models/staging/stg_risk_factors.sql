-- Faktor risiko yang sudah ada di dataset (bukan hasil model ML).
-- Dipakai untuk menandai `is_high_risk` sebagai HEURISTIK sementara,
-- sampai prediction store dari model ML tersedia (lihat Panduan 5 Model ML).
select
    employee_id                            as employee_key,
    cast(pay_position as {{ tipe_pecahan() }})           as pay_position,
    cast(underpaid_flag as int64) = 1        as is_underpaid,
    cast(leadership_quality as {{ tipe_pecahan() }})     as leadership_quality,
    cast(perf_percentile as {{ tipe_pecahan() }})        as perf_percentile

from {{ source('raw', 'raw_latent_factors') }}
