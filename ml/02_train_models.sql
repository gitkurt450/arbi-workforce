-- ============================================================
-- LAPISAN 2 — LANGKAH 2: MELATIH 3 MODEL
-- (Model 3 Org Risk & Model 5 Skill Gap TIDAK dilatih — deterministik)
-- Tiap CREATE MODEL butuh beberapa puluh detik.
-- ============================================================

-- ---------- Model 1: Attrition (klasifikasi biner) ----------
CREATE OR REPLACE MODEL `helios-workforce.analytics_hr.attrition_model`
OPTIONS (
  model_type          = 'LOGISTIC_REG',
  input_label_cols    = ['attrition_flag'],
  auto_class_weights  = TRUE            -- WAJIB: hanya 11% label positif
) AS
SELECT department_name, country, tenure_years,
       engagement_score, compa_ratio, attrition_flag
FROM `helios-workforce.analytics_hr.ml_features_employee`;


-- ---------- Model 2: Quality of Hire (regresi) ----------
CREATE OR REPLACE MODEL `helios-workforce.analytics_hr.quality_of_hire_model`
OPTIONS (
  model_type       = 'LINEAR_REG',
  input_label_cols = ['quality_of_hire_score']
) AS
SELECT
  experience_years,
  education_rank,
  technical_score,
  competency_score,
  cultural_fit_score,
  source_channel,
  quality_of_hire_score                 -- LABEL
FROM `helios-workforce.analytics_hr.fact_hire_quality`
WHERE quality_of_hire_score IS NOT NULL;
-- CATATAN: hire_key, employee_key, hire_date, dan is_good_hire SENGAJA
-- tidak disertakan. is_good_hire diturunkan dari label -> kebocoran data.


-- ---------- Model 3: Organization Risk — TIDAK DILATIH ----------
--
-- TEMUAN DARI EVALUASI NYATA: versi terlatih menghasilkan skor SEMPURNA
-- (precision/recall/accuracy/roc_auc = 1,0). Itu tanda TARGET LEAKAGE:
--
--     label at_risk = health < median(health)
--     fitur         = ..., health, ...        <- health ada di KEDUANYA
--
-- Model hanya menghafal ambang, tidak mempelajari apa pun. Membuang `health`
-- pun tidak cukup: `engagement` berkorelasi 0,76 dan `enps` 0,66 dengannya.
-- Sementara `turnover` justru hampir tidak berkorelasi (0,006) — artinya
-- pada 17 departemen ini memang tidak ada sinyal untuk dipelajari.
--
-- KEPUTUSAN: jadikan ATURAN DETERMINISTIK, seperti Skill Gap.
-- Perhitungannya ada di 04_prediction_store.sql — transparan & dapat
-- dijelaskan, bukan model yang menyamarkan aturan sederhana.


-- ---------- Model 4: Workforce Forecast (time-series) ----------
CREATE OR REPLACE MODEL `helios-workforce.analytics_hr.workforce_forecast`
OPTIONS (
  model_type                = 'ARIMA_PLUS',
  time_series_timestamp_col = 'month',
  time_series_data_col      = 'headcount',
  data_frequency            = 'QUARTERLY'
) AS
SELECT month, headcount
FROM `helios-workforce.analytics_hr.ts_headcount`;
