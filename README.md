# ARBI Workforce Intelligence

**arbi-workforce.com**

A workforce analytics platform built on BigQuery, dbt and Python — where every
number can be traced back to the file it came from, and every AI answer is
checked for invented figures before it is shown.

The demo runs against **Helios Logistics**, a fictional 3,360-person company.

> **Synthetic data. Fictional company. Real pipeline.**
> The 3,360 employees do not exist. The engineering does.

### Three names, three roles

| Name | Role |
|---|---|
| **ARBI Workforce Intelligence** | the platform — what was built |
| **Helios Logistics** | the fictional company in the demo data |
| **Ahmad Kurtubi** | the author |

Product and demo subject carry different names for the same reason vendors
demo against a fictional customer: otherwise a reader cannot tell which is
which. Internal identifiers (`helios_platform`, the BigQuery dataset,
`HeliosGraph`) all refer to the demo environment, so they stay as they are.

---

## Verify it yourself

Claims about architecture are cheap. These are checkable in under a minute.

### The warehouse describes itself

```bash
python scripts/bukti_gudang.py --target prod
```

This asks BigQuery for **its own metadata** — storage sizes, physical row
counts, and recent job history — then runs a live query and reports the result:

```
LIVE QUERY — executed just now
  SELECT COUNT(*) FROM `…analytics_hr.dim_employee` WHERE is_active

  Result         {'headcount': 3360}
  Job ID         bquxjob_5f2a1c_18d9e
  Region         EU
  Bytes scanned  505,856
  Duration       847 ms
  Cache hit      False

PHYSICAL STORAGE — reported by BigQuery, not counted by us
  Table                           Rows       MB  Created
  dim_employee                   4,000    0.482  2026-07-20 19:19:11
  fact_skill_gap                19,244    0.638  2026-07-20 19:19:22
```

The queries behind this are plain `INFORMATION_SCHEMA` selects — read them in
[`backend/governance/warehouse_proof.py`](backend/governance/warehouse_proof.py).
Nothing is hidden, so the claim is not *"trust this output"* but *"here is the
query, run it"*.

Three signals are hard to fake together:

1. **Job IDs change on every run** and follow BigQuery's own format.
2. **Bytes scanned scale with the storage sizes** reported separately.
3. **Latency is 300–2000 ms** against BigQuery versus 1–50 ms on local DuckDB.

Run the same script without `--target prod` and it says so plainly:

```
Running on duckdb (local). No warehouse execution to report — and none is claimed.
```

That honesty is enforced by a test. A proof mechanism that inflates its own
claims is worse than none at all.

### It runs from a clone, without a cloud account

```bash
git clone https://github.com/gitkurt450/arbi-workforce.git && cd arbi-workforce
pip install -r requirements.txt
cp profiles.example.yml profiles.yml
python scripts/load_raw.py && dbt build     # 174 checks
python -m pytest -q                         # 353 tests
streamlit run app/main.py
```

**What works locally: 42 of 47 metrics**, all eight pages, every test, the
knowledge graph, lineage, data quality, evidence packages and the hallucination
check.

**What needs BigQuery: five metrics** that come from trained models —
attrition risk, quality of hire, and the headcount forecast. Also the warehouse
proof panel, since a job ID cannot exist without a warehouse.

The application says which is which rather than showing blanks.

---

## What it does

Ask a question in plain language, get an answer backed by cited evidence:

```
Q: How many employees are at risk of leaving?

A: Voluntary attrition is 13.1% [E1], with 369 employees flagged
   at risk [E2] out of 3,360 active [E4]. Estimated cost of
   turnover is €46.9M [E6] — 12.8% of payroll [E7].

   ✓ Validated · 5 citations · 4 figures checked against evidence

   ⚠ attrition_by_department is non-additive — do not average
     across departments for a company figure.
```

Every `[E#]` links to its source metric, its lineage down to the CSV file, and
the rows behind it.

---

## Architecture

