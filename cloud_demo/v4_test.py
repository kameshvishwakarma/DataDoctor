"""End-to-end backend/format/credential regression checks for v4."""
import sys,os,json,io,tempfile,time,base64
from pathlib import Path
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):os.environ[key]="1"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from v3_test import get,post,send,decode,fails
from pro_backend import ProWorkspace
from accounts import AccountStore
from cloud_ingest import parse_upload
from bigdata import clean_file
from monitoring import check,policy
from insights import overview,relationship,target_associations
from classic_layout import build_html

def run():
    # Flat Parquet upload round trip, nested/oversized/invalid rejection.
    df=pd.DataFrame({"id":[1,2,3,3],"amount":[10.,None,30.,30.],"region":[" North ","South","East","East"],"target":[0,0,1,1]})
    f=io.BytesIO();df.to_parquet(f,index=False);blob=f.getvalue()
    assert parse_upload("data.parquet",blob).shape==(4,4)
    f2=io.BytesIO();pq.write_table(pa.table({"nested":[[1,2]]}),f2)
    fails(lambda:parse_upload("nested.parquet",f2.getvalue()))
    fails(lambda:parse_upload("broken.parquet",b"not parquet"))
    f3=io.BytesIO();pq.write_table(pa.table({"many":pa.array(range(100001))}),f3)
    fails(lambda:parse_upload("over.parquet",f3.getvalue()))
    w=ProWorkspace();send(w,"data.parquet",blob);s=post(w,"/api/scan",{"source":"upload"})
    assert s["rows"]==4 and "monitoring" in s
    recipe={"version":1,"steps":[{"op":"drop_duplicates"},{"op":"fill_median","column":"amount"},{"op":"trim","column":"region"}]}
    preview=post(w,"/api/v4/pipeline/preview",{"recipe":recipe})
    assert preview["working"]["rows"]==3 and preview["working"]["missing"]==0
    assert get(w,"/api/studio")["steps"]==[]
    fails(lambda:post(w,"/api/v4/pipeline/apply",{"recipe":recipe}))
    fails(lambda:post(w,"/api/v4/pipeline/apply",{"recipe":{"version":1,"steps":[{"op":"drop_column","column":"unknown"}]},"confirm":True}))
    applied=post(w,"/api/v4/pipeline/apply",{"recipe":recipe,"confirm":True})
    assert applied["working"]==preview["working"]
    assert json.loads(decode(get(w,"/api/v4/pipeline/export")))==recipe
    assert len(pd.read_csv(io.BytesIO(decode(get(w,"/api/studio/csv")))))==3
    assert get(w,"/api/scan/"+s["id"])["rows"]==4
    assert len(post(w,"/api/studio/move",{"action":"undo"})["steps"])==2

    e=get(w,"/api/v4/eda");assert e["metrics"]["rows"]==4 and e["metrics"]["missing"]==1
    assert e["correlation"]["columns"]==["amount","target"]
    d=post(w,"/api/v4/eda/distribution",{"column":"amount"});assert d["mean"]==number_expected(70/3) and sum(x["count"] for x in d["histogram"])==3
    sc=post(w,"/api/v4/eda/scatter",{"x":"amount","y":"target"});assert sc["pairs"]==3 and sc["pearson"]==1.0
    t=post(w,"/api/v4/eda/target",{"target":"target","task":"categorical"});assert sum(c["count"] for c in t["classes"])==4
    assert json.loads(decode(get(w,"/api/v4/eda/report")))["metrics"]["rows"]==4
    for prompt,intent in [("how many missing values","missing"),("duplicate rows","duplicates"),("why is my dataset quality low","health"),("which features drifted","drift"),("anomaly detection","anomaly"),("how should i clean my data","clean"),("which columns are correlated","correlation")]:
        res=post(w,"/api/v4/assistant",{"question":prompt});assert res["intent"]==intent,(prompt,res)
    res=post(w,"/api/v4/assistant",{"question":"missing values","column":"amount"});assert "1 missing" in res["answer"]
    assert post(w,"/api/v4/assistant",{"question":"unicorn spaceship xyz"})["intent"]=="unknown"
    mon=post(w,"/api/v4/monitor",{"min_health":100,"max_affected_pct":0,"max_anomaly_pct":0,"max_drift":0})
    assert mon["records"] and mon["records"][0]["alerts"] and mon["records"][0]["drift"] is None
    assert json.loads(decode(get(w,"/api/v4/monitor/report")))["policy"]["min_health"]==100
    fails(lambda:post(w,"/api/v4/monitor",{"min_health":101}))

    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);db=root/"auth.db";store=AccountStore(db);a=ProWorkspace(store);b=ProWorkspace(store);guest=ProWorkspace(store)
        auth={"username":"v4_tester","password":"example-old-password","consent":True}
        post(a,"/api/workspace/register",auth);post(b,"/api/workspace/login",auth)
        post(a,"/api/v4/monitor",{"min_health":93,"max_affected_pct":20})
        code=post(a,"/api/v4/account/recovery",{"password":auth["password"]})["code"]
        assert len(code)>=40 and code.encode() not in db.read_bytes()
        assert post(guest,"/api/v4/account/reset",{"username":auth["username"],"code":code,"new_password":"example-new-password"})["status"]=="password_reset"
        fails(lambda:get(b,"/api/workspace/projects"))
        fails(lambda:post(guest,"/api/v4/account/reset",{"username":auth["username"],"code":code,"new_password":"another-example-password"}))
        assert get(a,"/api/workspace/status")["username"] is None
        c=ProWorkspace(AccountStore(db))
        post(c,"/api/workspace/login",{**auth,"password":"example-new-password"})
        assert get(c,"/api/v4/monitor")["policy"]["min_health"]==93
        post(c,"/api/v4/account/password",{"password":"example-new-password","new_password":"example-newer-password"})
        assert get(c,"/api/workspace/status")["username"]==auth["username"]
        source=root/"data.csv";source.write_text("id,amount,region\n1,10, North \n2,,South\n3,30,East\n3,30,East\n")
        out=root/"out.parquet"
        report=clean_file(source,out,{"trim":True,"deduplicate":True,"fill_missing":True,"fill_value":"Unknown"})
        assert report["rows_in"]==4 and report["rows_out"]==3 and report["duplicates_removed"]==1
        clean=pq.read_table(out).to_pandas();assert list(clean["region"])==["North","South","East"] and clean.loc[1,"amount"]=="Unknown"
        fails(lambda:clean_file(source,out,{}))
        fails(lambda:clean_file(source,root/"too_many.csv",{},row_limit=2))
        assert not (root/"too_many.csv").exists()
    html=build_html()
    for text in ["Cleaning pipelines","Exploratory analysis","Data assistant","Monitoring center","DataDoctor v4.0","proApplyPipeline","proDark",".parquet"]:
        assert text in html,text
    print("PASS: v4 recovery, changed-session invalidation, persisted policy, pipelines, grounded NLP, EDA, Parquet and local disk dedup.",flush=True)
def number_expected(x):return round(x,6)
if __name__=="__main__":run()
