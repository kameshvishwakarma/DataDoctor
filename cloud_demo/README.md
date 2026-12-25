# DataDoctor cloud portfolio demo

[Open the public demo](https://datadoctor-kamesh.streamlit.app/)

This Streamlit Community Cloud edition renders the original DataDoctor dashboard
from `web/index.html`, `web/style.css` and `web/app.js` inside a custom component.
The original FastAPI/Windows app remains unmodified. A small adapter routes the
dashboard's requests to the real Python analysis engine using a session-local
bounded cache and history. No external API, passwords, additional hosting account,
private file uploads, or shared persistent history is required.

## Features and boundaries

- The dark sidebar, dashboard cards, tables, charts, forms, and ten navigation
  views use the original web UI.
- New scan selects one of three bundled samples: synthetic customer churn, public
  UCI Wine or synthetic prediction pairs. Configure validation and drift thresholds.
- Real repair, model metrics, experiments and JSON/PDF/CSV exports remain available.
- Up to six scans and 100 summaries per session; session history is not persisted
  and clearing it does not affect other sessions. No arbitrary file or URL access.
- The API documentation link points to the developer guide; the public demo does
  not expose the local FastAPI API or accept arbitrary uploads.
- Use the original local app for private datasets. A free cloud app may sleep,
  restart or hit resource limits; this is an educational demo, not a production service.

## Deploy or run

On Streamlit Community Cloud, select this repository, branch `main`, and
`cloud_demo/streamlit_app.py`, with Python 3.12. No secrets are needed.

```bash
pip install -r cloud_demo/requirements.txt
python -m streamlit run cloud_demo/streamlit_app.py
```

The pre-existing native Streamlit layout is retained in
`cloud_demo/streamlit_native.py` as a fallback.

## Verify

```bash
python cloud_demo/classic_test.py
python cloud_demo/smoke_test.py
```

The classic test checks sample scans, repairs, model evaluation, benchmark
results, exports, session isolation and component initialization. The native
smoke test verifies the fallback version. Check the live deployment in a fresh
browser session, including navigation and real sample operations.
