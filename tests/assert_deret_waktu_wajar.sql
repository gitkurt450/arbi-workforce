-- Rasio attrition pada deret waktu harus berada di rentang wajar,
-- dan headcount tidak boleh nol. LULUS bila tidak ada baris dikembalikan.
--
-- CATATAN PORTABILITAS: memakai `as string`, bukan `as varchar` —
-- BigQuery tidak mengenal tipe VARCHAR.

select 'monthly' as sumber, cast(bulan as string) as periode,
       attrition_disetahunkan as nilai
from {{ ref('fact_attrition_monthly') }}
where attrition_disetahunkan < 0 or attrition_disetahunkan > 1
   or headcount_aktif <= 0

union all

select 'quarterly', cast(kuartal as string), attrition_disetahunkan
from {{ ref('fact_attrition_quarterly') }}
where attrition_disetahunkan < 0 or attrition_disetahunkan > 1
   or headcount_aktif <= 0
