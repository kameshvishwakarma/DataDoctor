# DataDoctor v4.0 — Cloud deployment and operating guide

The v4 release layers phases 9–15 onto the existing DataDoctor Streamlit dashboard.
The original v2 FastAPI app and Windows launchers are still available. The live
app is [DataDoctor](https://datadoctor-kamesh.streamlit.app/), deployed from
`main` at `cloud_demo/streamlit_app.py`. It is a public educational application,
not a production-certified service; use **non-confidential data only**.

## 9 — Accounts and permanent database

Guest analyses still work. My workspace supports username/password registration,
saved recipes, project history, a password change form and a single-use recovery
code. Generate the code while signed in, authenticate again, and save it privately.
A reset consumes the code and invalidates other authenticated workspace sessions;
changing a password invalidates the old recovery code. Passwords are salted
scrypt hashes; high-entropy recovery codes are stored as hashes. Email verification
and email-based reset are not enabled; this deployment does not have an identity
provider or email delivery credentials.

### Managed PostgreSQL (Supabase compatible)

The app automatically initializes its own tables in the **datadoctor_private**
schema; it does not expose password hashes through the public schema. The database
role should own that isolated schema and have no unrelated privileges. The
default SQLite database is temporary on Community Cloud. A PostgreSQL service
must be provisioned separately; this release does not provision one or migrate
existing accounts. Back up and plan a migration if an earlier PostgreSQL deployment
already used public-schema tables.

1. Create/select a managed PostgreSQL project on a plan you accept. In Supabase,
   consult [secure connection instructions](https://supabase.com/docs/guides/database/psql)
   for the session-pooler connection parameters and the server root CA.
2. As the database administrator, create a dedicated login role using a strong
   generated password and grant ownership of `datadoctor_private` only. The runtime
   role does not need database CREATE privilege when the schema is pre-created. Do not
   expose this schema through the Supabase Data API. For example, after creating
   the dedicated role securely:

   ```sql
   CREATE SCHEMA IF NOT EXISTS datadoctor_private AUTHORIZATION datadoctor_app;
   REVOKE ALL ON SCHEMA datadoctor_private FROM PUBLIC;
   ```

   Do not put actual passwords in SQL history, GitHub, a chat message, or a
   screenshot. Configure access through the provider's secure credential workflow.
3. In Streamlit Community Cloud, open the existing app's
   [Secrets settings](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
   and configure root-level TOML secrets. Use actual connection parameters for
   the isolated database role; examples below are placeholders only:

   ```toml
   DATADOCTOR_DATABASE_URL = "postgresql://ROLE:PASSWORD@HOST:PORT/DATABASE?sslmode=verify-full"
   DATADOCTOR_DB_CA_PEM = """
   -----BEGIN CERTIFICATE-----
   PROVIDER_CA_CERTIFICATE_CONTENT
   -----END CERTIFICATE-----
   """
   ```

   A trusted system CA or trusted `sslrootcert` file in the DSN is also supported.
   TLS certificate and hostname checking are mandatory. Never use plaintext
   transport or bypass certificate verification. The root PEM is written to a
   protected temporary file for libpq. Do not commit `.streamlit/secrets.toml`.
4. Reboot the application after saving secrets. Check My workspace for
   PostgreSQL (configured). Create a disposable test account, save a recipe,
   restart the app and verify the same account and recipe survive. If the
   database is unavailable, guest analysis still works. Do not label cloud
   accounts as durable until this test passes.

For durable local storage instead, set `DATADOCTOR_DB_PATH` to a path on protected
persistent storage before launching. Docker uses the mounted `/data` volume.

## 10 — Reusable cleaning pipelines

Scan an uploaded dataset or the sample. In Cleaning studio, create operations,
then select Cleaning pipelines. Use the studio recipe, import JSON or select
recommendations and append them. Review the editor, preview the whole sequence,
inspect the metrics/audit/before-after table, and select Apply reviewed pipeline.
The original is immutable; undo/redo remains available in Cleaning studio.
Download the working CSV there. Download the pipeline JSON or save it in My
workspace to reuse on a compatible dataset.

Version 1 recipe format:

```json
{"version":1,"steps":[{"op":"drop_duplicates"},{"op":"trim","column":"region"},{"op":"fill_median","column":"amount"}]}
```

Use up to 16 allowlisted operations. Unknown columns, unsupported operations,
empty outputs and oversized working copies are rejected. A preview is not a
commit. Imputation and deduplication require domain judgment.

## 11 — Data assistant

The assistant uses a small fitted TF-IDF vocabulary and cosine similarity to
recognize intent in natural-language questions. It answers with actual scan
metrics and computed statistics, not an external LLM. Supported topics include
missingness, duplicates, quality, drift, anomalies, cleaning, summary,
correlation and class balance. Choose a column for column-specific questions.
Unknown intents are declined rather than inventing results. No API key or paid
service is needed, and no data is sent to an AI provider. This is not arbitrary
SQL execution, general-purpose chat or generative AI.

## 12 — Large datasets and Parquet

| Mode | Limits | Available work |
|---|---|---|
| Standard hosted scan | 10 MiB input each, 100k rows, 100 cols, 2m cells, 48 MiB parsed | Full bounded statistical/ML scans and cleaning; CSV/XLSX/JSON/SQLite/flat Parquet |
| Hosted Large CSV | 25 MiB input/output each, 1m rows, 100 cols, 10m cells | Streaming trim, fill/drop missingness, SHA-256 dedup; no full ML |
| Local Big Data CLI | 10m rows, 100 cols, 100m cells; available disk | Streaming trim, missing fill/drop, exact disk-backed SQLite row dedup, CSV or Parquet output |

All limits apply together; larger fields can reduce practical capacity.
Standard Parquet reads only flat scalar types and bounds metadata, declared
expanded size and decoded data. The local CSV-to-Parquet writer intentionally
preserves cleaned values as strings; the normal scanner can infer numeric types.

```bash
python -m pip install -r cloud_demo/requirements.txt
python cloud_demo/bigdata.py input.csv cleaned.parquet --trim --deduplicate --fill Unknown
```

The local command uses record streaming, an optional exact SQLite row-key index,
and PyArrow batch conversion. It is **not** distributed Spark/DuckDB processing;
the 10m cap is a local target rather than public cloud capacity. Dedup requires
additional local disk proportional to unique rows. Temporary raw indexed values
are stored on disk and deleted after normal completion; interrupted jobs may
leave temporary files. Run on a dedicated protected disk. No original or existing
output is overwritten.

Development synthetic benchmark (2 columns; not a cloud measurement):
- 1,000,000 records, 9.35 MiB CSV, exact disk dedup and missing fill, 999,998 output,
  8.33 seconds.
- 10,000,000 records, 102.99 MiB CSV, trim and missing fill (no dedup),
  10,000,000 output, 30.87 seconds.
- Peak process RSS across these two local streaming jobs: 21.8 MiB. This excludes
  OS filesystem cache and is not a memory or throughput guarantee. Results were
  measured on the development machine on December 26, 2026.

## 13 — Exploratory analysis

The EDA page shows exact accepted-data descriptive statistics, histograms,
categorical distribution, five-number box plot, IQR flags, pairwise-complete
Pearson matrix, and up to 600 deterministic scatter points (correlation over
all complete pairs). Feature associations use Pearson r for regression or
eta-squared for categorical targets, and expose paired sample sizes. The
classification view shows class counts. Exclude identifier-like columns
from heatmaps and feature screening. These are univariate exploratory signals,
not causal claims or a trained model's feature importances. Split training
and testing data before using feature screening in modeling.

## 14 — Monitoring center

On a normal scan, threshold alerts are evaluated automatically and displayed
with the scan's other findings. Monitoring center shows account or browser
session scan history under the *current* policy, including recent scores and
affected-row rates. Signed-in policies persist in the configured database.
A reference is needed to measure drift. A high quality score is not proof
that data is correct, and drift is not proof of reduced accuracy.

For unattended local monitoring, run one-shot commands with the OS scheduler,
or poll a current file and optional reference:

```bash
python monitor_cli.py current.csv --reference reference.csv --watch-seconds 300 --policy thresholds.json
```

Use `--periodic` to rescan even when file timestamps have not changed, for example
to check time-sensitive validation. The command generates JSON, PDF and threshold
alert JSON reports locally. Stop with Ctrl+C. For scheduled execution without a
running watcher use Windows Task Scheduler or cron; the cloud app itself does not
retain uploaded datasets across server restarts or run unattended background scans.

Example thresholds.json:

```json
{"min_health":95,"max_affected_pct":10,"max_drift":0,"max_anomaly_pct":10}
```

Optional local email: set `DATADOCTOR_SMTP_HOST`, `DATADOCTOR_SMTP_PORT`
(default 465, implicit TLS), `DATADOCTOR_SMTP_FROM`, and, if required,
`DATADOCTOR_SMTP_USER` and `DATADOCTOR_SMTP_PASSWORD` in the environment.
Then add `--email-to you@example.com` only with explicit recipient consent.
The watcher sends aggregate threshold messages when the alert set changes.
Transport failure does not delete reports. The live app has no mail credentials;
no actual external email was sent in testing.

## 15 — Run locally, integration API, Docker, and quality checks

```bash
python -m pip install -r cloud_demo/requirements.txt
python -m streamlit run cloud_demo/streamlit_app.py
```

Original functionality and responsive layout remain. The optional dark mode
only changes the browser theme. Run the separate local integration API:

```bash
python -m pip install -r requirements.txt -r cloud_demo/requirements.txt
# Set DATADOCTOR_API_TOKEN securely in your shell (32+ random characters).
python cloud_demo/local_api.py
```

Open `http://127.0.0.1:8001/docs` and provide a Bearer token. POST
`/v4/eda` with a JSON object containing flat `records`, or POST
`/v4/pipeline` with `records` and a versioned `recipe`. The latter returns
a new CSV. 10 MiB request cap and normal-data dimensions apply. The server
binds only to loopback; do not expose it publicly without TLS, access
review, and infrastructure controls.

Docker (optional):

```bash
docker build -f Dockerfile.cloud -t datadoctor-v4 .
docker run --rm -p 127.0.0.1:8501:8501 -v datadoctor-data:/data datadoctor-v4
```

The Dockerfile runs as an unprivileged user and persists SQLite with the named
volume. The default public Streamlit deployment uses no Docker volume.
The [deployment-verification workflow](https://github.com/kameshvishwakarma/DataDoctor/actions/workflows/deployment-verification.yml)
builds and starts the actual Docker image on an Ubuntu runner, checks the HTTP
health endpoint and non-root identity, and runs the Streamlit entrypoint test.
It recreates the container against the named SQLite volume and verifies a saved
account, recipe, monitoring policy and cleaned export survive. It also starts a
disposable PostgreSQL 16 service with verified TLS and pre-created isolated schema,
then seeds and restores project data from separate application containers using
a restricted database role. See the workflow result for observed verification.
This does not prove the external Supabase connection; the final public app must
still be configured with the real provider and checked separately.

Run regression and integration checks:

```bash
python -m unittest discover -s tests -v
python cloud_demo/upload_test.py
python cloud_demo/v3_test.py
python cloud_demo/v4_test.py
python cloud_demo/api_test.py
python cloud_demo/classic_test.py
python cloud_demo/smoke_test.py
node cloud_demo/v3_ui_test.js
node cloud_demo/v4_ui_test.js
```

Tests cover single-use recovery, account isolation, persisted SQLite policy,
non-destructive recipe preview/apply, operation allowlists, bounded Parquet
ingest, exact local cleanup, measured EDA, NLP routing, API authorization and
request limits, HTML escaping and frontend render states. GitHub Actions also
runs the Streamlit startup and original engine smoke tests. Free-host capacity,
external provider availability and multi-user load performance are not certified.
