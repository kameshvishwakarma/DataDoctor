"""Session-local bounded upload and sample adapter for the original DataDoctor dashboard."""
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import base64
import json
import io
import math
import re
import time
import binascii
from threading import BoundedSemaphore
from cloud_ingest import parse_upload, file_name, MAX_BYTES, MAX_FRAME_BYTES
import pandas as pd
from datadoctor.demo import demo_pair, RULES, experiment
from datadoctor.benchmark import benchmark_data, corrupt_wine, wine_experiment
from datadoctor.service import scan, validate_rules
from datadoctor.engine import quality
from datadoctor.repair import repair
from datadoctor.monitor import evaluate
from datadoctor.report import pdf_report

ROOT = Path(__file__).resolve().parents[1]
CHUNK_BYTES = 512 * 1024
UPLOAD_TTL = 180
WORK_LOCK = BoundedSemaphore(1)  # protect shared free-tier compute
FILES = {"current":"demo_current.csv","reference":"demo_reference.csv","predictions":"demo_predictions.csv",
         "rules":"demo_rules.json","wine_current":"wine_current.csv","wine_reference":"wine_reference.csv","wine_rules":"wine_rules.json"}

@lru_cache(maxsize=2)
def benchmark_result(name):
    if name == "wine":
        return wine_experiment()
    if name != "synthetic":
        raise ValueError("Choose synthetic or wine.")
    return {**experiment(), "dataset":"Synthetic customer churn", "source":"Seeded generated data", "f1_average":"binary"}

def sample_data(name, baseline=True):
    if name == "churn":
        df, ref = demo_pair()
        current, reference, rules, target = "demo_current.csv", "demo_reference.csv", RULES, "churn"
    elif name == "wine":
        ref, clean, _, rules = benchmark_data()
        df, _ = corrupt_wine(clean, .10)
        current, reference, target = "wine_current.csv", "wine_reference.csv", "target"
    elif name == "predictions":
        df = pd.read_csv(ROOT / "data" / FILES["predictions"])
        ref, reference, rules, target = None, None, {}, "churn"
        current = FILES["predictions"]
    else:
        raise ValueError("Select one of the included sample datasets.")
    return df, ref if baseline else None, current, reference if baseline else None, rules, target

def download(content, mime, name):
    return {"download":base64.b64encode(content).decode("ascii"), "mime":mime, "filename":name}

def repaired_csv(df):
    # Bound export memory and output size. Keep cell contents unchanged.
    if int(df.memory_usage(index=True,deep=True).sum())>MAX_FRAME_BYTES:
        raise ValueError("Repaired data exceeds the 48 MiB memory budget.")
    output=io.BytesIO()
    for start in range(0,len(df),1000):
        content=df.iloc[start:start+1000].to_csv(index=False,header=start==0).encode("utf-8")
        if output.tell()+len(content)>25*1024*1024:
            raise ValueError("Repaired CSV exceeds 25 MiB. Divide the dataset into smaller files.")
        output.write(content)
    return output.getvalue()

def bounds(body):
    c = float(body.get("contamination", .02))
    a = float(body.get("alpha", .05))
    k = float(body.get("ks_threshold", .10))
    j = float(body.get("js_threshold", .10))
    if not all(map(math.isfinite, (c,a,k,j))) or not (0<c<=.5 and 0<a<=.25 and 0<=k<=1 and 0<=j<=1):
        raise ValueError("Check the contamination and drift thresholds.")
    return c,a,k,j

