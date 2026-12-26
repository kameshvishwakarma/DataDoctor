"""Token-protected local v4 HTTP API. Run on loopback only by default.
Example: DATADOCTOR_API_TOKEN=<long-random-token> python cloud_demo/local_api.py
"""
import os, sys, json, hmac
from pathlib import Path
from threading import BoundedSemaphore
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi import FastAPI, Request, HTTPException, Security
from fastapi.security import HTTPBearer
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool
from cloud_ingest import MAX_BYTES, parse_upload
from classic_backend import repaired_csv
from pro_backend import parse_recipe
from studio import execute
from insights import overview
app=FastAPI(title="DataDoctor v4 Local API",version="4.0",docs_url="/docs")
lock=BoundedSemaphore(1)
security=HTTPBearer(auto_error=False)

async def body(request):
    token=os.getenv("DATADOCTOR_API_TOKEN","")
    supplied=request.headers.get("authorization","")
    if len(token)<32:raise HTTPException(503,"Configure a 32+ character API token before use.")
    if not hmac.compare_digest(supplied.encode(),("Bearer "+token).encode()):
        raise HTTPException(401,"Invalid credentials.",headers={"WWW-Authenticate":"Bearer"})
    content=bytearray()
    async for chunk in request.stream():
        if len(content)+len(chunk)>MAX_BYTES:raise HTTPException(413,"Request exceeds 10 MiB.")
        content.extend(chunk)
    try:
        obj=json.loads(content)
        if not isinstance(obj,dict):raise ValueError("Expected object.")
        return obj
    except (ValueError,RecursionError):raise HTTPException(400,"Invalid JSON.")
def compute(obj,operation):
    if not lock.acquire(blocking=False):raise HTTPException(429,"Engine busy.")
    try:
        df=parse_upload("request.json",json.dumps(obj.get("records"),allow_nan=False).encode())
        if operation=="eda":return overview(df)
        recipe=parse_recipe(obj.get("recipe"))
        out,_,_=execute(df,recipe["steps"])
        return Response(repaired_csv(out),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=cleaned.csv"})
    except (ValueError,TypeError) as exc:raise HTTPException(400,str(exc)[:300]) from exc
    finally:lock.release()

@app.get("/health")
def health():return {"status":"ok","version":"4.0"}

@app.post("/v4/eda",dependencies=[Security(security)],openapi_extra={"requestBody":{"required":True,"content":{"application/json":{"schema":{"type":"object","properties":{"records":{"type":"array","items":{"type":"object"}}},"required":["records"]},"example":{"records":[{"age":20},{"age":30}]}}}}})
async def eda(request:Request):return await run_in_threadpool(compute,await body(request),"eda")

@app.post("/v4/pipeline",dependencies=[Security(security)],openapi_extra={"requestBody":{"required":True,"content":{"application/json":{"schema":{"type":"object","properties":{"records":{"type":"array","items":{"type":"object"}},"recipe":{"type":"object"}},"required":["records","recipe"]},"example":{"records":[{"age":20},{"age":20}],"recipe":{"version":1,"steps":[{"op":"drop_duplicates"}]}}}}}})
async def pipeline(request:Request):return await run_in_threadpool(compute,await body(request),"pipeline")

if __name__=="__main__":
    import uvicorn
    uvicorn.run(app,host="127.0.0.1",port=8001,access_log=False)
