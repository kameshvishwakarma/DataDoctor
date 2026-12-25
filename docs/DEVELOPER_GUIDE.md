# DataDoctor — Intelligent Data Quality & ML Observability

**MCA Data Science capstone | Version 2.0**

DataDoctor is a local-first data observability application that diagnoses tabular data, compares datasets against a reference, recommends auditable repairs, and measures the effect of controlled data corruption on a real ML model. It does not use a paid API or a large language model. The ML components use scikit-learn; the statistical tests use SciPy.

## New in v2.0
- Visual validation-rule builder with editable JSON and explicit application.
- Adjustable FDR, KS and Jensen–Shannon thresholds; re-run a baseline scan without replacing its previous history.
- Model confusion matrix, per-class metrics, majority-class baseline, prediction-label warnings, JSON export, and regression residual summary.
- Real UCI Wine benchmark using bundled scikit-learn data and controlled corruption; original synthetic benchmark retained.
- Chart axes and labels, model count text and duplicate legend fixes, richer quality warnings, and clearer history when no baseline is supplied.
- Optional single-owner password-protected hosted mode, deployment guide and GitHub Actions CI.

**Upgrade:** Extract v2 into a separate directory. Stop the previous server, then run the v2 setup script. A fresh local history is expected. To migrate old aggregate history, stop both apps and copy the old `data/history.sqlite3` into the new folder (after backing up both databases). v2 migrates the table automatically. Do not upload your history database to GitHub.

See [deployment guide](DEPLOYMENT.md), [resume and viva guide](RESUME_AND_VIVA.md) and [verification results](TEST_RESULTS.md).

## Quick start — Windows