```
24 CSV files
   ↓  scripts/load_raw_bigquery.py        forces all columns to STRING
BigQuery raw tables
   ↓  dbt — 58 models, 174 checks         portable across DuckDB / BigQuery
25 mart tables
   ↓  BigQuery ML — 3 trained + 2 rules
6 prediction stores
   ↓  semantic.py — 47 governed metrics   the only place metric SQL is written
   ↓  repositories/ + services/           composition, caching, validation
   ↓  knowledge/graph.py                  4,114 nodes · 38,384 edges
   ↓  knowledge/rag.py                    10 policy documents, BM25 retrieval
   ↓  evidence/                           cited, validated evidence packages
   ↓  reasoning/gateway.py                LLM gateway + hallucination check
   ↓  reasoning/orchestrator.py           plan · gap check · critique
   ↓  decision/                           options with stated assumptions
   ↓  governance/                         lineage + data quality
   ↓  app/                                Streamlit — 8 pages
```

The application layer never writes SQL. A test scans every page for `SELECT`
and `FROM` and fails the build if it finds them — metric definitions live in
one place so that a number means the same thing everywhere.

Each layer may call only the layer below it. The UI never writes SQL; the LLM
never touches the database. Both rules are enforced by tests.

---

## Design decisions worth defending

| Decision | Why |
|---|---|
| **NetworkX, not Neo4j** | 4,114 nodes fit in memory and rebuild in 0.2s. A graph server would add operational surface without adding capability at this scale. |
| **Exchange rates locked per period** | Daily rates make last month's payroll change with no workforce change — the report stops being reproducible. |
| **Organization risk is a rule, not a model** | The trained version scored a perfect 1.0 because the label was derived from a feature. A rule is honest about what it is. |
| **Digital twin is deterministic** | The uncertainty lives in the assumptions, not the arithmetic. A stochastic model would feel more convincing without being more correct. |
| **Options, not predictions** | "If attrition falls 2 points (assumption, 55% confidence), you save €7.2M" — rather than claiming the intervention will work. |
| **Mock LLM provider by default** | Runs with no setup, and cannot hallucinate: every figure is copied directly from the evidence package. |
| **Three roles, not an agent framework** | Plan, gap-check, critique — each closing a gap that was demonstrated first. Control flow is code; nothing calls itself; the loop is bounded at two rounds. |
| **Warehouse proves itself via INFORMATION_SCHEMA** | A badge can be faked; BigQuery describing its own storage and job history cannot be produced by a local file. |

Full reasoning in [`docs/adr/`](docs/adr/).

---

## What makes the numbers trustworthy

**Headline figures compare against the previous period — where one exists.**
Six do; five are point-in-time snapshots with no history in the warehouse, and
those show no arrow rather than an invented one. Rising attrition is coloured
as bad news, which is not the framework default.

**Every metric carries governance metadata** — grain, additivity, and a usage
note. That note travels all the way into the LLM prompt:

```python
"attrition_by_department": Metric(
    grain="department",
    additivity="non-additive",
    note="Do not average for a company figure — "
         "use SUM(exits)/SUM(active headcount).",
)
```

**Lineage reaches the source file.** Not a diagram — computed from dbt's own
manifest:

```
[metric]     voluntary_attrition
  └ [mart]       fact_attrition
    └ [staging]    stg_employees
      └ [raw]        raw_employees
        └ [file]       data/employees.csv
```

Metrics that depend on assumptions show it. Payroll lineage terminates at
`[seed] kurs_mata_uang` — visibly a manual input, not measured data.

**Hallucination is detected, not hoped against.** Because the model only ever
sees the evidence package, any figure absent from it was invented:

```
[ACCEPTED] Honest — all figures from evidence
[REJECTED] Fabricated figures: 24.7%, 892, 19.3%
[REJECTED] Citation E99 does not exist
[REJECTED] No citations — figures cannot be traced
```

---

## Notable findings in the data

The platform surfaced things that were not visible before it existed:

- **Hiring plan exceeds capacity 3.25×** — 848 hires needed in 2025 against a
  historical capacity of 261.
