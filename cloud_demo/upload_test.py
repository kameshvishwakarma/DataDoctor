"""Regression tests and opt-in capacity benchmark for user uploads."""
from pathlib import Path
import sys, json, io, sqlite3, base64, time, resource
import os
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[key]="1"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from classic_backend import Workspace, CHUNK_BYTES
from cloud_ingest import parse_upload, MAX_BYTES, dimensions

def rejected(fn):
    try: fn()
    except ValueError: return
    raise AssertionError("Invalid data accepted")

def transfer(w, files, **config):
    w.dispatch("POST","/api/upload/start",{"consent":True,"files":{k:{"name":v[0],"size":len(v[1])} for k,v in files.items()}})
    for role,(_,content) in files.items():
        for i in range(0,len(content),CHUNK_BYTES):
            w.dispatch("POST","/api/upload/chunk",{"role":role,"offset":i,"data":base64.b64encode(content[i:i+CHUNK_BYTES]).decode()})
    return w.dispatch("POST","/api/scan",{"source":"upload",**config})

def clean(w,s):
    path="/api/scan/"+s["id"]
    r=w.dispatch("POST",path+"/repair",s["suggestions"])
    content=base64.b64decode(w.dispatch("GET",path+"/repair.csv")["download"])
    out=pd.read_csv(io.BytesIO(content))
    assert r["after_rows"]==len(out) and r["after_affected"]==0
    return r,out

def main():
    df=pd.DataFrame({"customer_id":[1,2,3,3],"amount":[10,None,30,30],"region":["North","South","East","East"]})
    xls=io.BytesIO();df.to_excel(xls,index=False)
    with sqlite3.connect(":memory:") as con:
        df.to_sql("customers",con,index=False); db=con.serialize()
    samples={"sample.csv":df.to_csv(index=False).encode(),"sample.xlsx":xls.getvalue(),"sample.json":df.to_json(orient="records").encode(),"sample.db":db}
    other=Workspace()
    for name,data in samples.items():
        w=Workspace()
        s=transfer(w,{"current":(name,data)})
        assert s["rows"]==4 and s["quality"]["affected_rows"]==2
        assert w.pending_upload is None
        rejected(lambda:other.dispatch("GET","/api/scan/"+s["id"]))
        r,out=clean(w,s)
        assert len(out)==3 and out.amount.notna().all() and r["after"]==100
        assert len(df)==4
        w.dispatch("DELETE","/api/history")
        assert not w.cache and not w.history
    w=Workspace()
    ref=df.drop_duplicates().fillna({"amount":20})
    s=transfer(w,{"current":("data.csv",samples["sample.csv"]),"reference":("base.csv",ref.to_csv(index=False).encode())})
    assert s["reference"]=="base.csv" and s["drift"]["available"]
    rejected(lambda:parse_upload("bad.csv",b"a,a\n1,2\n"))
    rejected(lambda:parse_upload("bad.json",b'[{"a":[1]}]'))
    rejected(lambda:parse_upload("bad.db",b"not sqlite"))
    rejected(lambda:dimensions(100001,1))
    rejected(lambda:dimensions(100000,21))
    rejected(lambda:w.dispatch("POST","/api/upload/start",{"consent":True,"files":{"current":{"name":"large.csv","size":MAX_BYTES+1}}}))
    rejected(lambda:w.dispatch("POST","/api/upload/start",{"files":{"current":{"name":"x.csv","size":5}}}))
    w.dispatch("POST","/api/upload/start",{"consent":True,"files":{"current":{"name":"x.csv","size":4}}})
    rejected(lambda:w.dispatch("POST","/api/upload/chunk",{"role":"current","offset":1,"data":"YQ=="}))
    assert w.pending_upload is None
    print("PASS: four file formats, baseline, validation, isolation, cleaning, export and upload limits",flush=True)

def benchmark():
    rng=np.random.default_rng(21)
    for n in (10000,50000,100000):
        df=pd.DataFrame({"record_id":np.arange(n),"amount":rng.integers(10,1000,n),"age":rng.integers(18,85,n),"duration":rng.integers(1,100,n),"region":rng.choice(["North","South","East","West"],n),"group":rng.choice(["A","B","C"],n)})
        df.loc[:99,"amount"]=np.nan
        df.iloc[-10:]=df.iloc[:10].to_numpy()
        data=df.to_csv(index=False).encode()
        w=Workspace();t=time.perf_counter()
        s=transfer(w,{"current":("load.csv",data)})
        elapsed=time.perf_counter()-t
        r,out=clean(w,s)
        assert s["rows"]==n and len(out)==n-10
        print(f"PASS {n:,} rows | {len(df.columns)} cols | {len(data)/1048576:.2f} MiB | scan+upload {elapsed:.2f}s | total {time.perf_counter()-t:.2f}s | health {s['quality']['score']} -> {r['after']} | peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f} MiB",flush=True)
        w.clear()
if __name__=="__main__":
    main()
    if "--benchmark" in sys.argv: benchmark()
