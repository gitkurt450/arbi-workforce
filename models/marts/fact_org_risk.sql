{{ config(materialized='table') }}

-- GRAIN: satu baris = satu departemen
--
-- Skor risiko organisasi, dinormalisasi 0-1 (0 = tersehat, 1 = terlemah).
--
-- MENGAPA ATURAN, BUKAN MODEL
--
-- Versi terlatihnya menghasilkan skor sempurna — precision, recall, accuracy
-- dan ROC-AUC semuanya 1,0. Itu target leakage: labelnya diturunkan dari
-- salah satu fiturnya sendiri (health < median(health), dengan health juga
-- disertakan sebagai fitur). Model hanya menghafal satu ambang.
--
-- Menghapus `health` dari fitur pun tidak cukup: `engagement` berkorelasi
-- 0,76 dengannya dan `enps` 0,66. Sementara `turnover` hampir tidak
-- berkorelasi (0,006) — pada 17 departemen ini memang tidak ada sinyal.
--
-- Sebagai aturan terbuka, ia lebih jujur dan dapat dijelaskan. Dan sebagai
-- model dbt, ia tersedia tanpa BigQuery ML.
with rentang as (
    select max(health) as health_max, min(health) as health_min
    from {{ ref('dim_department') }}
)

select
    d.department_key,
    d.department_name,
    d.health,
    d.attrition                                                  as turnover_rate,

    -- Min-max, bukan pembagian sederhana: health hanya berkisar 58,6-61,7,
    -- sehingga pembagian akan memampatkan seluruh skor ke rentang sempit
    -- 0,03-0,05 dan perbedaannya tidak terlihat.
    round((r.health_max - d.health)
          / nullif(r.health_max - r.health_min, 0), 3)           as org_risk_score,

    d.health < (select {{ median_dari('health') }} from {{ ref('dim_department') }})
                                                                 as at_risk

from {{ ref('dim_department') }} d
cross join rentang r
