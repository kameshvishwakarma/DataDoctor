from pathlib import Path
from collections import OrderedDict
from threading import Lock
import json,logging
import pandas as pd
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from datadoctor import __version__
from datadoctor.ingest import load_bytes, MAX_BYTES
from datadoctor.service import scan,validate_rules
from datadoctor.demo import demo_pair,RULES,experiment
from datadoctor.benchmark import wine_experiment,benchmark_data,corrupt_wine
from datadoctor.security import add_security,credentials
from datadoctor.repair import repair
from datadoctor.engine import quality
from datadoctor.monitor import evaluate
from datadoctor.report import pdf_report
from datadoctor import store

ROOT=Path(__file__).parent
app=FastAPI(title="DataDoctor",version=__version__,description="Local data quality, drift and ML observability API")
credentials()
add_security(app)
app.mount("/assets",StaticFiles(directory=ROOT/"web"),name="assets")
cache=OrderedDict(); lock=Lock()
def cache_get(id):
    with lock:
        if id not in cache: raise HTTPException(404,"Scan is unavailable in this session. Run a new scan.")
        return cache[id]
def save_scan(df,ref,name,ref_name,rules,target=None,contamination=.02,alpha=.05,ks_threshold=.10,js_threshold=.10):
    obj=scan(df,ref,name,ref_name,rules,target,contamination,alpha,ks_threshold,js_threshold)
    store.save(obj)
    with lock:
        cache[obj["id"]]={"scan":obj,"df":df,"reference":ref,"repaired":None}
        while len(cache)>6:cache.popitem(last=False)
    return obj
def bad(e):
    logging.getLogger(__name__).warning("Operation rejected: %s",type(e).__name__)
    raise HTTPException(400,str(e)[:500])
@app.get("/",include_in_schema=False)
def index():return FileResponse(ROOT/"web"/"index.html")
@app.get("/api/health")
def health():return {"status":"ok","version":__version__}
@app.post("/api/demo")
def demo():
    df,ref=demo_pair()
    return save_scan(df,ref,"demo_current.csv","demo_reference.csv",RULES,"churn")
@app.post("/api/scan")
def upload(current:UploadFile=File(...),reference:UploadFile|None=File(None),rules:str=Form("{}"),target:str=Form(""),contamination:float=Form(.02),current_table:str=Form(""),reference_table:str=Form(""),alpha:float=Form(.05),ks_threshold:float=Form(.10),js_threshold:float=Form(.10)):
    try:
        if not 0<contamination<=.5: raise ValueError("Contamination must be > 0 and <= 0.5.")
        if not 0<alpha<=.25 or not 0<=ks_threshold<=1 or not 0<=js_threshold<=1:raise ValueError("FDR must be in (0, 0.25]; effect thresholds must be in [0, 1].")
        df=load_bytes(current.filename,current.file.read(MAX_BYTES+1),current_table)
        ref=load_bytes(reference.filename,reference.file.read(MAX_BYTES+1),reference_table) if reference and reference.filename else None
        rules=validate_rules(json.loads(rules))
        return save_scan(df,ref,Path(current.filename).name,Path(reference.filename).name if ref is not None else None,rules,target or None,contamination,alpha,ks_threshold,js_threshold)
    except (ValueError,TypeError,KeyError,UnicodeError,OSError,pd.errors.ParserError) as e:bad(e)
    except Exception as e:
        logging.exception("Scan failed")
        raise HTTPException(400,"Could not parse or analyze the uploaded data. Check format and values.")
@app.post("/api/scan/{id}/rescan")
def rescan(id:str,alpha:float=Body(...),ks_threshold:float=Body(...),js_threshold:float=Body(...)):
    it=cache_get(id);s=it["scan"];conf=s["configuration"]
    try:
        if it["reference"] is None:raise ValueError("A reference dataset is required.")
        return save_scan(it["df"],it["reference"],s["dataset"],s["reference"],s["rules"],conf["target"],conf["contamination"],alpha,ks_threshold,js_threshold)
    except (ValueError,TypeError) as e:bad(e)
@app.get("/api/history")
def hist():return store.history()
@app.delete("/api/history")
def erase():
    store.clear()
    with lock:cache.clear()
    return {"status":"cleared"}
