-- Biaya tidak boleh negatif, dan total harus sama dengan jumlah komponennya.
-- LULUS bila tidak ada baris dikembalikan.

select
    department_key, biaya_penggantian_eur, biaya_rekrut_eur,
    produktivitas_hilang_eur, total_biaya_eur
from {{ ref('fact_attrition_cost') }}
where biaya_penggantian_eur < 0
   or biaya_rekrut_eur < 0
   or produktivitas_hilang_eur < 0
   or abs(total_biaya_eur
          - (biaya_penggantian_eur + biaya_rekrut_eur + produktivitas_hilang_eur)) > 2
