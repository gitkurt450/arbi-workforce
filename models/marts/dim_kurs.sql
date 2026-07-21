{{ config(materialized='table') }}

-- GRAIN: satu baris = satu mata uang (untuk periode pelaporan yang aktif)
--
-- Memilih kurs periode yang ditentukan variabel `periode_kurs`:
--     dbt build --vars 'periode_kurs: 2024-11'
--
-- Bila tidak diisi, dipakai periode TERBARU yang tersedia. Menyatakan periode
-- secara eksplisit membuat laporan lama dapat direproduksi: menjalankan ulang
-- dengan periode yang sama menghasilkan angka yang sama, berapa pun waktunya.
{% set periode = var('periode_kurs', none) %}

-- CTE ini WAJIB menghasilkan tepat SATU baris. Versi pertama menuliskan
-- `select '{{ periode }}' as periode_aktif from stg_kurs` tanpa agregasi —
-- menghasilkan satu baris per baris seed (6), lalu cross join menggandakan
-- hasilnya enam kali lipat. Tes `unique` pada dim_kurs.currency yang
-- menangkapnya.
with terpilih as (
    select
        {% if periode %}
        max('{{ periode }}') as periode_aktif
        {% else %}
        max(periode)         as periode_aktif
        {% endif %}
    from {{ ref('stg_kurs') }}
)

select
    k.currency,
    k.kurs_ke_eur,
    k.periode,
    k.sumber,
    k.diambil_pada

from {{ ref('stg_kurs') }} k
cross join terpilih t
where k.periode = t.periode_aktif
