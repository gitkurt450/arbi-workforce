# Operations

How this project is kept running: what lives where, what to do when something
changes, and in which order.

---

## The three places this project lives

| | Holds | Updated by |
|---|---|---|
| **GitHub** | The source — code, models, docs, synthetic data | `git push` |
| **BigQuery** | The warehouse — tables built from dbt models and seeds | `dbt build --target prod` |
| **Cloud Run** | The running application | `gcloud run deploy` |

They are updated separately and in a particular order. Pushing code does not
rebuild the warehouse; rebuilding the warehouse does not redeploy the app.

**The order that matters:** warehouse before deployment. A container that goes
live expecting a column the warehouse does not yet have will fail for every
visitor, and the failure will look like a code problem rather than a sequencing
one.

---

# Part 1 · One-time setup

Do these once. Skip to Part 3 for the routine cycle.

## 1.1 · Check nothing sensitive is about to be published

```powershell
Get-Content .gitignore
```

Four things must be listed. Confirm they are:

| Entry | Why |
|---|---|
| `profiles.yml` | Holds your BigQuery project ID and connection settings |
| `*.json` | Blocks service-account keys, which must never be committed |
| `*.duckdb` | The local database — large, and rebuildable |
| `.venv/` | Your virtual environment |

Then check none of them are already staged:

```powershell
git status --short
```

If `profiles.yml` or any `.json` appears, stop and fix `.gitignore` first. A
credential pushed to a public repository is compromised the moment it lands,
even if deleted a minute later.

## 1.2 · Stage the first push as a sequence of commits

A repository whose entire history is one "initial commit" tells a reviewer
nothing about how it was built. The same files in nineteen commits, following
the order of construction, let someone scan the log and see the shape of the
work in ten seconds.

```powershell
python scripts/unggah_github.py --dry-run
```

It prints the plan and refuses to continue if anything is unaccounted for, or
if a credential would be published.

```powershell
python scripts/unggah_github.py
git log --oneline
```

Then publish:

```powershell
git remote add origin https://github.com/gitkurt450/arbi-workforce.git
git push -u origin main
```

Or in one step: `python scripts/unggah_github.py --push`.

### On dates

Every commit carries today's date. Back-dating them to imply months of work
would be a lie, and a detectable one.

Grouping today's import into logical commits is a different thing. Nothing is
claimed about *when* the work happened; the history describes *what depends on
what*, which is true regardless.

## 1.3 · Repository settings

On GitHub:

- **Description** — *Workforce analytics platform on BigQuery, dbt and Python.
  Every number traceable; every AI answer checked for invented figures.*
- **Website** — `https://arbi-workforce.com`
- **Topics** — `dbt`, `bigquery`, `streamlit`, `data-engineering`,
  `people-analytics`, `llm`
- **Actions** — enable, so CI runs on every push

## 1.4 · Google Cloud, once

```powershell
gcloud config set project helios-workforce

gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```

Two service accounts, doing different jobs:

```powershell
gcloud iam service-accounts create arbi-app --display-name="ARBI Workforce Intelligence"
```

The **application** account reads BigQuery:

```powershell
gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:arbi-app@helios-workforce.iam.gserviceaccount.com" --role="roles/bigquery.dataViewer"

gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:arbi-app@helios-workforce.iam.gserviceaccount.com" --role="roles/bigquery.jobUser"

gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:arbi-app@helios-workforce.iam.gserviceaccount.com" --role="roles/bigquery.resourceViewer"
```

The **build** account reads the source you upload. This one is easy to miss —
Google stopped granting it Editor by default in 2024, and without it the deploy
fails *after* the upload succeeds, which looks like something else entirely:

```powershell
gcloud projects describe helios-workforce --format="value(projectNumber)"
```

```powershell
gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" --role="roles/cloudbuild.builds.builder"
```

## 1.5 · First deployment

```powershell
gcloud run deploy arbi-workforce --source . --region europe-west1 --service-account arbi-app@helios-workforce.iam.gserviceaccount.com --allow-unauthenticated --memory 2Gi --cpu 1 --min-instances 0 --max-instances 3 --timeout 300 --set-env-vars "BQ_ENABLED=1,GOOGLE_CLOUD_PROJECT=helios-workforce,BQ_DATASET=analytics_hr,BQ_LOCATION=EU"
```

Three to five minutes. It prints a `*.run.app` URL — open it and check
**Data Trust → Warehouse → Run the check**. A job ID means the container is
genuinely querying BigQuery under its own identity.

