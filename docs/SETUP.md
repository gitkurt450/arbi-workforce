# Setup

Two paths. The local one needs nothing but Python; the cloud one is what makes
the architecture verifiable by others.

---

## Local — no cloud account

Everything runs on DuckDB. Identical models, identical tests.

```bash
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

cp profiles.example.yml profiles.yml
export DBT_PROFILES_DIR=$(pwd)      # Windows: $env:DBT_PROFILES_DIR = $PWD

python scripts/load_raw.py          # 24 CSVs → raw tables
dbt build                           # 163 tests
python -m pytest backend/tests/ -q  # 173 tests
```

**Windows note.** Use `python -m pytest`, not `pytest`. The bare command often
resolves to the system Python, which lacks the virtual environment's packages.

---

## BigQuery

### 1 · Authenticate

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project YOUR_PROJECT_ID
```

`oauth` is used rather than a service-account key — nothing sensitive ends up
on disk.

### 2 · Create the dataset

```sql
CREATE SCHEMA IF NOT EXISTS `YOUR_PROJECT_ID.analytics_hr`
OPTIONS (location = 'EU');
```

The region must match `profiles.yml`. It cannot be changed later.

### 3 · Load the raw data

```bash
pip install google-cloud-bigquery
python scripts/load_raw_bigquery.py --dry-run    # inspect the plan first
python scripts/load_raw_bigquery.py
```

Every column is loaded as `STRING` deliberately, mirroring `all_varchar=true`
locally. Type conversion is the staging layer's job, so the raw load can never
fail on a value it did not expect.

### 4 · Configure and build

Uncomment the `prod:` block in `profiles.yml`, then:

```bash
pip install dbt-bigquery
dbt build --target prod                          # 163 tests
python scripts/verifikasi_semantic.py --target prod
```

### 5 · Train the models (optional)

```bash
python ml/run_ml.py --dry-run
python ml/run_ml.py 01    # feature tables
python ml/run_ml.py 02    # train — 1-3 minutes
python ml/run_ml.py 03    # evaluate — read this before continuing
python ml/run_ml.py 04    # write prediction stores
python ml/run_ml.py 05    # verify + fairness check
```

Step 03 is not a formality. Look at `recall` and `roc_auc` for attrition, not
`accuracy` — with 11% positive labels, always predicting "will stay" is 89%
accurate and finds nobody.

### 6 · Switch the mart to model predictions

```bash
dbt build --target prod --vars 'pakai_prediksi_ml: true'
```

This is opt-in because there is a circular dependency: `dim_employee` supplies
the model's features and also wants to consume its output. An explicit flag
makes the ordering deliberate rather than magical.

---

## Proving the warehouse is real

```bash
python scripts/bukti_gudang.py --target prod
```

This asks BigQuery to describe itself — storage metadata, row counts, recent
job history — then runs a live query and reports its job ID, bytes scanned and
duration.

The queries are plain `INFORMATION_SCHEMA` selects, readable in
`backend/governance/warehouse_proof.py`.

**Job history needs an extra permission.** Reading
`INFORMATION_SCHEMA.JOBS_BY_PROJECT` requires `bigquery.jobs.listAll`. Without
it, storage facts and the live query still work, and the script says which part
is missing rather than failing.

**Running locally reports honestly.** Without `--target prod` the script states
that no warehouse execution occurred and none is claimed. A test enforces this:
a mechanism that overstates its own evidence is worse than none.

### Optional: opening the dataset for public reads

If your organization policy allows it, this is stronger still:

```sql
GRANT `roles/bigquery.dataViewer`
ON SCHEMA `YOUR_PROJECT_ID.analytics_hr`
TO 'allAuthenticatedUsers';
```

Reviewers can then query the data directly, billed to their own project.

Many organizations block this through the **Domain Restricted Sharing** policy
(`constraints/iam.allowedPolicyMemberDomains`). Check with:

```bash
gcloud resource-manager org-policies describe \
  constraints/iam.allowedPolicyMemberDomains --project=YOUR_PROJECT_ID
```

If it is blocked, `bukti_gudang.py` remains the practical alternative.

---

## Checking the warehouse against this repository

Only part of the repository lives in BigQuery. dbt models and seeds are
materialised there; the Python layers are not. After pulling a new version it
is easy to update the code, forget the warehouse, and then puzzle over stale
values on screen.

```
python scripts/verifikasi_prod.py --target prod
```

It checks that expected tables exist and are populated, that seed contents
match the files in this repository, that text destined for the interface has
been rebuilt, and that headline figures are what they should be.

```
VERDICT
  2 of 17 checks are behind:

    - fact_attrition_cost
    - build-vs-buy guidance is English

  The warehouse holds an older version of the dbt models or seeds.
  Rebuild it:

    dbt build --target prod
```

### What does and does not need a rebuild

| Changed | Rebuild required |
|---|---|
| `models/`, `seeds/`, `macros/` | **Yes** — `dbt build --target prod` |
| `backend/`, `app/`, `scripts/` | No — Python runs where you run it |
| `data/*.csv` | Yes — `load_raw_bigquery.py` first, then `dbt build` |
| `Dockerfile`, `docs/` | No |

---

## Updating exchange rates

Rates are locked per reporting period so that past reports reproduce exactly.

```bash
python scripts/perbarui_kurs.py --periode 2025-01 --dry-run
python scripts/perbarui_kurs.py --periode 2025-01
dbt build --target prod --vars 'periode_kurs: 2025-01'
```

Three guards apply:

| Guard | Behaviour |
|---|---|
| Period already exists | rejected unless `--timpa` is given |
| Change exceeds 15% | rejected — usually means the rate direction is inverted |
| Network failure | fails loudly; `--mock` writes fallback values |

The second guard exists because it caught a real bug: the API returns
`1 EUR = 1.4095 SGD`, but the column needs `1 SGD = 0.7095 EUR`. Left
uncorrected, Singapore payroll would have doubled.

---

## Troubleshooting

| Symptom | Cause |
|---|---|
| `Table raw_* was not found` | run `load_raw_bigquery.py` before `dbt build` |
| `No such file: service-account.json` | use `method: oauth`, and delete the `keyfile` line |
| `The operator '<' is reserved` | PowerShell — use `python ml/run_ml.py 01` instead of shell redirection |
| `No module named pytest` | `pip install pytest`, then `python -m pytest` |
| Tests skipped, not failed | local database is missing or stale — the message names the tables needed |
| `Syntax error: Expected ")"` | DuckDB-only SQL reached BigQuery; run `pytest backend/tests/test_portabilitas.py` |

---

## What runs where

| | Local (DuckDB) | BigQuery |
|---|---|---|
| dbt models & tests | ✓ 163 | ✓ 163 |
| Backend tests | ✓ 173 | ✓ 173 |
| Semantic layer | ✓ 37 mart metrics | ✓ 45 metrics |
| BigQuery ML | ✗ | ✓ |
| Query proof (job IDs) | ✗ by design | ✓ |

The ML layer and execution proof are the only things that genuinely require the
cloud. Everything else is identical.
