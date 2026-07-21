-- ============================================================
-- LAPISAN 2 — LANGKAH 4: MENULIS PREDICTION STORE
-- Inilah keluaran akhir Lapisan 2 — tabel yang dibaca lapisan
-- Semantic, Evidence Engine, Digital Twin, dan Streamlit.
-- Semua memakai CREATE OR REPLACE -> idempoten, aman diulang.
-- ============================================================

-- ---------- 1. Attrition ----------
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.prediction_attrition` AS
SELECT
  employee_key,
  (SELECT prob FROM UNNEST(predicted_attrition_flag_probs)
     WHERE label = TRUE)               AS attrition_risk,
  predicted_attrition_flag             AS predicted_leave
FROM ML.PREDICT(
  MODEL `helios-workforce.analytics_hr.attrition_model`,
  (SELECT employee_key, department_name, country, tenure_years,
          engagement_score, compa_ratio
   FROM `helios-workforce.analytics_hr.ml_features_employee`));


-- ---------- 2. Quality of Hire ----------
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.prediction_quality_of_hire` AS
SELECT
  hire_key,
  ROUND(predicted_quality_of_hire_score, 1)  AS qoh_score,
  predicted_quality_of_hire_score >= 60      AS is_good_hire_predicted
FROM ML.PREDICT(
  MODEL `helios-workforce.analytics_hr.quality_of_hire_model`,
  (SELECT hire_key, experience_years, education_rank, technical_score,
          competency_score, cultural_fit_score, source_channel
   FROM `helios-workforce.analytics_hr.fact_hire_quality`));


-- ---------- 3. Organization Risk — DIPINDAH KE dbt ----------
--
-- Perhitungan ini deterministik, sehingga tempatnya di dbt: lihat
-- models/marts/fact_org_risk.sql. Menaruhnya di sini berarti pengunjung yang
-- menjalankan project secara lokal tidak bisa melihatnya sama sekali.
--
-- Tabel di bawah tetap dibuat agar prediction store lengkap dan konsisten,
-- tetapi metrik `org_risk_by_department` membaca dari mart, bukan dari sini.
--
-- ---------- 3. Organization Risk (deterministik) ----------
--
-- Versi terlatih menghasilkan skor sempurna karena target leakage:
-- label (health < median) diturunkan dari fitur (health) itu sendiri.
-- Lihat penjelasan lengkap di 02_train_models.sql.
--
-- org_risk_score dinormalisasi ke rentang 0-1:
--     0 = departemen tersehat   ·   1 = departemen paling tidak sehat
-- Normalisasi memakai min-max agar perbedaan terlihat jelas; health hanya
-- berkisar 58,6-61,7 sehingga pembagian sederhana akan memampatkan skor.
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.prediction_org_risk` AS
WITH rentang AS (
  SELECT MAX(health) AS health_max, MIN(health) AS health_min
  FROM `helios-workforce.analytics_hr.ml_features_org`
)
SELECT
  o.department_key,
  ROUND((r.health_max - o.health) / NULLIF(r.health_max - r.health_min, 0), 3)
                                      AS org_risk_score,
  o.at_risk                           AS predicted_at_risk,
  o.health,
  o.turnover_rate
FROM `helios-workforce.analytics_hr.ml_features_org` o
CROSS JOIN rentang r;


-- ---------- 4. Workforce Forecast ----------
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.prediction_workforce_forecast` AS
SELECT
  forecast_timestamp                        AS month,
  ROUND(forecast_value)                     AS forecast_headcount,
  ROUND(prediction_interval_lower_bound)    AS lower,
  ROUND(prediction_interval_upper_bound)    AS upper
FROM ML.FORECAST(
  MODEL `helios-workforce.analytics_hr.workforce_forecast`,
  STRUCT(4 AS horizon, 0.8 AS confidence_level));


-- ---------- 5. Skill Gap (DETERMINISTIK — tanpa model) ----------
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.prediction_skill_gap` AS
SELECT
  employee_key,
  SUM(weighted_gap)                         AS skill_gap_score,
  COUNTIF(shortfall > 0)                    AS jumlah_skill_kurang
FROM `helios-workforce.analytics_hr.fact_skill_gap`
GROUP BY employee_key;

CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.prediction_skill_gap_by_skill` AS
SELECT
  k.skill_name,
  k.category,
  k.strategic_importance,
  SUM(g.weighted_gap)                       AS total_gap,
  -- HANYA yang benar-benar kurang (shortfall > 0). Tanpa filter ini,
  -- angkanya menghitung SEMUA yang dituntut punya skill tersebut —
  -- termasuk yang levelnya sudah memadai, sehingga sangat menyesatkan.
  COUNT(DISTINCT CASE WHEN g.shortfall > 0 THEN g.employee_key END)
                                            AS karyawan_kurang,
  COUNT(DISTINCT g.employee_key)            AS karyawan_dituntut
FROM `helios-workforce.analytics_hr.fact_skill_gap` g
JOIN `helios-workforce.analytics_hr.dim_skill`  k ON k.skill_key = g.skill_key
GROUP BY 1, 2, 3
ORDER BY total_gap DESC;
