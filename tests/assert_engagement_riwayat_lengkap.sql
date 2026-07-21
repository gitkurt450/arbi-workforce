-- Setiap tahun survei harus punya responden yang wajar (>100).
-- Bila jauh lebih kecil, kemungkinan riwayat terbuang seperti pada
-- stg_engagement yang hanya menyimpan survei terakhir.
--
-- CATATAN PORTABILITAS: alias TIDAK boleh sama dengan nama kolom yang
-- diagregasi. BigQuery menafsirkan `having sum(responden)` sebagai merujuk
-- alias — sehingga menjadi sum(sum(...)) dan ditolak.

select
    tahun,
    sum(responden) as total_responden
from {{ ref('fact_engagement_yearly') }}
group by tahun
having sum(responden) < 100
