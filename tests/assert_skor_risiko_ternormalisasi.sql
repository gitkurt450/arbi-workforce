-- org_risk_score harus berada di [0, 1], dan skala min-max mengharuskan
-- ada tepat satu departemen bernilai 1,0 (paling tidak sehat).
-- LULUS bila tidak ada baris dikembalikan.
--
-- CATATAN PORTABILITAS: HAVING tanpa GROUP BY ditolak BigQuery bila daftar
-- SELECT tidak memuat agregasi. Bagian kedua karena itu ditulis sebagai
-- agregasi eksplisit, bukan HAVING telanjang.

select
    'di luar rentang'                       as masalah,
    cast(department_name as string)         as keterangan,
    org_risk_score                          as nilai
from {{ ref('fact_org_risk') }}
where org_risk_score < 0 or org_risk_score > 1

union all

select
    'skala tidak mencapai 1'                as masalah,
    cast(count(*) as string)                as keterangan,
    max(org_risk_score)                     as nilai
from {{ ref('fact_org_risk') }}
having max(org_risk_score) <> 1
