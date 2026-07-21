# Deploying to Cloud Run

Streamlit needs a long-lived process and a WebSocket connection. Vercel,
Netlify and similar platforms run functions with short execution limits and no
persistent socket, so they cannot host this application — a limitation worth
knowing before buying hosting for it.

Cloud Run is the natural fit here: the warehouse already lives in the same
project, authentication works without a service-account key file, and the
service scales to zero when nobody is using it.

---

## A note on shells

Commands below are written **on one line**. That is deliberate.

Bash continues a line with a backslash; PowerShell uses a backtick. Copying a
bash-style command into PowerShell produces a cascade of parser errors, because
everything after the first `\` is read as a separate expression:

```
ERROR: (gcloud.run.deploy) unrecognized arguments: \
Ausdruck fehlt nach dem unären Operator "--".
```

Single-line commands work identically in both shells. If you prefer to break
them up in PowerShell, use a backtick — and note it must be the *last*
character on the line, with no trailing space.

```powershell
gcloud run deploy arbi-workforce `
  --source . `
  --region europe-west1
```

---

## What you will end up with

```
arbi-workforce.com          → the application, on Cloud Run
github.com/…/helios         → the source
BigQuery analytics_hr       → the warehouse (unchanged)
```

Your existing Vercel deployment can be removed once DNS is switched, or kept as
a landing page on a separate subdomain.

---

## 1 · Enable the services

```
gcloud config set project helios-workforce

gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```

---

## 2 · Give the service its own identity

The application should read BigQuery under an account with exactly the access
it needs — not your personal credentials, and not a downloadable key file.

```
gcloud iam service-accounts create arbi-app --display-name="ARBI Workforce Intelligence"
```

Two role bindings are required — the application must be able to read the data
*and* to run the queries that read it. Missing the second is the most common
cause of a `403` on every page:

```
gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:arbi-app@helios-workforce.iam.gserviceaccount.com" --role="roles/bigquery.dataViewer"

gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:arbi-app@helios-workforce.iam.gserviceaccount.com" --role="roles/bigquery.jobUser"
```

Optional, for the job-history panel under Data Trust:

```
gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:arbi-app@helios-workforce.iam.gserviceaccount.com" --role="roles/bigquery.resourceViewer"
```

No key is ever downloaded. Cloud Run supplies credentials to the container at
runtime, which removes the most common way credentials leak.

---

## 2b · Let Cloud Build read what you upload

Two service accounts are involved, and confusing them costs a failed deploy:

| Account | Role in the process |
|---|---|
| `PROJECT_NUMBER-compute@developer.gserviceaccount.com` | **builds** the image |
| `arbi-app@PROJECT.iam.gserviceaccount.com` | **runs** the app, reads BigQuery |

The one configured above is the second. The first also needs permission —
without it the build fails after the upload succeeds, which is confusing
because most of the output looks healthy:

```
OK Uploading sources...
.  Building Container...
Deployment failed
ERROR: 403: PROJECT_NUMBER-compute@developer.gserviceaccount.com does not have
storage.objects.get access to .../run-sources-PROJECT-europe-west1/...
```

Google changed the defaults in 2024: the compute service account is no longer
granted Editor automatically, so on newer projects it cannot read the source
bucket Cloud Build just wrote to.

Find the project number and grant the build role:

```
gcloud projects describe helios-workforce --format="value(projectNumber)"
```

```
gcloud projects add-iam-policy-binding helios-workforce --member="serviceAccount:PROJECT_NUMBER-compute@developer.gserviceaccount.com" --role="roles/cloudbuild.builds.builder"
```

That single role covers all three things the build needs: reading the uploaded
source from Storage, writing build logs, and pushing the finished image to
Artifact Registry.

IAM changes take up to a minute to propagate. If the retry fails the same way,
wait and try once more before changing anything else.

---

## 3 · Deploy

From the repository root — `--source .` uploads this directory, so the
`Dockerfile` must be present in it:

```
gcloud run deploy arbi-workforce --source . --region europe-west1 --service-account arbi-app@helios-workforce.iam.gserviceaccount.com --allow-unauthenticated --memory 2Gi --cpu 1 --min-instances 0 --max-instances 3 --timeout 300 --set-env-vars "BQ_ENABLED=1,GOOGLE_CLOUD_PROJECT=helios-workforce,BQ_DATASET=analytics_hr,BQ_LOCATION=EU"
```

Cloud Build will ask permission to create an Artifact Registry repository the
first time. Answer yes.

Cloud Build reads the `Dockerfile`, builds the image and deploys it. First run
takes 3–5 minutes; later ones about two.

### Why these settings

| Setting | Reason |
|---|---|
| `--region europe-west1` | Same continent as the EU dataset — a cross-region query pays a latency penalty on every call |
| `--memory 2Gi` | The knowledge graph holds 4,114 nodes in memory; 1Gi is tight |
| `--min-instances 0` | Scales to zero. A cold start costs 10–20 seconds; for a portfolio this is the right trade |
| `--max-instances 3` | A ceiling on cost if the link is shared widely |
| `--allow-unauthenticated` | Public. Remove this if you want it behind a login |

If cold starts bother you, `--min-instances 1` removes them at roughly
$8–12 a month.

---

## 4 · Point the domain at it

Domain mapping lives in the `beta` command group, which may not be installed:

```
gcloud components install beta
```

### Verify ownership

```
gcloud domains verify arbi-workforce.com
```

This opens the Search Console flow. You will add a TXT record at your registrar.

### Map the domain

```
gcloud beta run domain-mappings create --service arbi-workforce --domain arbi-workforce.com --region europe-west1
```

The command prints the DNS records to create — usually four A records and four
AAAA records.

### Update DNS

**Remove the existing Vercel records first**, or the domain will keep resolving
to the old site:

| Type | Name | Value |
|---|---|---|
| A | `@` | *(four addresses printed by the command)* |
| AAAA | `@` | *(four addresses printed by the command)* |
| CNAME | `www` | `ghs.googlehosted.com.` |

Propagation takes 15 minutes to a few hours. Google issues a TLS certificate
automatically once the records resolve.

```
gcloud beta run domain-mappings describe --domain arbi-workforce.com --region europe-west1
```

---

## 5 · Verify it works

```
curl -I https://arbi-workforce.com
```

PowerShell aliases `curl` to `Invoke-WebRequest`, which takes different flags.
Use this instead:

```powershell
Invoke-WebRequest -Uri https://arbi-workforce.com -Method Head
```

In the application itself, open **Data Trust → Warehouse** and press *Run the
check*. A job ID means the deployed container is genuinely querying BigQuery
under its own service account.

---

## Keeping the warehouse fresh

The application only reads. Rebuilding the warehouse stays a deliberate act:

```
dbt build --target prod
```

Run it from your machine, or from CI. Do not put it in the container's start-up
path — a web request should never trigger a warehouse rebuild.

---

## What this costs

For a portfolio site with occasional visitors:

| Item | Estimate |
|---|---|
| Cloud Run (scale to zero) | Usually within the free tier |
| BigQuery storage (~3 MB) | Effectively nothing |
| BigQuery queries | First 1 TB scanned per month is free; this app scans kilobytes |
| Artifact Registry | A few cents |

Expect **under a dollar a month** unless traffic becomes substantial. Set a
budget alert anyway:

```
gcloud billing budgets create --billing-account=YOUR_BILLING_ID --display-name="ARBI" --budget-amount=10USD --threshold-rule=percent=50 --threshold-rule=percent=100
```

---

## Redeploying after a change

```
git push

gcloud run deploy arbi-workforce --source . --region europe-west1
```

Settings from the first deploy are remembered, so the short form is enough for
subsequent releases.

Cloud Run keeps the previous revision, so a bad deploy can be rolled back:

```
gcloud run revisions list --service arbi-workforce --region europe-west1

gcloud run services update-traffic arbi-workforce --to-revisions REVISION_NAME=100 --region europe-west1
```

---

## If you would rather keep Vercel

Vercel still cannot run Streamlit, but it can serve a static landing page:

```
arbi-workforce.com        → Vercel: a one-page introduction
app.arbi-workforce.com    → Cloud Run: the application
```

Map the subdomain instead:

```
gcloud beta run domain-mappings create --service arbi-workforce --domain app.arbi-workforce.com --region europe-west1
```

The trade-off is one extra click between arriving and seeing the work. For a
portfolio, pointing the apex domain straight at the application is usually
better — the work should be the first thing a visitor meets.

---

## Troubleshooting

| Symptom | Cause |
|---|---|
| Container fails to start | Streamlit not bound to `$PORT` — check the `CMD` in the Dockerfile |
| `403` on every query | Service account is missing `bigquery.jobUser` |
| Blank page, socket errors | `--server.enableCORS=false` missing |
| Job history empty under Data Trust | Add `roles/bigquery.resourceViewer` |
| Cold start feels slow | Set `--min-instances 1` |
| Domain still shows the old site | Vercel DNS records were not removed |
| `unrecognized arguments: \` | A bash line continuation pasted into PowerShell — use one line, or a backtick |
| `You do not currently have this command group installed` | Run `gcloud components install beta` |
| `Dockerfile not found` | `--source .` was run from the wrong directory |
| `403 … does not have storage.objects.get access` | The **build** service account needs `roles/cloudbuild.builds.builder` — see step 2b |
| Build fails immediately after a permission change | IAM takes up to a minute to propagate; retry |