@app.get("/api/scan/{id}")
def saved_scan(id:str):return cache_get(id)["scan"]
@app.get("/api/scan/{id}/json")
def json_report(id:str):
    s=cache_get(id)["scan"]
    return Response(json.dumps(s,indent=2,ensure_ascii=False,allow_nan=False),media_type="application/json",headers={"Content-Disposition":"attachment; filename=datadoctor_report.json"})
@app.get("/api/scan/{id}/pdf")
def pdf(id:str):
    return Response(pdf_report(cache_get(id)["scan"]),media_type="application/pdf",headers={"Content-Disposition":"attachment; filename=datadoctor_report.pdf"})
@app.post("/api/scan/{id}/repair")
def repaired(id:str,actions:list[dict]=Body(...)):
    item=cache_get(id);s=item["scan"]
    try:
        if not actions:raise ValueError("Select at least one repair.")
        if len(actions)>300:raise ValueError("Too many repair actions.")
        out,audit=repair(item["df"],item["reference"],s["rules"],actions)
        q,_=quality(out,item["reference"],s["rules"])
        item["repaired"]=out
        return {"before":s["quality"]["score"],"after":q["score"],"before_rows":s["rows"],"after_rows":len(out),"before_affected":s["quality"]["affected_rows"],"after_affected":q["affected_rows"],"audit":audit}
    except (ValueError,KeyError,TypeError) as e:bad(e)
@app.get("/api/scan/{id}/repair.csv")
def repair_download(id:str):
    out=cache_get(id)["repaired"]
    if out is None:raise HTTPException(409,"Apply repairs first.")
    return Response(out.to_csv(index=False),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=datadoctor_repaired.csv"})
@app.post("/api/scan/{id}/monitor")
def monitor(id:str,target:str=Body(...),prediction:str=Body(...),task:str=Body("classification")):
    item=cache_get(id)
    try:
        cur=evaluate(item["df"],target,prediction,task)
        ref=item["reference"]; baseline=evaluate(ref,target,prediction,task) if ref is not None and target in ref and prediction in ref else None
        changes={k:cur["metrics"][k]-v if v is not None and cur["metrics"].get(k) is not None else None for k,v in baseline["metrics"].items()} if baseline else {}
        alerts=[]
        for k,delta in changes.items():
            if delta is None: continue
            original=baseline["metrics"][k]
            if (k in {"Accuracy","Macro F1","R²"} and delta<-.05) or (k in {"MAE","RMSE"} and delta>max(abs(original)*.2,1e-9)):
                alerts.append(f"{k} degraded against baseline; investigate and evaluate retraining.")
        return {"current":cur,"reference":baseline,"changes":changes,"alerts":alerts}
    except(ValueError,TypeError) as e:bad(e)
@app.post("/api/experiment")
def run_experiment(dataset:str="synthetic"):
    if dataset=="wine":return wine_experiment()
    if dataset!="synthetic":raise HTTPException(400,"Dataset must be synthetic or wine.")
    result=experiment()
    return {**result,"dataset":"Synthetic customer churn","source":"Seeded generated data","f1_average":"binary"}
@app.get("/api/samples/{name}")
def sample(name:str):
    if name not in {"current","reference","predictions","rules","wine_current","wine_reference","wine_rules"}:raise HTTPException(404,"Unknown sample")
    if name.startswith("wine_"):
        tr,te,features,rules=benchmark_data()
        if name=="wine_rules":return Response(json.dumps(rules,indent=2),media_type="application/json",headers={"Content-Disposition":"attachment; filename=wine_rules.json"})
        df=tr if name=="wine_reference" else corrupt_wine(te,.1)[0]
        return Response(df.to_csv(index=False),media_type="text/csv",headers={"Content-Disposition":f"attachment; filename={name}.csv"})
    df,ref=demo_pair()
    if name=="rules":
        return Response(json.dumps(RULES,indent=2),media_type="application/json",headers={"Content-Disposition":"attachment; filename=demo_rules.json"})
    if name=="predictions":
        from datadoctor.demo import make_data
        from sklearn.linear_model import LogisticRegression
        import numpy as np
        tr=make_data(1500,99); df=make_data(600,100,3000,5)
        cols=["age","monthly_spend","tenure_months","support_calls"]
        model=LogisticRegression(max_iter=500).fit(tr[cols],tr.churn)
        df["predicted_churn"]=model.predict(df[cols])
    elif name=="reference":df=ref
    return Response(df.to_csv(index=False),media_type="text/csv",headers={"Content-Disposition":f"attachment; filename=demo_{name}.csv"})