class Workspace:
    def __init__(self):
        self.cache = OrderedDict()
        self.history = []
        self.pending_upload = None
        self.upload_started = 0
        self.last_active = time.monotonic()
    def save(self, df, ref, name, ref_name, rules, target, contamination=.02, alpha=.05, ks_threshold=.10, js_threshold=.10):
        result = scan(df, ref, name, ref_name, rules, target, contamination, alpha, ks_threshold, js_threshold)
        # Keep only the current dataset and optional baseline, never a shared raw-data cache.
        self.cache.clear()
        self.cache[result["id"]] = (result, df, ref, None)
        self.history.insert(0, dict(id=result["id"], created_at=result["created_at"], dataset=name, rows=result["rows"],
            health=result["quality"]["score"], coverage=result["quality"]["coverage"], affected=result["quality"]["affected_rows"],
            drift=result["drift"]["count"], drift_available=int(result["drift"]["available"]), anomaly=result["anomalies"]["count"]))
        self.history = self.history[:100]
        return result
    def sample_scan(self, body):
        df, ref, name, ref_name, defaults, target = sample_data(body.get("sample","churn"), body.get("baseline","yes")=="yes")
        supplied = body.get("rules","")
        rules = validate_rules(json.loads(supplied)) if supplied and supplied.strip()!="{}" else defaults
        if len(rules)>len(df.columns) or any(k not in df.columns for k in rules):
            raise ValueError("Validation rule columns must match the sample.")
        return self.save(df, ref, name, ref_name, rules, target, *bounds(body))
    def clear(self):
        self.pending_upload=None
        self.cache.clear()
        self.history.clear()

    def upload_start(self, body):
        self.pending_upload=None
        if not isinstance(body,dict) or body.get("consent") is not True:
            raise ValueError("Confirm cloud processing of non-confidential files.")
        meta=body.get("files")
        if not isinstance(meta,dict) or "current" not in meta or set(meta)-{"current","reference"}:
            raise ValueError("Choose a current dataset and optional reference.")
        pending={}
        for role,entry in meta.items():
            if not isinstance(entry,dict) or type(entry.get("size")) is not int or not 0<entry["size"]<=MAX_BYTES:
                raise ValueError("Each uploaded file must be non-empty and at most 10 MiB.")
            pending[role]={"name":file_name(entry.get("name")),"size":entry["size"],"bytes":bytearray()}
        self.cache.clear()
        self.pending_upload=pending
        self.upload_started=time.monotonic()
        return {"status":"ready"}

    def upload_chunk(self, body):
        if self.pending_upload is None: raise ValueError("Start the upload again.")
        try:
            role=body["role"]; entry=self.pending_upload[role]
            if type(body.get("offset")) is not int or body["offset"]!=len(entry["bytes"]):
                raise ValueError("Upload chunk is out of order.")
            chunk=base64.b64decode(body["data"],validate=True)
            if not 0<len(chunk)<=CHUNK_BYTES or len(entry["bytes"])+len(chunk)>entry["size"]:
                raise ValueError("Upload exceeds the declared file size.")
            entry["bytes"].extend(chunk)
            return {"received":len(entry["bytes"])}
        except (KeyError,TypeError,ValueError,binascii.Error) as exc:
            self.pending_upload=None
            raise ValueError("Invalid upload chunk. Please retry.") from exc

    def upload_scan(self, body):
        pending=self.pending_upload
        self.pending_upload=None
        if pending is None or any(len(v["bytes"])!=v["size"] for v in pending.values()):
            raise ValueError("The upload did not complete. Select your files again.")
        current=pending["current"]
        df=parse_upload(current["name"],current["bytes"],body.get("current_table",""))
        current["bytes"].clear()
        ref=None; ref_name=None
        if "reference" in pending:
            baseline=pending["reference"]
            ref=parse_upload(baseline["name"],baseline["bytes"],body.get("reference_table",""))
            ref_name=baseline["name"]
            baseline["bytes"].clear()
        pending.clear()
        rules=validate_rules(json.loads(body.get("rules") or "{}"))
        if len(rules)>100: raise ValueError("At most 100 validation rules are supported.")
        if any(k not in df.columns and not rules[k].get("required") for k in rules):
            raise ValueError("Validation rule column names must match the dataset header.")
        target=body.get("target") or None
        if target is not None and target not in df: raise ValueError("Excluded target column is not in the current dataset.")
        return self.save(df,ref,current["name"],ref_name,rules,target,*bounds(body))

    def dispatch(self,method,url,body=None):
        if not isinstance(url,str) or not isinstance(method,str): raise ValueError("Invalid request.")
        now=time.monotonic()
        if now-self.last_active>900: self.clear()
        self.last_active=now
        if self.pending_upload is not None and now-self.upload_started>UPLOAD_TTL: self.pending_upload=None
        # Heavy operations are serialized across sessions, without sharing any uploaded data.
        heavy=(method=="POST" and (url in {"/api/scan","/api/demo"} or isinstance(url,str) and (url.startswith("/api/experiment") or url.startswith("/api/scan/")))) or (method=="GET" and isinstance(url,str) and url.startswith("/api/scan/"))
        if heavy:
            if not WORK_LOCK.acquire(blocking=False):
                raise ValueError("Cloud engine is busy with another scan. Try again shortly.")
            try: return self._dispatch(method,url,body)
            finally: WORK_LOCK.release()
        return self._dispatch(method,url,body)

    def _dispatch(self, method, url, body=None):
        if not isinstance(url,str) or len(url)>240 or method not in {"GET","POST","DELETE"}:
            raise ValueError("Invalid request.")
        if len(json.dumps(body,allow_nan=False))>(CHUNK_BYTES*2 if url=="/api/upload/chunk" else 24000):
            raise ValueError("Request is too large.")
        parsed = urlsplit(url)
        if parsed.scheme or parsed.netloc:
            raise ValueError("Only the DataDoctor API is available.")
        path=parsed.path
        if method=="GET" and path=="/api/health":
            return {"status":"ok"}
        if method=="POST" and path=="/api/upload/start": return self.upload_start(body)
        if method=="POST" and path=="/api/upload/chunk": return self.upload_chunk(body)
        if method=="DELETE" and path=="/api/upload":
            self.pending_upload=None
            return {"status":"cleared"}
        if method=="POST" and path in {"/api/demo","/api/scan"}:
            if path=="/api/scan" and isinstance(body,dict) and body.get("source")=="upload":
                return self.upload_scan(body)
            self.pending_upload=None
            return self.sample_scan(body or {})
        if path=="/api/history":
            if method=="GET":
                return self.history
            if method=="DELETE":
                self.clear()
                return {"status":"cleared"}
        if path=="/api/experiment" and method=="POST":
            return benchmark_result(parse_qs(parsed.query).get("dataset",["synthetic"])[0])
        if path.startswith("/api/samples/") and method=="GET":
            key=path.rsplit("/",1)[-1]
            if key not in FILES:
                raise ValueError("Unknown sample.")
            name=FILES[key]
            content=(ROOT/"data"/name).read_bytes()
            # Rule-builder requests decode the JSON; download links request attachment explicitly.
            if name.endswith(".json") and not parse_qs(parsed.query).get("download"):
                return json.loads(content)
            return download(content,"application/json" if name.endswith(".json") else "text/csv",name)
        match=re.fullmatch(r"/api/scan/([0-9a-f]{32})(?:/([a-z.]+))?",path)
        if not match:
            raise ValueError("This endpoint is not available in the public demo.")
        scan_id, action=match.groups()
        if scan_id not in self.cache:
            raise ValueError("Scan is unavailable. Run a new dataset scan.")
        s,df,ref,repaired=self.cache[scan_id]
        if method=="GET":
            if action is None:
                return s
            if action=="json":
                return download(json.dumps(s,indent=2,ensure_ascii=False,allow_nan=False).encode(),"application/json","datadoctor_report.json")
            if action=="pdf":
                return download(pdf_report(s),"application/pdf","datadoctor_report.pdf")
            if action=="repair.csv" and repaired is not None:
                return download(repaired_csv(repaired),"text/csv","datadoctor_repaired.csv")
        if method=="POST" and action=="rescan":
            config={**s["configuration"], **{k:body[k] for k in ("alpha","ks_threshold","js_threshold")}}
            if ref is None:
                raise ValueError("A reference dataset is required.")
            return self.save(df,ref,s["dataset"],s["reference"],s["rules"],config["target"],*bounds(config))
        if method=="POST" and action=="repair":
            if not isinstance(body,list) or not body or len(body)>len(s["suggestions"]) or any(a not in s["suggestions"] for a in body):
                raise ValueError("Select recommended repair operations.")
            out,audit=repair(df,ref,s["rules"],body)
            if int(out.memory_usage(index=True,deep=True).sum())>MAX_FRAME_BYTES:
                raise ValueError("Repaired data exceeds the 48 MiB memory budget; choose fewer repairs.")
            q,_=quality(out,ref,s["rules"])
            self.cache[scan_id]=(s,df,ref,out)
            return dict(before=s["quality"]["score"],after=q["score"],before_rows=s["rows"],after_rows=len(out),
                before_affected=s["quality"]["affected_rows"],after_affected=q["affected_rows"],audit=audit)
        if method=="POST" and action=="monitor":
            target,prediction,task=body["target"],body["prediction"],body.get("task","classification")
            if target==prediction or target not in df or prediction not in df or task not in {"classification","regression"}:
                raise ValueError("Choose distinct actual and predicted columns and a valid task.")
            cur=evaluate(df,target,prediction,task)
            base=evaluate(ref,target,prediction,task) if ref is not None and target in ref and prediction in ref else None
            changes={k:cur["metrics"][k]-v if v is not None and cur["metrics"].get(k) is not None else None for k,v in base["metrics"].items()} if base else {}
            alerts=[]
            for k,delta in changes.items():
                if delta is None: continue
                if (k in {"Accuracy","Macro F1","R²"} and delta<-.05) or (k in {"MAE","RMSE"} and delta>max(abs(base["metrics"][k])*.2,1e-9)):
                    alerts.append(f"{k} degraded against baseline; investigate and evaluate retraining.")
            return dict(current=cur,reference=base,changes=changes,alerts=alerts)
        raise ValueError("This operation is unavailable. Check the current dataset scan.")