Test on that URL before touching DNS.

---

# Part 2 · Moving the domain from Vercel

The domain was bought through Vercel, so Vercel is both registrar and DNS host.
You do **not** need to transfer it — only to change where it points. A registrar
transfer takes five to seven days and gains nothing here.

## 2.1 · Detach the domain from the old project

While a domain is attached to a Vercel project, Vercel manages its records and
will overwrite your changes.

```
Vercel → old project → Settings → Domains → arbi-workforce.com → Remove
```

This releases the domain from that project. You still own it, and it remains
under **Domains** in your account.

## 2.2 · Prove ownership to Google

```powershell
gcloud domains verify arbi-workforce.com
```

Search Console opens. Choose the **TXT record** method, copy the value, then in
Vercel:

```
Domains → arbi-workforce.com → DNS Records → Add
  Type: TXT   Name: @   Value: google-site-verification=...
```

Wait five to ten minutes, then click Verify.

## 2.3 · Ask Cloud Run for the records

```powershell
gcloud components install beta
```

```powershell
gcloud beta run domain-mappings create --service arbi-workforce --domain arbi-workforce.com --region europe-west1
```

It prints the records to create — usually four A and four AAAA.

## 2.4 · Swap the records

In Vercel's DNS panel, **delete** the ones pointing at Vercel:

| Delete | Recognised by |
|---|---|
| `A` at `@` | value `76.76.21.21` |
| `CNAME` at `www` | value `cname.vercel-dns.com` |

Leave MX and any other TXT records alone — those are usually email.

Then add what Cloud Run printed:

| Type | Name | Value |
|---|---|---|
| A | `@` | four addresses from Google |
| AAAA | `@` | four IPv6 addresses from Google |
| CNAME | `www` | `ghs.googlehosted.com.` |

## 2.5 · Wait, then confirm

```powershell
nslookup arbi-workforce.com
```

Once it resolves to Google addresses rather than `76.76.21.21`:

```powershell
gcloud beta run domain-mappings describe --domain arbi-workforce.com --region europe-west1
```

TLS is issued automatically once DNS resolves — typically fifteen minutes to an
hour, occasionally up to a day.

**Expect a gap.** Between deleting the Vercel records and Google serving the
domain, the site is down. Deploy and test on the `*.run.app` URL first so the
gap is measured in minutes rather than hours.

---

# Part 3 · The routine cycle

This is the part you will use most. **What you changed decides what you run.**

```
                    ┌─────────────────────────┐
                    │  What did you change?   │
                    └───────────┬─────────────┘
            ┌───────────────────┼───────────────────┐
            ▼                   ▼                   ▼
    models/ seeds/       backend/ app/        data/*.csv
    macros/                                          │
            │                   │                    ▼
            │                   │            load_raw_bigquery.py
            │                   │                    │
            ▼                   │                    ▼
    dbt build --target prod ────┼──────────── dbt build --target prod
            │                   │                    │
            └───────────────────┼────────────────────┘
                                ▼
                    python -m pytest -q
                                ▼
                        git commit + push
                                ▼
                        gcloud run deploy
                                ▼
                          verify live
```

## 3.1 · Work locally first

Iterating against DuckDB is free, offline, and takes seconds:

```powershell
python scripts/load_raw.py
dbt build
python -m pytest -q
streamlit run app/main.py
```

Do not develop against BigQuery. Every build costs time, and a mistake is
slower to undo.

## 3.2 · Update the warehouse, if it needs it

| Changed | Needs a warehouse rebuild |
|---|---|
| `models/` `seeds/` `macros/` | **Yes** |
| `backend/` `app/` `scripts/` | No — Python runs where it runs |
| `data/*.csv` | Yes, and reload the raw tables first |
| `Dockerfile` `docs/` `.streamlit/` | No |

```powershell
dbt build --target prod
```

If the CSVs changed:

```powershell
python scripts/load_raw_bigquery.py
dbt build --target prod
```

Then confirm the warehouse actually matches the repository:

```powershell
python scripts/verifikasi_prod.py --target prod
```

It checks tables, seed contents, interface text and headline figures, and names
whatever is behind. If it reports failures, the warehouse is stale — do not
deploy on top of it.

## 3.3 · Run the tests

```powershell
python -m pytest -q
```

Expect **353 passed**. If some are skipped, the local database is out of date;
rebuild it with `python scripts/load_raw.py && dbt build`.

