{{ config(materialized='table') }}

{#
    is_high_risk berasal dari salah satu dari dua sumber:

      (a) HEURISTIK  (default) — engagement kuartil terbawah DAN dibayar
          di bawah pasar. Dipakai SEBELUM model ML tersedia.

      (b) PREDIKSI ML          — attrition_risk > 0.5 dari prediction_attrition.
          Aktifkan dengan:
              dbt build --target prod --vars 'pakai_prediksi_ml: true'

    MENGAPA PAKAI FLAG, BUKAN LANGSUNG MEMBACA PREDIKSI:
    ada ketergantungan MELINGKAR —
        dim_employee -> ml_features_employee -> model -> prediction_attrition
                     ^                                              |
                     +----------------------------------------------+
    Urutan yang benar:
        1. dbt build                         (heuristik; prediction_attrition belum ada)
        2. ml/run_ml.py 01 02 03 04          (latih model, tulis prediksi)
        3. dbt build --vars 'pakai_prediksi_ml: true'   (beralih ke prediksi)
#}
{% set pakai_prediksi_ml = var('pakai_prediksi_ml', false) %}

with dasar as (
    select
        e.employee_key,
        dk.department_key,
        lk.location_key,
        e.is_active,
        e.is_voluntary_exit,
        e.tenure_years,
        e.hire_date,
        e.termination_date,
        g.engagement_score,
        r.is_underpaid
    from {{ ref('stg_employees') }} e
    join      {{ ref('stg_organizations') }}  o  using (organization_id)
    join      {{ ref('int_department_key') }} dk using (department_name)
    left join {{ ref('int_location_key') }}   lk on lk.country = e.country
    left join {{ ref('stg_engagement') }}     g  using (employee_key)
    left join {{ ref('stg_risk_factors') }}   r  using (employee_key)
),

{% if not pakai_prediksi_ml %}
ambang as (
    select {{ kuartil_bawah('engagement_score') }} as engagement_p25
    from dasar where is_active
)
{% else %}
prediksi as (
    select employee_key, attrition_risk
    from {{ source('ml', 'prediction_attrition') }}
)
{% endif %}

select
    d.employee_key,
    d.department_key,
    d.location_key,
    d.is_active,

    -- LABEL untuk model attrition (dipakai BigQuery ML).
    -- Berasal dari termination_reason = 'Voluntary' di data sumber.
    d.is_voluntary_exit                          as left_company,

    d.tenure_years,
    d.hire_date,
    d.termination_date,
    d.engagement_score,

{% if pakai_prediksi_ml %}
    -- (b) dari model ML. Hanya karyawan AKTIF yang relevan untuk retensi —
    --     yang sudah keluar tidak perlu ditandai berisiko.
    coalesce(d.is_active and p.attrition_risk > 0.5, false)  as is_high_risk,
    round(p.attrition_risk, 3)                               as attrition_risk

from dasar d
left join prediksi p using (employee_key)
{% else %}
    -- (a) HEURISTIK sementara, sampai prediction_attrition tersedia.
    coalesce(
        d.is_active
        and d.engagement_score <= a.engagement_p25
        and d.is_underpaid
    , false)                                     as is_high_risk,
    cast(null as {{ tipe_pecahan() }})           as attrition_risk

from dasar d
cross join ambang a
{% endif %}
