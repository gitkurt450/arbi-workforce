-- Setiap mata uang yang muncul di data kompensasi HARUS punya kurs.
-- Tanpa ini, konversi akan diam-diam membuang baris.

select distinct c.currency
from {{ ref('stg_compensation') }} c
left join {{ ref('dim_kurs') }} k on k.currency = c.currency
where k.currency is null
