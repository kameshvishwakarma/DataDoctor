"""Integration and security regression checks for phases 4–8."""
import sys, os, json, base64, io, tempfile, time, resource
from pathlib import Path
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):os.environ[key]="1"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from advanced_backend import AdvancedWorkspace
from accounts import AccountStore
from classic_backend import CHUNK_BYTES
from classic_layout import build_html
from large_csv import cloud_clean, MAX_LARGE_BYTES, process
from studio import Studio, execute

def fails(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("Expected rejection")
def post(w,url,body=None):return w.dispatch("POST",url,body)
def get(w,url):return w.dispatch("GET",url)
def delete(w,url,body=None):return w.dispatch("DELETE",url,body)
def send(w,name,data,large=False):
    post(w,"/api/large/start" if large else "/api/upload/start",{"consent":True,"files":{"current":{"name":name,"size":len(data)}}})
    for offset in range(0,len(data),CHUNK_BYTES):
        post(w,"/api/upload/chunk",{"role":"current","offset":offset,"data":base64.b64encode(data[offset:offset+CHUNK_BYTES]).decode()})
def decode(r):return base64.b64decode(r["download"])

def main():
    csv=b"id,amount,region\n1,10, North \n2,,South\n3,30,East\n3,30,East\n"
    w=AdvancedWorkspace()
    send(w,"example.csv",csv);s=post(w,"/api/scan",{"source":"upload"})
    initial=get(w,"/api/studio");assert initial["working"]["rows"]==4 and initial["working"]["missing"]==1
    rec=get(w,"/api/recommendations")["items"];assert any(x["step"] and x["step"]["op"]=="trim" for x in rec)
    for step in [{"op":"drop_duplicates"},{"op":"fill_median","column":"amount"},{"op":"trim","column":"region"},{"op":"rename","column":"region","value":"area"}]:
        v=post(w,"/api/studio/apply",step)
    assert v["working"]=={"rows":3,"columns":3,"missing":0,"duplicates":0}
    assert v["after"][-1]["removed"] and v["after"][1]["changed"][1] and v["after_cols"][-1]=="area"
    assert post(w,"/api/studio/move",{"action":"undo"})["after_cols"][-1]=="region"
    assert post(w,"/api/studio/move",{"action":"redo"})["after_cols"][-1]=="area"
    fails(lambda:post(w,"/api/studio/apply",{"op":"rename","column":"area","value":"id"}))
    assert len(get(w,"/api/studio")["steps"])==4
    out=pd.read_csv(io.BytesIO(decode(get(w,"/api/studio/csv"))))
    assert list(out.columns)==["id","amount","area"] and out.loc[1,"amount"]==20 and out.loc[0,"area"]=="North"
    assert get(w,"/api/scan/"+s["id"])["rows"]==4
    audit=json.loads(decode(get(w,"/api/studio/audit")));assert len(audit["audit"])==4
    # More custom operations: explicit value, replacement, type, column/row drop.
    x=pd.DataFrame({"v":["7","bad",None],"c":["A","B","C"]})
    recipe=[{"op":"numeric","column":"v"},{"op":"fill_value","column":"v","value":"3"},
            {"op":"replace","column":"c","value":'"B"',"replacement":'"Z"'},{"op":"text","column":"v"}]
    out,_,_=execute(x,recipe);assert out.loc[1,"v"]=="3.0" or out.loc[1,"v"]=="3"
    assert out.loc[1,"c"]=="Z" and x.loc[1,"v"]=="bad"
    fails(lambda:execute(x,[{"op":"fill_value","column":"v","value":"{}"}]))
    fails(lambda:execute(x,[{"op":"drop_column","column":"v"},{"op":"drop_column","column":"c"}]))
    # Streaming upload, result and content.
    send(w,"large.csv",csv,large=True)
    r=post(w,"/api/large/run",{"trim":True,"deduplicate":True,"fill_missing":True,"fill_value":"Unknown"})
    assert r["rows_in"]==4 and r["rows_out"]==3 and r["missing_after"]==0
    assert "Unknown" in decode(get(w,"/api/large/csv")).decode()
    fails(lambda:get(w,"/api/studio"))
    fails(lambda:post(w,"/api/large/start",{"consent":True,"files":{"current":{"name":"bad.csv","size":MAX_LARGE_BYTES+1}}}))
    fails(lambda:cloud_clean(b"a,b\n1\n",{}))
    fails(lambda:cloud_clean(b"a,a\n1,2\n",{}))
    fails(lambda:cloud_clean(b"a\n1\n",{"drop_missing":True,"fill_missing":True,"fill_value":"s"}))
    fails(lambda:process(io.StringIO("a\n1\n2\n"),io.BytesIO(),{},row_limit=1))
    fails(lambda:process(io.StringIO("a\n1\n"),io.BytesIO(),{},output_limit=2))
    # Per-account durable local SQLite test and guest/session isolation.
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/"test.sqlite3"
        store=AccountStore(db)
        a=AdvancedWorkspace(store);b=AdvancedWorkspace(store)
        auth={"username":"test_a","password":"local-only-test-passphrase","consent":True}
        assert post(a,"/api/workspace/register",auth)["username"]=="test_a"
        assert not get(b,"/api/workspace/status")["username"]
        assert "password" not in json.dumps(get(a,"/api/workspace/status")) and auth["password"] not in json.dumps(get(a,"/api/workspace/status"))
        fails(lambda:post(b,"/api/workspace/login",{**auth,"password":"incorrect-test-password"}))
        send(a,"example.csv",csv);post(a,"/api/scan",{"source":"upload"})
        post(a,"/api/studio/apply",{"op":"drop_duplicates"})
        projects=post(a,"/api/workspace/project/save",{"name":"sample recipe","consent":True});ident=projects[0]["id"]
        assert len(get(a,"/api/workspace/history"))==1
        assert decode(get(a,"/api/studio/csv")).count(b"East")==1
        assert post(a,"/api/workspace/logout")["username"] is None
        fails(lambda:get(a,"/api/studio"));fails(lambda:get(a,"/api/workspace/projects"))
        assert post(b,"/api/workspace/register",{"username":"test_b","password":"other-test-passphrase","consent":True})["username"]=="test_b"
        assert get(b,"/api/workspace/projects")==[] and get(b,"/api/workspace/history")==[]
        send(b,"example.csv",csv);post(b,"/api/scan",{"source":"upload"})
        fails(lambda:post(b,"/api/workspace/project/restore",{"id":ident}))
        delete(b,"/api/workspace/project",{"id":ident}) # no effect on a's project
        c=AdvancedWorkspace(AccountStore(db))
        assert post(c,"/api/workspace/login",auth)["username"]=="test_a"
        assert get(c,"/api/workspace/projects")[0]["id"]==ident
        send(c,"example.csv",csv);post(c,"/api/scan",{"source":"upload"})
        assert post(c,"/api/workspace/project/restore",{"id":ident})["working"]["rows"]==3
        with store.connect() as con:
            salt,digest=con.execute("SELECT salt,digest FROM dd_users WHERE username=?",("test_a",)).fetchone()
            assert len(salt)==32 and len(digest)==64 and auth["password"] not in digest
        assert auth["password"].encode() not in db.read_bytes()
        c.last_active=time.monotonic()-901
        assert get(c,"/api/workspace/status")["username"] is None
        fails(lambda:get(c,"/api/workspace/projects"))
        post(c,"/api/workspace/login",auth);delete(c,"/api/workspace/account",{"password":auth["password"]})
        fails(lambda:post(c,"/api/workspace/login",auth))
        assert get(b,"/api/workspace/status")["username"]=="test_b"
    html=build_html()
    for text in ["Cleaning studio","Large CSV","Recommendations","My workspace","DataDoctor v4.0","original preview".title().replace("Preview","preview")]:
        assert text.lower() in html.lower(),text
    print("PASS: custom cleaning, preview alignment, undo/redo, audit/export, recommendations, streaming, account DB, access isolation and expiry",flush=True)

def benchmark():
    # 1,000,000 rows with 2 columns, all scanned; two planted duplicates and one missing cell.
    n=1_000_000
    src=io.BytesIO();src.write(b"id,value\n")
    for i in range(n-2):
        src.write(f"{i},{i%101 if i else ''}\n".encode())
    src.write(b"1,1\n2,2\n")
    data=src.getvalue()
    w=AdvancedWorkspace();t=time.perf_counter()
    send(w,"million.csv",data,large=True)
    r=post(w,"/api/large/run",{"deduplicate":True,"fill_missing":True,"fill_value":"0"})
    assert r["rows_in"]==n and r["rows_out"]==n-2 and r["missing_after"]==0 and r["duplicates_removed"]==2
    out=decode(get(w,"/api/large/csv"));assert out.count(b"\n")==n-1
    print(f"PASS streaming: {n:,} rows, {r['columns']} cols, {len(data)/1048576:.2f} MiB input, {len(out)/1048576:.2f} MiB output, {time.perf_counter()-t:.2f}s incl transfer/export, peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024:.0f} MiB",flush=True)

if __name__=="__main__":
    main()
    if "--benchmark" in sys.argv:benchmark()
