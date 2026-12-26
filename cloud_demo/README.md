# DataDoctor v4.0 cloud workspace

[Open DataDoctor](https://datadoctor-kamesh.streamlit.app/)

The Streamlit Community Cloud edition renders the original DataDoctor dashboard
from the local web assets inside a lightweight Streamlit component. The original
FastAPI/Windows app remains unmodified. Upload and sample scans use the actual
Python analysis engine. No additional account or secret is needed for public use.

## Upload and clean your data

1. Select **New scan → Upload my dataset**.
2. Choose a current dataset and optionally a reference dataset. Confirm the files
   are non-confidential. Advanced configuration supports validation rules,
   anomaly and drift settings, SQLite table names, and excluded target column.
3. Analyze the dataset, review the quality, profile, drift and anomaly pages.
4. Open **Data repair**, select justified repair operations, and apply to a separate
   copy. Compare the findings and download **Repaired CSV**.
5. For a guided example, choose **Use sample dataset** instead.

Supported formats: UTF-8 comma-separated CSV, XLSX (first worksheet), flat JSON
array of objects, SQLite (.db/.sqlite/.sqlite3; ordinary tables only), and flat Parquet.
The original data is not overwritten. Missing-value imputation is not recovery
of ground truth; duplicate removal and replacements require review.

## Resource and privacy boundaries

Each current/reference file is bounded to 10 MiB, 100,000 rows, 100 columns,
2,000,000 cells, and 48 MiB of parsed dataframe memory. All limits apply together
(e.g. 100 columns permits at most 20,000 rows). Text cells are capped at 2,048
characters and expanded XLSX data at 40 MiB. Repaired CSV export is capped at
25 MiB. Heavy operations are serialized on the shared free server. Free hosting
can sleep, restart or encounter resource limits. Full ML scans remain bounded; a
separate Large CSV mode supports a million-row streaming target. Quality checks and
repair run over the accepted normal dataset; anomaly model
training uses bounded samples (20,000 for Isolation Forest, 4,000 for LOF).

Only non-confidential datasets should be uploaded to the public app. The app
processes user files in session-local memory, does not intentionally write raw
uploads to disk, keeps one active dataset and optional baseline/repaired copy,
and maintains up to 100 summary entries. Starting a new upload replaces the
active dataset. Clear session history to release the session data; expired
sessions are subject to the hosting platform's session lifecycle. Do not upload
personal, proprietary, regulated, or secret data. The local app is recommended
for sensitive data. This is an educational capstone, not a production-hardened
multi-user system. Inspect CSV values before opening them in spreadsheet tools.

## Phase 4 — Cleaning Studio

Run a normal scan, open **Cleaning studio**, and apply individual operations:
exact duplicate removal, whitespace normalization, mean/median/mode/custom
imputation, dropping rows with missing values, exact value replacement, numeric,
text or datetime conversion, column rename and column removal. The studio
replays up to 16 operations from the immutable original. The preview aligns by
original row positions, shows 12 rows and up to 8 columns at a time, highlights
changed values and identifies removed rows. Undo/redo and recipe/audit downloads
are provided. The original Data repair module and the studio have separate
working copies. Export a new CSV; do not interpret imputed values as true values.

## Phase 5 — Large CSV

Open **Large CSV**, select a UTF-8 CSV and explicitly choose trim, remove rows
with missing values OR fill them with a literal, and/or deduplicate. Operations
run in that order. The processor iterates CSV records instead of building a
full dataframe, and reports input/output counts and missingness by column.
Deduplication stores SHA-256 digests of canonical row values, preserving the
first occurrence; a hash collision is theoretically possible. Input/output
files each have a 25 MiB cap in cloud, as well as 1 million rows, 100 columns,
10 million cells and 2,048 characters per cell. This mode **does not** calculate
full ML anomaly detection, distribution drift, or a model score.
On a development machine, 1,000,000 rows × 2 columns (9.35 MiB) were processed
and exported in 5.77 s (peak RSS 328 MiB). Capacity and timings on shared free
hosting are not guaranteed.

Local streaming CLI bypasses the cloud's 25 MiB byte cap while retaining row,
column and cell limits; it refuses to overwrite the original or existing output:

```bash
python cloud_demo/large_csv.py input.csv cleaned.csv --trim --deduplicate --fill Unknown
```

## Phase 6 — Recommendations

The **Recommendations** page uses explicit heuristics and measured evidence:
missingness, skewness, mixed types, whitespace, duplicates and validation
findings. Each candidate has its reason, review status and, when appropriate,
an operation that can be applied to the studio only after explicit selection.
High-missingness and identifier columns are review-only. No API key, external
AI model, automatic correction or causal claim is involved.

## Phase 7 — Account workspace and database

Guest mode is available without an account. **My workspace** supports
registration, sign-in, sign-out, saving up to 30 projects (recipe + aggregate
summary), restoration onto a compatible uploaded dataset, history (100
aggregate normal scans), deletion of projects/history/account, and session
isolation. Accounts use salted scrypt password hashes, server-side session
identity, parameterized SQL, bounded account attempts and inactivity expiry.
Use a unique password unrelated to important accounts. Sign-in/out replaces
the guest/previous session's raw dataset. Accounts never store raw datasets,
but explicitly saved recipes may contain user-entered values and column names.

Default SQLite is stored on the deployment instance; cloud deployments can
discard it at any restart. For a durable **local** account database, set
`DATADOCTOR_DB_PATH` to a protected persistent path *before* starting Streamlit.
For an externally managed PostgreSQL database, configure
`DATADOCTOR_DATABASE_URL` in the hosting service's secret/environment settings.
For Streamlit Cloud, a root-level secret with that name can supply the
environment variable. Use a dedicated database role that owns only the
DataDoctor tables. TLS certificate/hostname verification is mandatory; configure
a trusted CA using the connection URL (for example sslrootcert=system on
supported libpq versions, or a trusted CA file). Never commit a real connection
URL, credentials or .streamlit/secrets.toml. The schema is initialized on first
account access; no external database was provisioned or verified in this release.
See the database/provider documentation when provisioning.
Authentication is a capstone implementation, not an assurance that confidential
data is safe in a public deployment.

## Phase 8 — Verification and deployment

On Streamlit Community Cloud use the repository's main branch,
`cloud_demo/streamlit_app.py`, and Python 3.12. The native Streamlit layout is
retained as a sample-only fallback.

```bash
pip install -r cloud_demo/requirements.txt
python -m streamlit run cloud_demo/streamlit_app.py
python cloud_demo/upload_test.py
python cloud_demo/classic_test.py
python cloud_demo/smoke_test.py
python cloud_demo/v3_test.py
python cloud_demo/v3_test.py --benchmark
python cloud_demo/upload_test.py --benchmark
```

The upload regression checks all four file formats, paired baselines, file
limits, consent, session isolation, a complete repair and CSV export.
A synthetic 6-column load test with 10k, 50k and 100k rows passed on the
development machine. The largest CSV was about 2.4 MiB; this is not a production
hosting throughput guarantee. The classic test covers the original demo, drift,
repair, exports, models, benchmarks and component initialization.

V3 tests cover before/after previews, recipe validation, undo/redo, export, recommendations, streaming output and limits, account isolation, persisted local SQLite records, password hashing, and session expiry.

## Phases 9–15 (v4)

Read [the v4 operations guide](../docs/V4_OPERATIONS.md) for new pipelines, NLP, EDA, disk-backed 10-million-row local mode, Parquet, recovery codes, monitoring, token API and Docker. The managed PostgreSQL connector uses a private schema and still requires server-side credentials and TLS CA configuration. Cloud storage remains deployment-lifetime SQLite unless configured.
