-- ============================================================
-- LAPISAN 2 — LANGKAH 1: TABEL FITUR
-- Jalankan di BigQuery Console (SQL editor), atau:
--   bq query --use_legacy_sql=false < ml/01_feature_tables.sql
--
-- PRASYARAT: dbt build --target prod  -> 96 PASS
-- Ganti PROJECT bila Project ID Anda berbeda.
-- ============================================================

-- ---------- Model 1: Attrition ----------
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.ml_features_employee` AS
SELECT
  e.employee_key,
  d.department_name,
  l.country,
  e.tenure_years,
  e.engagement_score,
  c.compa_ratio,
  e.left_company                       AS attrition_flag      -- LABEL
FROM `helios-workforce.analytics_hr.dim_employee`      e
JOIN `helios-workforce.analytics_hr.dim_department`    d USING (department_key)
JOIN `helios-workforce.analytics_hr.dim_location`      l USING (location_key)
JOIN `helios-workforce.analytics_hr.fact_compensation` c USING (department_key);

-- verifikasi: harus 4000 baris, 441 label positif
SELECT COUNT(*) AS baris, COUNTIF(attrition_flag) AS label_positif
FROM `helios-workforce.analytics_hr.ml_features_employee`;


-- ---------- Model 3: Organization Risk ----------
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.ml_features_org` AS
WITH base AS (
  SELECT
    d.department_key,
    d.department_name,
    d.attrition        AS turnover_rate,
    d.health,
    d.headcount,
    g.engagement,
    g.enps
  FROM `helios-workforce.analytics_hr.dim_department`  d
  JOIN `helios-workforce.analytics_hr.fact_engagement` g USING (department_key)
),
thr AS (
  SELECT APPROX_QUANTILES(health, 2)[OFFSET(1)] AS median_health FROM base
)
SELECT
  base.*,
  base.health < thr.median_health       AS at_risk           -- LABEL
FROM base CROSS JOIN thr;

-- verifikasi: 17 departemen, ~7 at-risk
SELECT COUNT(*) AS departemen, COUNTIF(at_risk) AS at_risk
FROM `helios-workforce.analytics_hr.ml_features_org`;


-- ---------- Model 4: Workforce Forecast ----------
CREATE OR REPLACE TABLE `helios-workforce.analytics_hr.ts_headcount` AS
SELECT q.tanggal_kuartal AS month, f.headcount
FROM `helios-workforce.analytics_hr.fact_workforce_snapshot` f
JOIN `helios-workforce.analytics_hr.dim_date` q USING (date_key)
ORDER BY q.tanggal_kuartal;

-- verifikasi: 12 kuartal, 3278 -> 3360
SELECT COUNT(*) AS kuartal, MIN(headcount) AS terendah, MAX(headcount) AS tertinggi
FROM `helios-workforce.analytics_hr.ts_headcount`;

-- Model 2 (Quality of Hire) dan Model 5 (Skill Gap) TIDAK perlu tabel fitur
-- terpisah: fact_hire_quality dan fact_skill_gap sudah dibuat dbt.
