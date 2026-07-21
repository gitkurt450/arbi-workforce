-- Kebutuhan rekrutmen harus positif dan lebih besar dari posisi baru saja
-- (karena selalu ada penggantian). LULUS bila tidak ada baris dikembalikan.

select tahun, posisi_baru, perkiraan_penggantian, total_kebutuhan_rekrut
from {{ ref('fact_hiring_plan') }}
where total_kebutuhan_rekrut <= 0
   or total_kebutuhan_rekrut < posisi_baru
   or perkiraan_penggantian < 0
