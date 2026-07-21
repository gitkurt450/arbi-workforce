-- GRAIN: satu baris = satu unit bisnis per tahun
select
    cast(year as int64)                              as tahun,
    trim(business_unit)                              as unit_bisnis,
    cast(growth_target as {{ tipe_pecahan() }})      as target_pertumbuhan,
    trim(strategic_priority)                         as prioritas_strategis

from {{ source('raw', 'raw_business_growth_plan') }}
