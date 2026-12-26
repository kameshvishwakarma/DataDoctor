# DataDoctor — Intelligent Data Quality & ML Observability

**Version 4.0 (cloud workspace) · MCA Data Science capstone · Kamesh Vishwakarma**

A local-first application for inspecting tabular data, detecting data quality and distribution changes, applying auditable repairs, and evaluating machine-learning predictions. DataDoctor connects data quality engineering, statistical testing, and model observability in one reproducible workflow.

**Python · Pandas · NumPy · SciPy · scikit-learn · FastAPI · SQLite · JavaScript**

![DataDoctor overview showing 1,020 records and 189 affected rows](docs/screenshots/overview.webp)

## Live cloud application

[**Open DataDoctor live demo**](https://datadoctor-kamesh.streamlit.app/)

The public Streamlit-hosted edition uses the original HTML, CSS and JavaScript dashboard
with a session-isolated upload adapter that reuses the Python analysis engine.
Upload CSV, XLSX, JSON, SQLite or flat Parquet files (current and optional reference), run quality
checks and drift/anomaly detection, select repairs and download the repaired CSV.
Bundled samples, PDF/JSON reports, model metrics and benchmarks remain available.
Cloud limits per dataset: 10 MiB, 100,000 rows, 100 columns, 2 million cells,
48 MiB parsed memory. Use non-confidential data only. Free hosting capacity varies.
### Version 4.0 — phases 9–15

| Phase | Implemented |
| --- | --- |
| 9 — Accounts | Single-use recovery code, password changes, invalidated prior credentials, optional private-schema managed PostgreSQL; temporary SQLite fallback. |
| 10 — Pipelines | Import/export reusable versioned JSON recipes, select candidates, validate before/after, explicitly apply to a working copy. |
| 11 — Data assistant | Free local NLP (TF-IDF/cosine similarity) answers supported dataset questions from measured scan statistics; no LLM. |
| 12 — Big data | Flat Parquet uploads in standard mode; local disk-backed exact CSV dedup and CSV/Parquet output, up to 10m rows / 100m cells. Hosted limits unchanged. |
| 13 — EDA | Histogram, box plot, scatter, pairwise correlation, class balance and univariate target associations with JSON summary. |
| 14 — Monitoring | Automatic threshold alerts on new normal scans, policy/history dashboard, local file watcher and optional TLS SMTP delivery. |
| 15 — Integration | Optional dark theme, responsive dashboard, token-protected local integration API, Dockerfile and expanded CI checks. |

See the [v4 operations guide](docs/V4_OPERATIONS.md) for setup, benchmark conditions,
and remaining deployment dependencies. SQLite account persistence is not guaranteed
on Community Cloud; PostgreSQL is supported but requires separately configured
credentials and TLS trust. Email verification is not configured; email alerts
require optional SMTP settings on the local watcher.

### Version 3.0 — phases 4–8

| Phase | Implemented |
| --- | --- |
| 4 — Cleaning Studio | Non-destructive custom operations, row-aligned before/after previews, recipe replay, undo/redo, audit and CSV export. |
| 5 — Large CSV | Streaming CSV mode, up to 1 million rows / 25 MiB / 10 million cells; separate from standard full ML scans. Local file-to-file CLI also included. |
| 6 — Recommendations | Explainable, evidence-based cleaning candidates from missingness, skew, whitespace, type inference and quality findings. Not an LLM. |
| 7 — Workspaces | Optional username/password authentication, per-account projects (summary + recipe), and aggregate scan history. SQLite by default; optional TLS-verified PostgreSQL configuration. |
| 8 — Verification | Regression and access-control tests, bounded uploads/exports, synthetic large-CSV benchmark, CI and setup documentation. |

A development benchmark processed 1,000,000 rows × 2 columns (9.35 MiB CSV)
with duplicate removal and missing-value filling; upload protocol, streaming
processing and export completed in 5.77 s, with peak process RSS of 328 MiB.
This is a development-machine measurement, not a cloud performance guarantee.
Full ML analysis remains limited to 100,000 rows and 10 MiB per file.

**Account storage:** the default hosted SQLite database is deployment-lifetime
only. Free hosting can erase it on restart/redeploy. Durable persistence requires
a configured persistent filesystem or externally managed PostgreSQL database;
the release does not provision a database or claim live durable persistence.
Guest mode still works without signing in. Raw datasets are never saved in
account records; use non-confidential data only.

The original local FastAPI application remains available unchanged; run
the v4 cloud workspace locally through its Streamlit entrypoint.

Deploy using the entrypoint `cloud_demo/streamlit_app.py` (Python 3.12); see the
[cloud guide](cloud_demo/README.md). The earlier native Streamlit layout is available
in `cloud_demo/streamlit_native.py`.

## Project documentation and verification

- [Architecture, data flow and database ER diagram](docs/ARCHITECTURE.md)
- [Deployment and operating guide](docs/V4_OPERATIONS.md)
- [Resume description, viva and demonstration guide](docs/RESUME_AND_VIVA.md)
- [Automated deployment verification](https://github.com/kameshvishwakarma/DataDoctor/actions/workflows/deployment-verification.yml): real Docker image build, HTTP health, SQLite volume restart, and TLS PostgreSQL persistence with a restricted database role. Check the latest run for actual results.
- [Original engine and UI CI](https://github.com/kameshvishwakarma/DataDoctor/actions/workflows/ci.yml)
- [Cloud regression CI](https://github.com/kameshvishwakarma/DataDoctor/actions/workflows/cloud-demo.yml)

The deployment verification uses synthetic accounts and isolated temporary
infrastructure, not the public app's database. Managed PostgreSQL configuration
and live account restart verification are separate operational steps.

## Why DataDoctor?

A model can be trained on valid data but later receive duplicates, missing fields, implausible values, or a shifted population. DataDoctor separates three distinct questions:

- **Quality:** Does the dataset satisfy configured rules?
- **Drift and anomalies:** Has the distribution changed, or are records statistically unusual?
- **Performance:** How well do predictions match actual labels?

Drift and anomaly alerts are investigation signals, not proof that a record is incorrect or that a model has degraded.

## Features

| Module | What it does |
|---|---|
| Data ingestion & profile | CSV, XLSX, JSON and read-only SQLite; statistics, types, distributions, correlation |
| Data quality | Completeness, exact duplicates, unique keys, numeric ranges, allowed categories, timeliness, schema comparison |
| Configurable validation | Visual rule builder with editable JSON; explicit rules and coverage-aware score |
| Drift monitoring | Kolmogorov–Smirnov and chi-square tests, Jensen–Shannon distance, BH-adjusted q-values and adjustable effect thresholds |
| Anomaly detection | IQR, Z-score, Isolation Forest and Local Outlier Factor; consensus flags |
| Non-destructive repair | Selected fixes on a copy, change audit and CSV export |
| Model monitoring | Classification/regression metrics, confusion matrix, macro and per-class scores, majority baseline |
| Experiment lab | Controlled corruption and fixed-model evaluation on synthetic churn and public UCI Wine |
| Reporting & history | PDF/JSON diagnostic exports, SQLite aggregate history, local batch/watch CLI |

## Measured results

### Synthetic demo scan

| Metric | Original | Repaired |
|---|---:|---:|
| Records | 1,020 | 1,000 |
| Rows affected by configured checks | 189 | 0 |
| Data health score | 98.97 | 100.00 |
| Scoring coverage | 90% | 90% |

Twenty exact duplicate records were removed. Five of seven eligible feature distributions were flagged initially at the default thresholds. A score of 100 means the measured checks passed; it does not prove true data accuracy or that drift is resolved.

### Model monitoring

![Actual confusion matrix and per-class metrics from the demo](docs/screenshots/model-evaluation.webp)

600 synthetic prediction pairs: **68.33% accuracy**, **0.6455 macro F1**, 410 correct predictions versus a 64% majority-class baseline. Class-one recall was 49.54%, illustrating why aggregate accuracy is not enough.

### Controlled corruption experiments

| Benchmark | Clean model accuracy | Corrupted accuracy | Repaired accuracy |
|---|---:|---:|---:|
| Synthetic churn (1,225 test rows) | 72.33% | 61.14% | 72.90% |
| UCI Wine (63 test rows) | 98.41% | 66.67% | 100.00% |

Both rows report the highest configured corruption rate (30% **per type**, applied to disjoint groups). Each model is fitted on training data only and evaluated against unchanged held-out labels. The public Wine measurements are real; corruptions are simulated.

![UCI Wine experiment with accuracy across corruption levels](docs/screenshots/wine-experiment.webp)

At the highest Wine corruption level, rule-based precision and recall were both 100%, while Isolation Forest detection F1 was 0%. This shows the utility of known validation rules in this controlled setting. The small test splits and planted errors do not justify general production performance or a universal 100% accuracy claim. See [full results](docs/TEST_RESULTS.md) and the reproducible JSON outputs in `docs/`.

## Architecture

```mermaid
flowchart LR
    A[Input table and optional baseline] --> B[FastAPI ingestion]
    B --> C[Analysis engine]
    C --> D[Quality and schema]
    C --> E[Drift and anomalies]
    C --> F[Model evaluation]
    C --> G[Repair on a copy]
    D --> H[Dashboard]
    E --> H
    F --> H
    G --> H
    H --> I[PDF / JSON / CSV exports]
    C --> J[Aggregate SQLite history]
```

The web interface is served by FastAPI; raw uploads remain in memory with a bounded scan cache. SQLite persists aggregate summaries, not uploaded raw datasets.

## Run locally

### Windows (recommended)

1. Clone or download and extract this repository.
2. Open the repository folder that contains `setup_windows.bat`.
3. Install Python 3.11 or 3.12 if it is not installed.
4. Run the setup launcher in PowerShell:

```powershell
.\setup_windows.bat
```

5. Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and click **Run sample analysis**.

For subsequent runs, use `.\start_windows.bat`. Stop the server with Ctrl+C.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Swagger API docs are at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). See [developer guide](docs/DEVELOPER_GUIDE.md) for detailed rules, API endpoints, CLI, and Docker instructions.

## Reproduce a demo

1. Use the built-in customer churn scan or upload `data/demo_current.csv` with `data/demo_reference.csv` as the baseline. Load the demo validation rules.
2. Inspect profile, quality, drift and anomalies. Adjust KS/JS effect cutoffs and re-scan.
3. Select justified repairs, compare the before/after results, then export a separate CSV.
4. Upload `data/demo_predictions.csv` and evaluate `churn` against `predicted_churn`.
5. In **Experiment lab**, select synthetic churn or UCI Wine and run the controlled benchmark.

Only the generated churn data and the public Wine example are included. See [dataset provenance and attribution](data/README.md).

## Project structure

```text
app.py                 FastAPI endpoints and scan cache
run.py                 Local server launcher
deploy.py              Private hosted launcher
monitor_cli.py         Batch / file-watch scans
datadoctor/            Ingestion, statistics, repair, model metrics, benchmarks
web/                   Dashboard HTML, CSS and JavaScript
data/                  Sample datasets and validation rules
tests/                 Unit, API and view smoke tests
docs/                  Reports, screenshots and developer documentation
.github/workflows/     Continuous integration workflow
```

## Testing and documentation

```bash
python -m unittest discover -s tests -v
node --check web/app.js
```

The release passed 24/24 Python unit/API tests and Node view-generation smoke tests. The included screenshots record the main v2 features tested on Windows. The CI workflow reruns tests in GitHub Actions.

- [Verification and measured results](docs/TEST_RESULTS.md)
- [Developer guide](docs/DEVELOPER_GUIDE.md)
- [Private deployment guide](docs/DEPLOYMENT.md)
- [Resume and viva preparation](docs/RESUME_AND_VIVA.md)

## Scope and limitations

This is a working single-owner educational capstone, not a hardened multi-user service. Raw data and local scan history should not be committed. Anomalies require investigation, imputation does not recover unknown ground truth, and drift alone does not establish model degradation. The default server is local-only. Optional full-app hosting requires HTTPS and private authentication. The separate public cloud edition accepts non-confidential uploads only; use the original local app for sensitive data.

