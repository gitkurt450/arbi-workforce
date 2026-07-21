"""
semantic.py — Semantic Layer (Lapisan 3).

SATU-SATUNYA tempat SQL metrik ditulis. Repository meminta metrik lewat nama;
service, Evidence Engine, dan UI tidak pernah melihat SQL sama sekali.

Perbedaan dari versi sebelumnya:
  1. Nama tabel TERKUALIFIKASI — placeholder {p} diisi sesuai mesin aktif,
     sehingga SQL yang sama jalan di DuckDB (lokal) maupun BigQuery (produksi).
  2. Penyebut voluntary_attrition memakai karyawan AKTIF (bukan seluruh
     dim_employee yang juga memuat 441 orang yang sudah keluar).
  3. Sintaks portabel — FILTER (WHERE ...) diganti CASE WHEN, karena BigQuery
     tidak mendukung klausa FILTER.
  4. METADATA per metrik: grain, sifat aditif, sumber, dan deskripsi bisnis.
     Inilah bagian "governance" — tanpa ini, metrik hanya kamus SQL.
  5. Metrik dari prediction store (Lapisan 2) ikut diekspos.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Kind = Literal["scalar", "series"]
Additivity = Literal["additive", "semi-additive", "non-additive", "n/a"]
Source = Literal["mart", "ml"]


@dataclass(frozen=True)
class Metric:
    """Definisi metrik lengkap dengan metadata governance."""
    name: str
    sql: str
    kind: Kind
    description: str
    grain: str
    additivity: Additivity = "n/a"
    source: Source = "mart"
    owner: str = "Tim Data"
    catatan: str = ""
    # SQL opsional untuk menampilkan BARIS yang mendasari angka ini.
    # Tanpa ini, pengguna hanya melihat hasil akhir tanpa cara memeriksanya.
    sql_rincian: str = ""

    # Dimensions this metric can be filtered on. The SQL must contain a
    # matching placeholder — {f_department} for "department", and so on.
    #
    # Declared per metric rather than assumed, because a filter that silently
    # does nothing is worse than no filter: the reader believes they are
    # looking at one department and are shown the whole organisation.
    filters: tuple[str, ...] = ()


def _m(**kw) -> Metric:
    return Metric(**kw)


# ---------------------------------------------------------------------------
# REGISTRI METRIK
# {p} diganti prefiks tabel sesuai mesin:
#     DuckDB   -> ""                     (tabel di schema main)
#     BigQuery -> "`project.dataset`."   (harus terkualifikasi penuh)
# ---------------------------------------------------------------------------

METRICS: dict[str, Metric] = {

    # ============ KETENAGAKERJAAN ============
    "headcount": _m(
        name="headcount",
        sql="SELECT COUNT(*) AS value FROM {p}dim_employee e "
            "JOIN {p}dim_department d ON d.department_key = e.department_key "
            "JOIN {p}dim_location l ON l.location_key = e.location_key "
            "WHERE e.is_active {f_department} {f_location}",
        kind="scalar",
        filters=("department", "location"),
        description="Employees with active status as of the snapshot date.",
        grain="organisation",
        additivity="semi-additive",
        catatan="Semi-additive: may be summed across units, NEVER across time periods.",
    ),

    "headcount_by_department": _m(
        name="headcount_by_department",
        sql="SELECT department_name AS label, headcount AS value "
            "FROM {p}dim_department ORDER BY headcount DESC",
        kind="series",
        description="Active employees by department.",
        grain="department",
        additivity="semi-additive",
    ),

    "headcount_by_location": _m(
        name="headcount_by_location",
        sql="SELECT country AS label, headcount AS value "
            "FROM {p}dim_location ORDER BY headcount DESC",
        kind="series",
        description="Active employees by country.",
        grain="country",
        additivity="semi-additive",
    ),

    "headcount_trend": _m(
        name="headcount_trend",
        sql="SELECT q.quarter AS label, f.headcount AS value "
            "FROM {p}fact_workforce_snapshot f "
            "JOIN {p}dim_date q ON q.date_key = f.date_key ORDER BY f.date_key",
        kind="series",
        description="Headcount over the last 12 quarters.",
        grain="quarter",
        additivity="semi-additive",
        catatan="Do NOT sum across quarters — this is a snapshot, not a flow.",
    ),

    # ============ ATTRITION ============
    "voluntary_attrition": _m(
        name="voluntary_attrition",
        # The denominator must be filtered alongside the numerator. Filtering
        # only the exits would divide one department's departures by the whole
        # organisation's headcount — a number that looks plausible and is wrong.
        sql="SELECT ROUND(SUM(f.exits) * 1.0 / NULLIF((SELECT COUNT(*) "
            "FROM {p}dim_employee e2 "
            # The inner alias must match the one the filter fragment writes,
            # and shadowing the outer `d` inside a subquery is unambiguous.
            "JOIN {p}dim_department d ON d.department_key = e2.department_key "
            "WHERE e2.is_active {f_department}), 0), 3) AS value "
            "FROM {p}fact_attrition f "
            "JOIN {p}dim_department d ON d.department_key = f.department_key "
            "WHERE 1=1 {f_department}",
        filters=("department",),
        kind="scalar",
        description="Voluntary departures as a share of active employees.",
        grain="organisation",
        additivity="non-additive",
        catatan="Denominator is ACTIVE employees. Using all of dim_employee "
                "(4,000, including leavers) gives 0.110 — which answers a "
                "different question.",
        sql_rincian="SELECT e.employee_key, d.department_name, e.tenure_years, "
                    "e.termination_date "
                    "FROM {p}dim_employee e "
                    "JOIN {p}dim_department d ON d.department_key = e.department_key "
                    "WHERE e.left_company ORDER BY e.termination_date DESC",
    ),

    "attrition_by_department": _m(
        name="attrition_by_department",
        sql="SELECT d.department_name AS label, f.attrition AS value "
            "FROM {p}fact_attrition f "
            "JOIN {p}dim_department d ON d.department_key = f.department_key "
            "ORDER BY f.attrition DESC",
        kind="series",
        description="Attrition rate by department.",
        grain="department",
        additivity="non-additive",
        catatan="Do NOT average these for a company figure — use "
                "SUM(exits)/SUM(active headcount).",
    ),

    # ============ REKRUTMEN ============
    "recruitment_funnel": _m(
        name="recruitment_funnel",
        sql="SELECT stage AS label, candidates AS value "
            "FROM {p}fact_recruitment_funnel ORDER BY stage_order",
        kind="series",
        description="Candidates at each stage of the recruitment funnel.",
        grain="funnel stage",
        additivity="non-additive",
        catatan="Do NOT sum across stages — the same candidate appears in "
                "several and would be counted repeatedly.",
    ),

    "completed_hires": _m(
        name="completed_hires",
        sql="SELECT MAX(CASE WHEN stage = 'Hired' THEN candidates END) AS value "
            "FROM {p}fact_recruitment_funnel",
        kind="scalar",
        description="Hires successfully completed.",
        grain="organisation",
        additivity="additive",
        catatan="Once named `open_vacancies`, which was WRONG — it counts "
                "COMPLETED hires, not open positions. For open positions use "
                "`open_requisitions`.",
    ),

    "open_requisitions": _m(
        name="open_requisitions",
        sql="SELECT COUNT(*) AS value FROM {p}fact_job_requisition WHERE masih_terbuka",
        kind="scalar",
        description="Requisitions still open (no closing date recorded).",
        grain="organisation",
        additivity="additive",
        sql_rincian="SELECT requisition_id, nama_peran, department_name, "
                    "prioritas, tanggal_buka, umur_hari "
                    "FROM {p}fact_job_requisition WHERE masih_terbuka "
                    "ORDER BY umur_hari DESC",
    ),

    "open_requisitions_by_priority": _m(
        name="open_requisitions_by_priority",
        sql="SELECT prioritas AS label, COUNT(*) AS value "
            "FROM {p}fact_job_requisition WHERE masih_terbuka "
            "GROUP BY prioritas ORDER BY value DESC",
        kind="series",
        description="Open requisitions by priority level.",
        grain="priority",
        additivity="additive",
    ),

    "avg_days_to_fill": _m(
        name="avg_days_to_fill",
        sql="SELECT ROUND(AVG(hari_terisi)) AS value "
            "FROM {p}fact_job_requisition WHERE hari_terisi IS NOT NULL",
        kind="scalar",
        description="Average days to fill one requisition.",
        grain="organisation",
        additivity="non-additive",
    ),

    # ============ PEMBELAJARAN ============
    "learning_completion": _m(
        name="learning_completion",
        sql="SELECT program AS label, completion AS value "
            "FROM {p}fact_learning ORDER BY completion DESC",
        kind="series",
        description="Completion rate by learning programme.",
        grain="programme",
        additivity="non-additive",
    ),

    # ============ KOMPENSASI ============
    "avg_salary_by_department": _m(
        name="avg_salary_by_department",
        sql="SELECT d.department_name AS label, f.avg_salary_eur AS value "
            "FROM {p}fact_compensation f "
            "JOIN {p}dim_department d ON d.department_key = f.department_key "
            "ORDER BY f.avg_salary_eur DESC",
        kind="series",
        description="Average salary by department (active employees, latest salary).",
        grain="department",
        additivity="non-additive",
    ),

    "compa_ratio_by_department": _m(
        name="compa_ratio_by_department",
        sql="SELECT d.department_name AS label, f.compa_ratio AS value "
            "FROM {p}fact_compensation f "
            "JOIN {p}dim_department d ON d.department_key = f.department_key",
        kind="series",
        description="Departmental pay position against the company median "
                    "(1.0 = at median).",
        grain="department",
        additivity="non-additive",
        catatan="Benchmarked against the internal median, not an external market survey.",
    ),

    # ============ ORGANISASI ============
    "org_health_by_department": _m(
        name="org_health_by_department",
        sql="SELECT department_name AS label, health AS value "
            "FROM {p}dim_department ORDER BY health DESC",
        kind="series",
        description="Organisation health score by department (0-100).",
        grain="department",
        additivity="non-additive",
    ),

    "engagement_by_department": _m(
        name="engagement_by_department",
        sql="SELECT d.department_name AS label, f.engagement AS value "
            "FROM {p}fact_engagement f "
            "JOIN {p}dim_department d ON d.department_key = f.department_key "
            "ORDER BY f.engagement DESC",
        kind="series",
        description="Engagement score by department (0-1, most recent survey).",
        grain="department",
        additivity="non-additive",
    ),

    # ============ SUKSESI ============
    "succession_coverage": _m(
        name="succession_coverage",
        sql="SELECT ROUND(AVG(coverage), 4) AS value FROM {p}fact_succession",
        kind="scalar",
        description="Share of target roles with at least one ready candidate.",
        grain="organisation",
        additivity="non-additive",
    ),

    "succession_depth_by_role": _m(
        name="succession_depth_by_role",
        sql="SELECT role AS label, ready_now AS value FROM {p}fact_succession "
            "ORDER BY ready_now",
        kind="series",
        description="How many candidates are ready now for each target role.",
        grain="role",
        additivity="additive",
        catatan="Coverage answers whether a role has ANY ready candidate, and "
                "is 100% for every role here — which makes it uninformative. "
                "Depth is what distinguishes a role with one successor from "
                "one with ninety-nine.",
    ),

    "succession_by_role": _m(
        name="succession_by_role",
        sql="SELECT role AS label, coverage AS value "
            "FROM {p}fact_succession ORDER BY coverage",
        kind="series",
        description="Succession coverage by target role.",
        grain="role",
        additivity="non-additive",
    ),

    # ============ RISIKO (heuristik ATAU model, tergantung build mart) ============
    "high_risk_count": _m(
        name="high_risk_count",
        sql="SELECT COUNT(*) AS value FROM {p}dim_employee e "
            "JOIN {p}dim_department d ON d.department_key = e.department_key "
            "WHERE e.is_high_risk {f_department}",
        filters=("department",),
        kind="scalar",
        description="Employees flagged as high risk of leaving.",
        grain="organisation",
        additivity="additive",
        catatan="The source depends on how the mart was built: a heuristic "
                "(153), or model predictions (369) when dbt runs with --vars "
                "'pakai_prediksi_ml: true'.",
        sql_rincian="SELECT e.employee_key, d.department_name, e.tenure_years, "
                    "e.engagement_score, e.attrition_risk "
                    "FROM {p}dim_employee e "
                    "JOIN {p}dim_department d ON d.department_key = e.department_key "
                    "WHERE e.is_high_risk ORDER BY e.attrition_risk DESC NULLS LAST",
    ),

    # ============ PERENCANAAN STRATEGIS ============
    "hiring_need_total": _m(
        name="hiring_need_total",
        sql="SELECT total_kebutuhan_rekrut AS value FROM {p}fact_hiring_plan "
            "ORDER BY tahun LIMIT 1",
        kind="scalar",
        description="Total hiring requirement for the nearest plan year "
                    "(new roles plus replacements).",
        grain="year",
        additivity="additive",
        catatan="The plan figure counts ADDITIONAL positions, not total "
                "headcount for a role. Comparing it directly against active "
                "headcount produces a false conclusion.",
    ),

    "hiring_capacity_years": _m(
        name="hiring_capacity_years",
        sql="SELECT tahun_kapasitas_dibutuhkan AS value FROM {p}fact_hiring_plan "
            "ORDER BY tahun LIMIT 1",
        kind="scalar",
        description="How many years of historical hiring capacity one plan year "
                    "requires. Above 1 means the plan exceeds what has ever "
                    "been achieved.",
        grain="year",
        additivity="non-additive",
    ),

    "hiring_plan_by_year": _m(
        name="hiring_plan_by_year",
        sql="SELECT CAST(tahun AS STRING) AS label, total_kebutuhan_rekrut AS value "
            "FROM {p}fact_hiring_plan ORDER BY tahun",
        kind="series",
        description="Hiring requirement by plan year.",
        grain="year",
        additivity="additive",
    ),

    "future_skill_readiness": _m(
        name="future_skill_readiness",
        sql="SELECT skill_name AS label, rasio_kesiapan AS value "
            "FROM {p}fact_future_skill_readiness ORDER BY rasio_kesiapan",
        kind="series",
        description="Readiness for FUTURE skill requirements "
                    "(0 = not ready, 1 = fully ready).",
        grain="skill",
        additivity="non-additive",
        catatan="Different from `skill_gap_by_skill`, which measures CURRENT "
                "requirements. This one uses future skill requirements.",
    ),

    "internal_mobility_by_year": _m(
        name="internal_mobility_by_year",
        sql="SELECT CAST(tahun AS STRING) AS label, promosi AS value "
            "FROM {p}fact_internal_mobility ORDER BY tahun",
        kind="series",
        description="Internal promotions per year.",
        grain="year",
        additivity="additive",
    ),

    "build_vs_buy_guidance": _m(
        name="build_vs_buy_guidance",
        sql="SELECT skill_name AS label, arahan_bangun_beli AS value "
            "FROM {p}fact_talent_pool WHERE gap_internal IS NOT NULL "
            "ORDER BY gap_internal DESC",
        kind="series",
        description="Guidance on closing a skill gap: train internally, recruit, "
                    "or a mix of both.",
        grain="skill",
        additivity="n/a",
        catatan="Thresholds derived from the distribution of candidate "
                "availability against internal gap, not a fixed number.",
    ),

    # ============ BIAYA & ANGGARAN ============
    "total_payroll_eur": _m(
        name="total_payroll_eur",
        sql="SELECT SUM(p.total_kompensasi_eur) AS value FROM {p}fact_payroll p "
            "JOIN {p}dim_department d ON d.department_key = p.department_key "
            "WHERE 1=1 {f_department}",
        filters=("department",),
        kind="scalar",
        description="Total annual compensation for active employees, in EUR.",
        grain="organisation",
        additivity="additive",
        catatan="Converted to EUR using rates from dim_kurs. Those rates are a "
                "FIXED ASSUMPTION held in a seed file — the source data "
                "contains none. Summing without conversion gives EUR 436M, "
                "which is not a valid figure, instead of EUR 368M.",
        sql_rincian="SELECT d.department_name, p.karyawan, p.gaji_tahunan_eur, "
                    "p.bonus_tahunan_eur, p.total_kompensasi_eur "
                    "FROM {p}fact_payroll p "
                    "JOIN {p}dim_department d ON d.department_key = p.department_key "
                    "ORDER BY p.total_kompensasi_eur DESC",
    ),

    "payroll_by_department": _m(
        name="payroll_by_department",
        sql="SELECT d.department_name AS label, p.total_kompensasi_eur AS value "
            "FROM {p}fact_payroll p "
            "JOIN {p}dim_department d ON d.department_key = p.department_key "
            "ORDER BY p.total_kompensasi_eur DESC",
        kind="series",
        description="Annual compensation cost by department (EUR).",
        grain="department",
        additivity="additive",
    ),

    "attrition_cost_total": _m(
        name="attrition_cost_total",
        sql="SELECT SUM(a.total_biaya_eur) AS value FROM {p}fact_attrition_cost a "
            "JOIN {p}dim_department d ON d.department_key = a.department_key "
            "WHERE 1=1 {f_department}",
        filters=("department",),
        kind="scalar",
        description="Estimated cost of all voluntary departures (EUR).",
        grain="organisation",
        additivity="additive",
        catatan="EVERY component comes from ASSUMPTIONS in "
                "seeds/asumsi_biaya.csv: replacement at 75% of salary, EUR "
                "8,500 per hire, three months of lost productivity. None are "
                "measured in the source data.",
        sql_rincian="SELECT d.department_name, a.jumlah_keluar, "
                    "a.biaya_penggantian_eur, a.biaya_rekrut_eur, "
                    "a.produktivitas_hilang_eur, a.total_biaya_eur "
                    "FROM {p}fact_attrition_cost a "
                    "JOIN {p}dim_department d ON d.department_key = a.department_key "
                    "ORDER BY a.total_biaya_eur DESC",
    ),

    "attrition_cost_by_department": _m(
        name="attrition_cost_by_department",
        sql="SELECT d.department_name AS label, a.total_biaya_eur AS value "
            "FROM {p}fact_attrition_cost a "
            "JOIN {p}dim_department d ON d.department_key = a.department_key "
            "ORDER BY a.total_biaya_eur DESC",
        kind="series",
        description="Estimated attrition cost by department (EUR).",
        grain="department",
        additivity="additive",
    ),

    "budget_projection_by_year": _m(
        name="budget_projection_by_year",
        sql="SELECT CAST(tahun AS STRING) AS label, proyeksi_payroll_eur AS value "
            "FROM {p}fact_budget_projection ORDER BY tahun",
        kind="series",
        description="Projected annual payroll based on the hiring plan (EUR).",
        grain="year",
        additivity="non-additive",
        catatan="Uses the current organisation-wide average salary. It does NOT "
                "account for pay rises, inflation, or differences between "
                "roles.",
    ),

    "recruitment_cost_next_year": _m(
        name="recruitment_cost_next_year",
        sql="SELECT biaya_rekrutmen_eur AS value FROM {p}fact_budget_projection "
            "ORDER BY tahun LIMIT 1",
        kind="scalar",
        description="Estimated recruitment cost for the nearest plan year (EUR).",
        grain="year",
        additivity="additive",
    ),

    # ============ DERET WAKTU ============
    "attrition_monthly": _m(
        name="attrition_monthly",
        sql="SELECT CAST(bulan AS STRING) AS label, attrition_disetahunkan AS value "
            "FROM {p}fact_attrition_monthly ORDER BY bulan",
        kind="series",
        description="Organisation-level monthly attrition, annualised from a "
                    "three-month moving average.",
        grain="month",
        additivity="non-additive",
        catatan="Monthly is ORGANISATION level only. By department it is too "
                "sparse: 49% of cells are empty, averaging 1.5 departures each. "
                "Use attrition_quarterly_by_department instead.",
    ),

    "attrition_exits_monthly": _m(
        name="attrition_exits_monthly",
        sql="SELECT CAST(bulan AS STRING) AS label, keluar_sukarela AS value "
            "FROM {p}fact_attrition_monthly ORDER BY bulan",
        kind="series",
        description="Voluntary departures per month.",
        grain="month",
        additivity="additive",
    ),

    "attrition_quarterly_by_department": _m(
        name="attrition_quarterly_by_department",
        sql="SELECT d.department_name || ' ' || CAST(q.tahun AS STRING) || 'Q' "
            "|| CAST(q.nomor_kuartal AS STRING) AS label, "
            "q.attrition_disetahunkan AS value "
            "FROM {p}fact_attrition_quarterly q "
            "JOIN {p}dim_department d ON d.department_key = q.department_key "
            "WHERE NOT q.volume_terlalu_kecil "
            "ORDER BY q.attrition_disetahunkan DESC",
        kind="series",
        description="Attrition by department and quarter, annualised.",
        grain="department per quarter",
        additivity="non-additive",
        catatan="Cells with fewer than three departures are EXCLUDED — too thin "
                "to interpret alone.",
    ),

    "engagement_trend": _m(
        name="engagement_trend",
        sql="SELECT CAST(tahun AS STRING) AS label, "
            "ROUND(SUM(engagement_rata * responden) / SUM(responden), 2) AS value "
            "FROM {p}fact_engagement_yearly GROUP BY tahun ORDER BY tahun",
        kind="series",
        description="Organisation engagement score by survey year.",
        grain="year",
        additivity="non-additive",
        catatan="Weighted by respondent count, not a simple average across "
                "departments.",
    ),

    "enps_trend": _m(
        name="enps_trend",
        sql="SELECT CAST(tahun AS STRING) AS label, "
            "CAST(ROUND(SUM(enps * responden) / SUM(responden)) AS INT64) AS value "
            "FROM {p}fact_engagement_yearly GROUP BY tahun ORDER BY tahun",
        kind="series",
        description="Organisation eNPS by survey year.",
        grain="year",
        additivity="non-additive",
    ),

    "salary_trend": _m(
        name="salary_trend",
        sql="SELECT CAST(tahun AS STRING) AS label, "
            "CAST(ROUND(SUM(payroll_eur) / SUM(karyawan)) AS INT64) AS value "
            "FROM {p}fact_compensation_yearly GROUP BY tahun ORDER BY tahun",
        kind="series",
        description="Average salary by year (EUR).",
        grain="year",
        additivity="non-additive",
        catatan="Uses the active period exchange rate for ALL years, so the "
                "movement shown comes from salaries rather than currency. "
                "Coverage for 2022 is thin (394 employees).",
    ),

    # ======================================================================
    # METRIK DARI PREDICTION STORE (Lapisan 2 — BigQuery ML)
    # Hanya tersedia setelah ml/run_ml.py 04 dijalankan.
    # ======================================================================

    "attrition_risk_avg": _m(
        name="attrition_risk_avg",
        sql="SELECT ROUND(AVG(p.attrition_risk), 3) AS value "
            "FROM {p}prediction_attrition p "
            "JOIN {p}dim_employee e ON e.employee_key = p.employee_key "
            "WHERE e.is_active",
        kind="scalar",
        description="Average departure risk score across active employees.",
        grain="organisation",
        additivity="non-additive",
        source="ml",
    ),

    "high_risk_count_ml": _m(
        name="high_risk_count_ml",
        sql="SELECT COUNT(*) AS value "
            "FROM {p}prediction_attrition p "
            "JOIN {p}dim_employee e ON e.employee_key = p.employee_key "
            "WHERE e.is_active AND p.attrition_risk > 0.5",
        kind="scalar",
        description="ACTIVE employees scored above 0.5 by the model.",
        grain="organisation",
        additivity="additive",
        source="ml",
        catatan="Filtered to active employees. Without that filter the figure "
                "is 845, including 476 people who have already left.",
    ),

    "attrition_risk_by_department": _m(
        name="attrition_risk_by_department",
        sql="SELECT d.department_name AS label, "
            "ROUND(AVG(p.attrition_risk), 3) AS value "
            "FROM {p}prediction_attrition p "
            "JOIN {p}dim_employee e   ON e.employee_key = p.employee_key "
            "JOIN {p}dim_department d ON d.department_key = e.department_key "
            "WHERE e.is_active "
            "GROUP BY d.department_name ORDER BY value DESC",
        kind="series",
        description="Average departure risk score by department.",
        grain="department",
        additivity="non-additive",
        source="ml",
    ),

    "skill_gap_total": _m(
        name="skill_gap_total",
        sql="SELECT SUM(total_gap) AS value FROM {p}fact_skill_gap_by_skill",
        kind="scalar",
        description="Total organisational skill gap, weighted by criticality.",
        grain="organisation",
        additivity="additive",
        source="mart",
        catatan="Deterministic, not a trained model — required level minus "
                "actual level.",
    ),

    "skill_gap_by_skill": _m(
        name="skill_gap_by_skill",
        sql="SELECT skill_name AS label, total_gap AS value "
            "FROM {p}fact_skill_gap_by_skill ORDER BY total_gap DESC",
        kind="series",
        description="Largest skill gaps across the organisation.",
        grain="skill",
        additivity="additive",
        source="mart",
        catatan="Total gap favours skills required by many people. For the most "
                "acute shortfall, compare people short against people required.",
    ),

    "skill_shortfall_ratio": _m(
        name="skill_shortfall_ratio",
        sql="SELECT skill_name AS label, rasio_kurang AS value "
            "FROM {p}fact_skill_gap_by_skill "
            "WHERE karyawan_dituntut > 0 ORDER BY rasio_kurang DESC",
        kind="series",
        description="Share of people required to hold a skill who fall short of "
                    "the required level.",
        grain="skill",
        additivity="non-additive",
        source="mart",
        catatan="Answers a different question from total gap. Total gap favours "
                "skills required by many people; this ratio reveals where the "
                "shortfall is most concentrated.",
    ),

    "org_risk_by_department": _m(
        name="org_risk_by_department",
        sql="SELECT department_name AS label, org_risk_score AS value "
            "FROM {p}fact_org_risk ORDER BY org_risk_score DESC",
        kind="series",
        description="Organisation risk score by department (0 = healthiest, 1 = weakest).",
        grain="department",
        additivity="non-additive",
        source="mart",
        catatan="Deterministic. The trained version was abandoned due to target "
                "leakage — its label came from one of its own features.",
    ),

    "headcount_forecast": _m(
        name="headcount_forecast",
        sql="SELECT CAST(month AS STRING) AS label, forecast_headcount AS value "
            "FROM {p}prediction_workforce_forecast ORDER BY month",
        kind="series",
        description="Headcount forecast, four quarters ahead.",
        grain="quarter",
        additivity="semi-additive",
        source="ml",
        catatan="Present WITH its confidence interval. Trained on 12 data "
                "points only, so the interval is wide and seasonality cannot be "
                "detected.",
    ),

    "quality_of_hire_avg": _m(
        name="quality_of_hire_avg",
        sql="SELECT ROUND(AVG(qoh_score), 1) AS value "
            "FROM {p}prediction_quality_of_hire",
        kind="scalar",
        description="Average predicted quality-of-hire score (0-100).",
        grain="organisation",
        additivity="non-additive",
        source="ml",
        catatan="A weak model (R2 0.182, MAE 9.4) trained on 196 rows. Treat as "
                "directional, not decisive.",
    ),
}


# ---------------------------------------------------------------------------
# Filter values are never interpolated from user input. Each dimension names
# the column it filters and the table alias it belongs to; the value is checked
# against the dimension's actual contents before any SQL is built.
DIMENSI = {
    "department": {"kolom": "d.department_name", "sumber": "headcount_by_department"},
    "location": {"kolom": "l.country", "sumber": "headcount_by_location"},
}


class SemanticLayer:
    """
    Antarmuka tunggal untuk seluruh metrik.

    Repository memanggil .scalar() atau .series() dengan NAMA metrik.
    Tidak ada lapisan di atas yang boleh menulis SQL sendiri.
    """

    def __init__(self, connection=None, prefix: str | None = None):
        self._cm = connection
        self._prefix = prefix

    # -- koneksi & prefiks tabel ------------------------------------------
    @property
    def cm(self):
        if self._cm is None:
            from backend.data_platform.connection import get_connection
            self._cm = get_connection()
        return self._cm

    @property
    def prefix(self) -> str:
        """Prefiks tabel: kosong untuk DuckDB, terkualifikasi untuk BigQuery."""
        if self._prefix is not None:
            return self._prefix
        cm = self.cm
        if getattr(cm, "backend", "duckdb") == "bigquery":
            s = cm.settings.bigquery
            return f"`{s.project}.{s.dataset}`."
        return ""

    # -- eksekusi ----------------------------------------------------------
    def _sql(self, name: str, filters: dict[str, str] | None = None) -> str:
        if name not in METRICS:
            from backend.exceptions import NotFoundError
            raise NotFoundError("metrik tidak dikenal", metric=name)
        return METRICS[name].sql.format(
            p=self.prefix, **self._fragmen(name, filters))

    # ------------------------------------------------------------ filters
    def nilai_dimensi(self, dimensi: str) -> list[str]:
        """The permitted values for a dimension, read from the data itself."""
        d = DIMENSI.get(dimensi)
        if d is None:
            return []
        try:
            return [str(x[0]) for x in self.series(d["sumber"])]
        except Exception:                            # noqa: BLE001
            return []

    def _fragmen(self, name: str, filters: dict[str, str] | None) -> dict[str, str]:
        """
        Build the SQL fragment for each filter placeholder the metric declares.

        A value not present in the dimension is dropped rather than passed
        through. The alternative is either an injection route, or a query that
        silently returns nothing and looks like a real result.
        """
        m = METRICS.get(name)
        keluar = {f"f_{d}": "" for d in (m.filters if m else ())}
        if not filters or not m:
            return keluar

        for dimensi, nilai in filters.items():
            if dimensi not in m.filters or not nilai:
                continue
            if nilai not in self.nilai_dimensi(dimensi):
                continue
            kolom = DIMENSI[dimensi]["kolom"]
            keluar[f"f_{dimensi}"] = (
                f"AND {kolom} = '{str(nilai).replace(chr(39), chr(39) * 2)}'")
        return keluar

    def filters_for(self, name: str) -> tuple[str, ...]:
        m = METRICS.get(name)
        return m.filters if m else ()

    def metric(self, name: str, filters: dict[str, str] | None = None):
        return self.cm.query(self._sql(name, filters))

    def scalar(self, name: str, filters: dict[str, str] | None = None):
        rows = self.metric(name, filters)
        return rows[0].get("value") if rows else None

    def series(self, name: str,
               filters: dict[str, str] | None = None) -> list[tuple]:
        return [(r["label"], r["value"]) for r in self.metric(name, filters)]

    # -- katalog & governance ---------------------------------------------
    def rincian(self, name: str) -> list[dict]:
        """
        Baris yang mendasari sebuah metrik — untuk drill-down.

        Angka tanpa cara memeriksanya menuntut kepercayaan buta. Metode ini
        mengembalikan data dasarnya, bila metrik itu menyediakannya.
        """
        m = self.definition(name)
        if not m.sql_rincian:
            return []
        return self.cm.query(m.sql_rincian.format(p=self.prefix))

    def punya_rincian(self, name: str) -> bool:
        return bool(METRICS.get(name) and METRICS[name].sql_rincian)

    def catalogue(self) -> list[str]:
        return sorted(METRICS)

    def definition(self, name: str) -> Metric:
        if name not in METRICS:
            from backend.exceptions import NotFoundError
            raise NotFoundError("metrik tidak dikenal", metric=name)
        return METRICS[name]

    def catalogue_detail(self) -> list[dict]:
        """Katalog lengkap dengan metadata — dipakai halaman dokumentasi/Trust Center."""
        return [
            {
                "name": m.name,
                "kind": m.kind,
                "source": m.source,
                "grain": m.grain,
                "additivity": m.additivity,
                "description": m.description,
                "catatan": m.catatan,
                "owner": m.owner,
            }
            for m in sorted(METRICS.values(), key=lambda x: (x.source, x.name))
        ]

    def by_source(self, source: Source) -> list[str]:
        return sorted(n for n, m in METRICS.items() if m.source == source)


_semantic: SemanticLayer | None = None


def semantic() -> SemanticLayer:
    global _semantic
    if _semantic is None:
        _semantic = SemanticLayer()
    return _semantic
