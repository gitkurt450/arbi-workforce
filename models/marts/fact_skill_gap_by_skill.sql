{{ config(materialized='table') }}

-- GRAIN: satu baris = satu skill
--
-- MENGAPA INI MODEL dbt, BUKAN PREDICTION STORE
--
-- Perhitungan ini deterministik: level yang dituntut dikurangi level yang
-- dimiliki, ditimbang kritikalitas. Tidak ada model yang dilatih, tidak ada
-- ketidakpastian statistik — masukan yang sama selalu menghasilkan keluaran
-- yang sama.
--
-- Sebelumnya ia dihitung di ml/04_prediction_store.sql, yang berarti seorang
-- pengunjung yang menjalankan project ini secara lokal tidak bisa melihatnya
-- sama sekali. Menaruhnya di dbt membuatnya tersedia di mana pun, dan
-- sekaligus jujur tentang sifatnya: ini aturan, bukan prediksi.
select
    k.skill_key,
    k.skill_name,
    k.category,
    k.strategic_importance,
    sum(g.weighted_gap)                                             as total_gap,

    -- HANYA yang benar-benar kurang. Tanpa filter ini angkanya menghitung
    -- semua yang dituntut punya skill tersebut — termasuk yang levelnya
    -- sudah memadai — dan menyesatkan perencanaan pelatihan.
    count(distinct case when g.shortfall > 0 then g.employee_key end)
                                                                    as karyawan_kurang,
    count(distinct g.employee_key)                                  as karyawan_dituntut,

    round(count(distinct case when g.shortfall > 0 then g.employee_key end) * 1.0
          / nullif(count(distinct g.employee_key), 0), 4)           as rasio_kurang

from {{ ref('fact_skill_gap') }} g
join {{ ref('dim_skill') }} k on k.skill_key = g.skill_key
group by k.skill_key, k.skill_name, k.category, k.strategic_importance
