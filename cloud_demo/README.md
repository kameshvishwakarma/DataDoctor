# DataDoctor | Streamlit Community Cloud demo

A separate, sample-only portfolio application using the original DataDoctor Python analysis engine.
It does not change the FastAPI dashboard, Windows scripts, local database, or root requirements.

## What you can try

- Synthetic customer-churn and UCI Wine sample scans
- Data-health dimensions, profiling, Pearson correlation, schema and rule findings
- Adjustable drift significance and effect thresholds, plus consensus anomaly detection
- Explicit non-destructive repair with a downloadable audit result and repaired CSV
- Actual classification metrics and confusion matrix for 600 synthetic prediction pairs
- Reproducible synthetic and real public Wine controlled-corruption experiments
- PDF and JSON report downloads, plus sample CSVs

The public demo deliberately does not accept arbitrary file uploads, expose SQLite history,
store raw user records, or provide multi-user account management. Each visitor's repair
selection and experiment state are session-local. Shared cached scans and experiments
contain only built-in samples. Use the original local app for private datasets.

Wine dataset citation: UCI Machine Learning Repository, Aeberhard & Forina (1992).
See [data attribution](../data/README.md). Corrupted samples use simulated corruption.

## Deploy on Streamlit Community Cloud

1. Sign in at https://share.streamlit.io/ and connect your GitHub account.
2. Create an app from the existing repository:
   - Repository: `kameshvishwakarma/DataDoctor`
   - Branch: `main`
   - Main file path: `cloud_demo/streamlit_app.py`
   - Advanced settings: Python 3.12 (tested), no secrets required.
3. Select a unique app subdomain if desired, then deploy.
4. Wait for the build; inspect logs for dependency or resource issues.
5. Verify overview (1,020 rows; 189 affected; 5/7 drift), repair, model metrics, and both experiments.
6. Copy the actual assigned URL only after it works.

Community Cloud uses the requirements file beside the entrypoint. The free plan has
resource limitations and may suspend idle apps; no availability guarantee is made.
Do not select a paid hosting option unless intentionally desired.

## Local developer verification

From the repository root (**Python 3.12** recommended):

```bash
python -m venv .venv-cloud
# Activate the virtual environment using your platform's usual command.
python -m pip install -r cloud_demo/requirements.txt
python -m streamlit run cloud_demo/streamlit_app.py
python cloud_demo/smoke_test.py
```

The smoke test uses Streamlit AppTest to exercise all eight views, actual scan KPIs,
selected repair, prediction metrics, both experiments, and sample switching.
It does not replace live deployment or browser visual verification.
