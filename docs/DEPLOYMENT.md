# GitHub and private cloud deployment

## 1. Publish source to your own GitHub repository
You need access to a GitHub account. Create an empty repository named `DataDoctor` (private initially), without a starter README. The archive contains the source, test suite and CI workflow. Extract and open the DataDoctor_v2 folder. Do not add passwords, .venv, personal uploads or scan-history files.

Open PowerShell in the extracted project folder:

```powershell
git init
git add .
git status
git commit -m "DataDoctor v2.0 - data observability capstone"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/DataDoctor.git
git push -u origin main
```

Replace YOUR_USERNAME with your actual username. If a repository already exists, do not force-push; review its history and merge appropriately. GitHub authentication may open a browser. After pushing, check the Actions tab for automated tests. Only make the repo public after reviewing all files. This project does not automatically upload data or create a repository.

## 2. Host a private demonstration
Choose a Docker-capable or Python-compatible host (for example Render) and connect your GitHub repository. Check pricing and the provider's current requirements first. Configure:
- Build: `pip install -r requirements.txt` for a Python service, or use the included Dockerfile.
- Start command (Python): `python deploy.py`.
- Health check: `/api/health`.
- Environment secrets: `DATADOCTOR_USERNAME`, `DATADOCTOR_PASSWORD` (minimum 16 characters, use a unique strong password). Never include these in the source or screenshots.
- Optional persistent SQLite history: `DATADOCTOR_DB` = absolute location on an attached private writable volume. Without persistent disk, history may be lost following a restart or redeploy. Raw scan contents stay in process memory; restart clears them.
- Port: hosting platform PORT variable, default 8000.
- **Single instance / single worker**; no horizontal scaling or multi-user isolation. Ensure HTTPS before authentication or file upload. Hosting can impose request, timeout, memory and body limits. A reverse proxy should limit upload sizes and add rate limiting.
- Do not expose this as a production shared service or accept confidential data. Use included sample data only in portfolio demonstrations. Basic authentication is not a multi-user account system; all authenticated sessions can see/clear the same local history. A private demo is the intended deployment.

After deployment, open the HTTPS URL, log in through the browser's Basic Auth prompt, and run sample analysis. If startup fails, review provider logs, secrets, port and dependencies. Verify restart behavior and access controls. Do not assume the host has been deployed until there is an actual working HTTPS URL.

## 3. Local verification
```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
node --check web/app.js
.\.venv\Scripts\python.exe tests/generate_ui_fixture.py ui-fixture.json
node tests/test_ui.js ui-fixture.json
```
Node is optional for everyday use, needed only for frontend tests. Delete the generated fixture after inspection or keep it outside the repository. It contains generated sample data only.

A Docker build and public HTTPS service have not been verified here. The GitHub and cloud publishing steps need the user's authenticated accounts.
