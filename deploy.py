"""Private HTTPS-hosted single-owner deployment. Fails closed without credentials."""
import os
import uvicorn
from datadoctor.security import credentials
if __name__=="__main__":
    user,password=credentials()
    if not user or not password:raise SystemExit("Hosted deployment requires DATADOCTOR_USERNAME and DATADOCTOR_PASSWORD (16+ characters). Use run.py for localhost.")
    uvicorn.run("app:app",host="0.0.0.0",port=int(os.environ.get("PORT",8000)),workers=1)
