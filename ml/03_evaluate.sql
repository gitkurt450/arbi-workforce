-- ============================================================
-- LAPISAN 2 — LANGKAH 3: EVALUASI
-- Periksa metriknya masuk akal SEBELUM menulis prediction store.
-- ============================================================

-- Attrition: LIHAT recall & roc_auc, JANGAN accuracy.
-- Dengan 11% label positif, menebak "tidak keluar" terus sudah 89% akurat.
SELECT 'attrition' AS model, *
FROM ML.EVALUATE(MODEL `helios-workforce.analytics_hr.attrition_model`);

-- Quality of Hire: lihat r2_score & mean_absolute_error.
-- R2 sangat tinggi -> CURIGAI kebocoran data, bukan merayakan.
SELECT 'quality_of_hire' AS model, *
FROM ML.EVALUATE(MODEL `helios-workforce.analytics_hr.quality_of_hire_model`);

-- Organization Risk: TIDAK ADA model untuk dievaluasi — kini aturan
-- deterministik. Lihat catatan di 02_train_models.sql.

-- Forecast: periksa kualitas fit ARIMA
SELECT * FROM ML.ARIMA_EVALUATE(
  MODEL `helios-workforce.analytics_hr.workforce_forecast`);
