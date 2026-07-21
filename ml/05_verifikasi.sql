-- ============================================================
-- LAPISAN 2 — LANGKAH 5: VERIFIKASI
-- ============================================================

-- Semua prediction store terisi?
SELECT 'prediction_attrition'             AS tabel, COUNT(*) AS baris,
       '4000 (satu per karyawan)'         AS diharapkan
FROM `helios-workforce.analytics_hr.prediction_attrition`
UNION ALL SELECT 'prediction_quality_of_hire', COUNT(*), '196 (satu per perekrutan)'
FROM `helios-workforce.analytics_hr.prediction_quality_of_hire`
UNION ALL SELECT 'prediction_org_risk', COUNT(*), '17 (satu per departemen)'
FROM `helios-workforce.analytics_hr.prediction_org_risk`
UNION ALL SELECT 'prediction_workforce_forecast', COUNT(*), '4 (kuartal ke depan)'
FROM `helios-workforce.analytics_hr.prediction_workforce_forecast`
UNION ALL SELECT 'prediction_skill_gap', COUNT(*), '3360 (satu per karyawan aktif)'
FROM `helios-workforce.analytics_hr.prediction_skill_gap`
ORDER BY tabel;


-- Berapa karyawan berisiko tinggi menurut MODEL?
--
-- PENTING: prediction_attrition mencakup SELURUH 4.000 karyawan, termasuk
-- 441 yang SUDAH keluar. Untuk daftar retensi yang bisa ditindaklanjuti,
-- saring ke karyawan AKTIF saja — yang sudah pergi tidak perlu diprediksi.
SELECT
  'semua (termasuk yang sudah keluar)' AS populasi,
  COUNT(*)                                       AS jumlah,
  COUNTIF(p.attrition_risk > 0.5)                AS berisiko_tinggi,
  ROUND(AVG(p.attrition_risk), 3)                AS rata_skor
FROM `helios-workforce.analytics_hr.prediction_attrition` p

UNION ALL

SELECT
  'hanya karyawan AKTIF',
  COUNT(*),
  COUNTIF(p.attrition_risk > 0.5),
  ROUND(AVG(p.attrition_risk), 3)
FROM `helios-workforce.analytics_hr.prediction_attrition` p
JOIN `helios-workforce.analytics_hr.dim_employee` e USING (employee_key)
WHERE e.is_active;


-- Ramalan headcount 4 kuartal ke depan
SELECT month, forecast_headcount, lower, upper
FROM `helios-workforce.analytics_hr.prediction_workforce_forecast`
ORDER BY month;


-- Prioritas reskilling: 10 skill dengan gap terbesar
SELECT skill_name, strategic_importance, total_gap, karyawan_kurang, karyawan_dituntut
FROM `helios-workforce.analytics_hr.prediction_skill_gap_by_skill`
LIMIT 10;


-- EVALUASI KEADILAN — jangan dilewati.
-- Perbedaan kecil wajar; selisih besar & konsisten perlu ditindaklanjuti.
SELECT
  r.gender,
  COUNT(*)                                        AS n,
  ROUND(AVG(p.attrition_risk), 3)                 AS rata_skor_risiko,
  ROUND(COUNTIF(p.predicted_leave) / COUNT(*), 3) AS proporsi_ditandai
FROM `helios-workforce.analytics_hr.prediction_attrition` p
JOIN `helios-workforce.analytics_hr.raw_employees`  r ON r.employee_id = p.employee_key
GROUP BY r.gender
ORDER BY r.gender;
