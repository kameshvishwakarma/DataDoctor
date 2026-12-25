# DataDoctor cloud workspace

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
array of objects, and SQLite (.db/.sqlite/.sqlite3; ordinary tables only).
The original data is not overwritten. Missing-value imputation is not recovery
of ground truth; duplicate removal and replacements require review.

## Resource and privacy boundaries

Each current/reference file is bounded to 10 MiB, 100,000 rows, 100 columns,
2,000,000 cells, and 48 MiB of parsed dataframe memory. All limits apply together
(e.g. 100 columns permits at most 20,000 rows). Text cells are capped at 2,048
characters and expanded XLSX data at 40 MiB. Repaired CSV export is capped at
25 MiB. Heavy operations are serialized on the shared free server. Free hosting
can sleep, restart or encounter resource limits; million-row support is not
claimed. Quality checks and repair run over the accepted dataset; anomaly model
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

## Deploy and test

On Streamlit Community Cloud use the repository's main branch,
`cloud_demo/streamlit_app.py`, and Python 3.12. The native Streamlit layout is
retained as a sample-only fallback.

```bash
pip install -r cloud_demo/requirements.txt
python -m streamlit run cloud_demo/streamlit_app.py
python cloud_demo/upload_test.py
python cloud_demo/classic_test.py
python cloud_demo/smoke_test.py
python cloud_demo/upload_test.py --benchmark
```

The upload regression checks all four file formats, paired baselines, file
limits, consent, session isolation, a complete repair and CSV export.
A synthetic 6-column load test with 10k, 50k and 100k rows passed on the
development machine. The largest CSV was about 2.4 MiB; this is not a production
hosting throughput guarantee. The classic test covers the original demo, drift,
repair, exports, models, benchmarks and component initialization.