1. Install Python 3.11 or 3.12 from [python.org](https://www.python.org/downloads/). Enable the PATH option during installation.
2. Extract this ZIP fully (don't run the application from inside the archive).
3. Open the DataDoctor_v2 folder and double-click **setup_windows.bat**. The first run creates a virtual environment and downloads dependencies from PyPI. Internet is needed for installation.
4. In Chrome or Edge, open **http://127.0.0.1:8000**.
5. Click **Run sample analysis**. Explore all sections in the navigation.
6. On subsequent runs, double-click **start_windows.bat**. Stop the server with Ctrl+C in its terminal.

### Manual setup (Windows PowerShell)

```powershell
cd DataDoctor_v2
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

### macOS / Linux

```bash
cd DataDoctor_v2
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

The server binds to loopback only. If port 8000 is occupied, run `python -m uvicorn app:app --host 127.0.0.1 --port 8001` and visit port 8001. No cloud account, database server, external CSS, or API key is required.

## Main workflows

| Module | Actual implementation |
|---|---|
| Ingestion | CSV, XLSX (first sheet), JSON array of scalar objects, and read-only SQLite table |
| Profiling | Missingness, cardinality, semantic types, descriptive statistics, histograms and correlation |
| Quality | Missing/required cells, exact duplicates, unique-key rules, types, ranges, category rules, whitespace, freshness |
| Health scoring | Explicit dimension weights, renormalization of available dimensions, coverage displayed |
| Anomaly detection | IQR, z-score, Isolation Forest and novelty-mode LOF; consensus flags |
| Drift detection | KS, categorical chi-square, BH correction, effect sizes, PSI and Wasserstein distance |
| Schema | Added, removed, changed and unverifiable columns compared against reference |
| Repair | User-selected operations on a copy, audit counts, before/after assessment, CSV export |
| Model monitor | Classification and regression metrics with optional labeled baseline comparison and degradation alerts |
| Experiment lab | Reproducible train/test corruption experiments, planted error detection, actual model metrics |
| Diagnostics | Rule-based suspected causes with observed evidence; not confirmed causality |
| Alerts/reports | Dashboard alerts, PDF/JSON exports, local SQLite scan summaries |
| Batch monitoring | Optional local CLI for one-shot or file-change scanning, reports and console alerts |

## Public Wine benchmark
Open **Experiment lab → UCI Wine → Run experiment**. The application loads the public Wine dataset bundled with scikit-learn, with 178 records, 13 chemical measurement features and three class labels. Training and test data are separated before controlled corruption. Compare clean, corrupted and repaired accuracy and macro F1. See the [UCI dataset source](https://archive.ics.uci.edu/dataset/109/wine) for provenance. Wine measurements are real; corruption is simulated. The fixed test set is small. The sample reference/current datasets and validation rules are also available under Help & settings.

## Demo and test data

Customer churn demo data is **synthetic**, with fixed random seeds. It represents customer churn and contains no real customer details. The app's demo scans 1,020 current rows against a 1,500-row baseline. It injects missing values, invalid spend, invalid categories, whitespace, tenure errors and exact duplicates. It shifts age, spend and customer plan distributions. Scans compute results dynamically.

- `data/demo_reference.csv`: clean, synthetic baseline
- `data/demo_current.csv`: current batch with planted issues and drift
- `data/demo_rules.json`: domain-specific validation rules
- `data/demo_predictions.csv`: actual synthetic labels and predictions from a fitted logistic regression model

To scan these files manually, open **New scan**, choose current and reference files, expand Advanced configuration, paste the demo rules JSON, and optionally set churn as excluded anomaly feature. For a visual rule builder, choose **Advanced configuration → Load demo rules**, or add custom column rules and select **Apply builder to JSON**. For model monitoring, upload the predictions CSV and select churn as actual, predicted_churn as prediction, and classification.

## Validation rules

Rules are JSON keyed by existing column names. Available options are type (numeric, categorical, datetime), min, max, allowed, unique, required, trim and timeliness_hours.

```json
{
  "age": {"type": "numeric", "min": 18, "max": 100},
  "customer_id": {"unique": true, "required": true},
  "plan": {"allowed": ["Basic", "Plus", "Premium"], "trim": true},
  "updated_at": {"type": "datetime", "timeliness_hours": 24}
}
```

Freshness uses UTC timestamps, current server time and a five-minute future tolerance. Missing values affect completeness, while freshness and validity use present values. Domain rules are not inferred automatically from arbitrary column names.

## API and scheduled batch scans

With the server running, visit **http://127.0.0.1:8000/docs** for interactive API documentation. Main endpoints:

- POST /api/scan (multipart current, optional reference, rules JSON)
- POST /api/demo
- POST /api/scan/{id}/rescan (JSON alpha, ks_threshold, js_threshold)
- GET /api/scan/{id}
- GET /api/scan/{id}/pdf, /json
- POST /api/scan/{id}/repair (list of selected operations)
- GET /api/scan/{id}/repair.csv
- POST /api/scan/{id}/monitor (target, prediction, task JSON)
- POST /api/experiment
- GET /api/history
- DELETE /api/history (clears local aggregate summaries and cache)

The CLI can run one scan or watch a file for modifications. It creates PDF/JSON reports in reports/ and updates aggregate history. It prints alerts to the terminal; email/SMS are not configured.

```bash
python monitor_cli.py data/demo_current.csv --reference data/demo_reference.csv --rules data/demo_rules.json --target churn
python monitor_cli.py data/demo_current.csv --reference data/demo_reference.csv --rules data/demo_rules.json --target churn --watch-seconds 60
```

The watch tool runs only while its process is open, or can be invoked by your own OS task scheduler. No scheduled task is installed automatically.

## Tests

```bash
python -m unittest discover -s tests -v
node --check web/app.js
```

The second command is optional and requires Node.js. Python tests exercise algorithms, edge cases, file types, API, demo, exports, repair, model monitoring and experiments. See docs/TEST_RESULTS.md for the executed test record.

## Project structure

```text
DataDoctor/
  app.py                    FastAPI routes and bounded in-memory scan cache
  run.py                    local server launcher
  monitor_cli.py            optional batch / watch mode
  datadoctor/
    engine.py               quality, scoring, profiling and anomaly engine
    ingest.py               tabular file handling
    drift.py                statistical feature drift
    repair.py               repair and audit
    monitor.py              labeled model metrics
    demo.py                 synthetic data and controlled ML experiments
    service.py              scan orchestration, diagnosis and alert generation
    store.py                SQLite history
    report.py               PDF diagnostic export
  web/                      responsive HTML, CSS and JavaScript
  data/                     demo CSVs and rules
  tests/                    unittest suites
  docs/                     project report, architecture, concepts, test record
  requirements.txt
  Dockerfile
  setup_windows.bat
  start_windows.bat
```

## Scope and limitations

- This is a working **local, single-user capstone**, not a hardened multi-tenant production platform. Local mode has no authentication by default. Optional hosted mode uses single-owner HTTP Basic authentication behind HTTPS; it is not multi-user access isolation. There is no remote database credential manager, distributed job queue, email/SMS delivery or automatic model retraining. Do not publicly expose local mode.
- Inputs are limited to 25 MB, 150,000 rows and 100 columns; the anomaly engine uses at most 30 numeric features and caps ML fitting samples. Very wide or large files can be slow. Use representative batches.
- Semantic schema comparison is inferred; CSV/XLSX parsers can normalize types and disambiguate duplicated header names. No user-configured column-level schema registry persists between scans; rules travel with each scan.
- Statistical results depend on sample quality, independent observations, size and thresholds. Categorical testing groups uncommon levels; sparse or dependent samples may invalidate asymptotic p-values.
- Score weights, drift effect cutoffs and degradation alert cutoffs are design choices. Unknown dimensions are excluded, making scores across different coverage levels not directly comparable.
- Statistical anomalies need investigation; they are not automatically removed. Repair is not guaranteed to improve quality or model performance. Review data leakage and imputation assumptions.
- The dashboard and JSON report can contain sample raw cells and filenames. PDF is aggregate-only. The local SQLite database stores aggregate history including filenames, column names in alerts, timestamps and counts. Raw uploads are held in memory (six scans max), and are not saved automatically. User-requested repair CSV contains data as is; use care with untrusted formulas when opening in spreadsheet applications.
- The churn demo and experiment are synthetic; Wine uses real public measurements with simulated errors. Neither benchmark demonstrates real-world production performance.
- Docker instructions are supplied for portability but the container image was not built here. Public deployment requires a separate security and operational review.
- Detailed browser visual testing was blocked by the unavailable local browser binary and the separate cloud browser not connecting to the local server. Backend, HTTP and JavaScript syntax verification are recorded in the test results.

## Docker (optional)

```bash
docker build -t datadoctor .
docker run --rm -p 127.0.0.1:8000:8000 -e DATADOCTOR_USERNAME -e DATADOCTOR_PASSWORD datadoctor
```

First set the two environment variables in your shell, with a strong password of at least 16 characters. Docker uses the password-protected launcher; the environment variables are passed without putting their values into command history. For persistent history, mount a writable volume with suitable ownership. Keep network binding local. Docker is not required to use the project.

## Resume

**DataDoctor — Intelligent Data Quality & ML Observability Platform**  
Python, Pandas, SciPy, scikit-learn, FastAPI, SQLite, JavaScript

- Built a modular tabular-data observability application with configurable validation, explainable scoring, drift testing and unsupervised anomaly detection.
- Implemented a non-destructive repair workflow, audit trail, diagnostic reports, API endpoints, and local historical monitoring.
- Designed controlled, seeded ML corruption experiments to measure detector precision/recall and held-out model performance before and after repair.

Before using these bullets, run and understand the code and describe your own role honestly. Replace project claims with actual measured outcomes from your own experiments. Review institution submission and authorship requirements.