## 3.4 · Publish the source

```powershell
git add .
git status --short
git commit -m "What changed, and why"
git push
```

Read `git status` before committing, every time. It is the last point at which
a stray `profiles.yml` can be caught.

CI runs on push: 174 dbt checks and 353 Python tests, against DuckDB, needing no
credentials.

## 3.5 · Deploy

```powershell
gcloud run deploy arbi-workforce --source . --region europe-west1
```

Settings from the first deploy are remembered, so the short form is enough.
Two to three minutes.

## 3.6 · Verify what is live

```powershell
Invoke-WebRequest -Uri https://arbi-workforce.com -Method Head
```

Then in the application:

1. **Data Trust → Warehouse → Run the check** — a job ID confirms the deployed
   container is querying BigQuery
2. **Ask a Question** — type one and confirm an answer with citations
3. Switch to **Technical** view and confirm the extra panels appear

---

# Part 4 · Common situations

## Fixed a bug in the application code

```powershell
python -m pytest -q
git add . ; git commit -m "Fix …" ; git push
gcloud run deploy arbi-workforce --source . --region europe-west1
```

No warehouse rebuild. Python is not stored in BigQuery.

## Added or changed a dbt model

```powershell
dbt build                                    # locally first
python -m pytest -q
dbt build --target prod
python scripts/verifikasi_prod.py --target prod
git add . ; git commit -m "Add …" ; git push
gcloud run deploy arbi-workforce --source . --region europe-west1
```

## Refreshed the exchange rates

```powershell
python scripts/perbarui_kurs.py --periode 2025-02 --dry-run
python scripts/perbarui_kurs.py --periode 2025-02
dbt build --target prod --vars "{periode_kurs: 2025-02}"
git add seeds/ ; git commit -m "Exchange rates for 2025-02" ; git push
```

No redeployment — the application reads whatever the warehouse holds.

## Retrained the models

```powershell
python ml/run_ml.py 01
python ml/run_ml.py 02
python ml/run_ml.py 03          # read the metrics before continuing
python ml/run_ml.py 04
dbt build --target prod --vars "{pakai_prediksi_ml: true}"
```

Step 03 is not a formality. Look at recall and ROC-AUC for attrition, not
accuracy — with 11% positive labels, always predicting "will stay" is 89%
accurate and finds nobody.

## A deployment made things worse

```powershell
gcloud run revisions list --service arbi-workforce --region europe-west1

gcloud run services update-traffic arbi-workforce --to-revisions REVISION_NAME=100 --region europe-west1
```

Traffic moves back immediately. Cloud Run keeps previous revisions, so this
works even if the current build is broken.

---

# Part 5 · Periodic checks

## Monthly

```powershell
python scripts/perbarui_kurs.py --periode YYYY-MM --dry-run
python scripts/verifikasi_prod.py --target prod
python scripts/bukti_gudang.py --target prod
```

Also glance at billing. Under `--min-instances 0` this should sit near zero.

## Quarterly

- Re-read the **Known limitations** in `README.md` — is anything now fixed, or
  newly untrue?
- Check test coverage under **Data Trust → Data quality**. It has been 59% for
  a while; if you have added models since, it has gone down.
- Update the guides if any figure quoted in them has changed.

---

# Part 6 · What never goes to GitHub

| Never | Why |
|---|---|
| `profiles.yml` | Connection settings and project ID |
| `*.json` service-account keys | A published key is compromised immediately |
| `*.duckdb` | Large, and rebuildable in seconds |
| `.env` | Same reasoning as above |

Everything else is public on purpose. For a portfolio, openness *is* the
argument — the models, the tests, the engineering log and the stated
limitations are what a reviewer can actually check.

If a credential is ever pushed, deleting the file is not enough: it stays in
the history. Revoke it at the source, then rewrite history or start a fresh
repository.

---

# Quick reference

```powershell
# Local development
python scripts/load_raw.py ; dbt build ; python -m pytest -q
streamlit run app/main.py

# Update the warehouse
dbt build --target prod
python scripts/verifikasi_prod.py --target prod

# Publish and deploy
git add . ; git commit -m "…" ; git push
gcloud run deploy arbi-workforce --source . --region europe-west1

# Check what is live
python scripts/bukti_gudang.py --target prod
gcloud run services describe arbi-workforce --region europe-west1
```

**The one rule worth remembering:** warehouse first, then deploy. Everything
else can be reordered without consequence.