- **Future skill readiness is 7.6%** for Automation/RPA: 3,046 employees will
  be expected to have it, 230 do.
- **Structural deficit of 124 people per year** — 440 leave, 316 are hired.
- **One manager has 89 direct reports** where 90% of managers have two or fewer.
- **Organization health does not predict turnover here** (r = 0.006) — a
  non-finding the platform reports rather than hides.

---

## Running it

```bash
# Local — no cloud account required
pip install -r requirements.txt
python scripts/load_raw.py
dbt build                                    # 174 checks
python -m pytest -q                          # 353 tests

# The application
streamlit run app/main.py

# Explore
python scripts/demo_evidence.py              # evidence packages
python scripts/demo_decision.py              # options + simulation
python scripts/demo_graph.py                 # org relationships
python scripts/demo_governance.py            # lineage + data quality
python scripts/demo_rag.py                   # policy document retrieval
python scripts/demo_orkestrasi.py --kritik   # the critic catching weak reasoning
python scripts/demo_llm.py --uji-halusinasi  # hallucination detection
python scripts/bukti_gudang.py               # warehouse proof (honest locally)
python scripts/verifikasi_prod.py            # is the warehouse up to date?
```

Against BigQuery, add `--target prod` to dbt and to the scripts.
Setup instructions: [`docs/SETUP.md`](docs/SETUP.md).

---

## Honest limitations

Stated because a project that lists its gaps is more credible than one that
claims none:

- **Test coverage is 59%** — 21 tables have no tests.
- **Critique is rule-based.** It catches causal language, unstated assumptions
  and unlabelled fictional quotations. It will not notice a subtler misreading.
- **Cost figures rest on four stated assumptions**, none measured in the data.
- **No RBAC.** Any user of the code can reach any metric.
- **The policy documents are fictional.** They were written for this demo to
  show retrieval working alongside figures. Every citation says so, and the
  evidence they produce is capped at half the confidence of a measured value.
- **Quality-of-hire model is weak** (R² 0.18, 196 training rows) — reported as
  directional only.
- **The forecast uses 12 quarters.** Confidence intervals are wide and
  seasonality cannot be detected.

---

## The engineering log

[`ENGINEERING-LOG.md`](ENGINEERING-LOG.md) documents thirty-one real faults found while
building this — an inverted exchange rate that would have doubled payroll, a
model that scored a perfect 1.0 through target leakage, line endings that broke
146 models, and a portability guard that turned out to have a blind spot of its
own.

Each entry records the guard that now prevents it from recurring.

---

## Documentation

| Document | Contents |
|---|---|
| [`ENGINEERING-LOG.md`](ENGINEERING-LOG.md) | Bugs found, fixed, and guarded against |
| [`docs/adr/`](docs/adr/) | Architecture decision records |
| [`docs/SETUP.md`](docs/SETUP.md) | BigQuery setup, local development |
| [`docs/DEPLOY.md`](docs/DEPLOY.md) | Deploying to Cloud Run with a custom domain |
| [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Day-to-day runbook: what to run when something changes |
| [`docs/BUILD-NOTES.id.md`](docs/BUILD-NOTES.id.md) | Sequential build notes (Indonesian) |

---

## Author

**Ahmad Kurtubi** — Workforce Analytics Engineering | HR Data & Compensation | AI

Built ARBI end to end — warehouse modelling, machine learning, semantic
governance, and an evidence-first AI layer where every answer can be traced
back to source. The engineering log records every real fault found along the
way, and the guard added for each.

[LinkedIn](https://www.linkedin.com/in/ahmad-kurtubi) ·
[GitHub](https://github.com/gitkurt450/arbi-workforce) ·
[arbi-workforce.com](https://arbi-workforce.com)

*ARBI* comes from **A**hmad **K**u**rt**u**bi**, and also reads as
**A**dvanced **R**esource **B**usiness **I**ntelligence. The name works either
way, which felt right for a platform about people and data.

---

## Licence & data

Code: MIT. Data: synthetic, generated for this project, safe to redistribute.
No real personal data appears anywhere in this repository.
