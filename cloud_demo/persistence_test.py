"""Synthetic integration test for CI only: seed, restart, verify, clean up.

Uses an isolated test database or volume; never run against existing user data.
The two commands execute in separate processes to prove restart durability.
"""
import io
import os
import sys
from pathlib import Path

for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[key]="1"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from accounts import default_store
from pro_backend import ProWorkspace
from v3_test import post, get, send, decode, delete, fails

AUTH={"username":"ci_dd_test_one","password":"synthetic-ci-only-passphrase","consent":True}
OTHER={"username":"ci_dd_test_two","password":"another-ci-only-passphrase","consent":True}
CSV=b"id,amount,region\n1,10, North \n2,,South\n3,30,East\n3,30,East\n"
RECIPE={"version":1,"steps":[{"op":"drop_duplicates"},{"op":"fill_median","column":"amount"},{"op":"trim","column":"region"}]}

def scan(w):
    send(w,"ci_sample.csv",CSV)
    s=post(w,"/api/scan",{"source":"upload"})
    assert s["rows"]==4
    return s

def assert_database(store):
    if os.environ.get("DATADOCTOR_DATABASE_URL"):
        assert store.status()["storage"]=="PostgreSQL (configured)"
        with store.connect() as conn:
            assert conn.execute("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()").fetchone()==(True,)
            assert conn.execute("SELECT current_schema()").fetchone()==("datadoctor_private",)
            assert conn.execute("SELECT to_regclass('public.dd_users') IS NULL").fetchone()==(True,)
            assert conn.execute("SELECT NOT has_database_privilege(current_user,current_database(),'CREATE')").fetchone()==(True,)
            assert conn.execute("SELECT NOT has_schema_privilege(current_user,'public','CREATE')").fetchone()==(True,)
    else:
        assert not store.ephemeral and store.path.is_file()

def seed():
    store=default_store()
    assert_database(store)
    a,b=ProWorkspace(store),ProWorkspace(store)
    assert post(a,"/api/workspace/register",AUTH)["username"]==AUTH["username"]
    scan(a)
    preview=post(a,"/api/v4/pipeline/preview",{"recipe":RECIPE})
    assert preview["working"]["rows"]==3 and preview["working"]["missing"]==0
    post(a,"/api/v4/pipeline/apply",{"recipe":RECIPE,"confirm":True})
    rows=post(a,"/api/workspace/project/save",{"name":"CI persistence recipe","consent":True})
    assert len(rows)==1
    post(a,"/api/v4/monitor",{"min_health":93,"max_affected_pct":20})
    post(b,"/api/workspace/register",OTHER)
    assert get(b,"/api/workspace/projects")==[]
    scan(b)
    fails(lambda:post(b,"/api/workspace/project/restore",{"id":rows[0]["id"]}))
    print("PASS: account isolation, actual upload, scan, pipeline, save and persisted settings")

def verify():
    store=default_store()
    assert_database(store)
    a,b=ProWorkspace(store),ProWorkspace(store)
    assert post(a,"/api/workspace/login",AUTH)["username"]==AUTH["username"]
    rows=get(a,"/api/workspace/projects")
    assert len(rows)==1 and rows[0]["name"]=="CI persistence recipe"
    assert get(a,"/api/v4/monitor")["policy"]["min_health"]==93
    assert len(get(a,"/api/workspace/history"))==1
    scan(a)
    state=post(a,"/api/workspace/project/restore",{"id":rows[0]["id"]})
    assert state["working"]["rows"]==3 and state["working"]["missing"]==0
    out=pd.read_csv(io.BytesIO(decode(get(a,"/api/studio/csv"))))
    assert out["region"].tolist()==["North","South","East"] and len(out)==3
    assert post(b,"/api/workspace/login",OTHER)["username"]==OTHER["username"]
    assert get(b,"/api/workspace/projects")==[]
    # Isolated CI database only. Verify hash storage and recovery, without logging secrets.
    with store.connect() as conn:
        salt,digest=store.sql(conn,"SELECT salt,digest FROM dd_users WHERE username=?",(AUTH["username"],)).fetchone()
        assert len(salt)==32 and len(digest)==64 and digest!=AUTH["password"]
    code=post(a,"/api/v4/account/recovery",{"password":AUTH["password"]})["code"]
    guest=ProWorkspace(store)
    new="synthetic-ci-replacement-passphrase"
    post(guest,"/api/v4/account/reset",{"username":AUTH["username"],"code":code,"new_password":new})
    assert get(a,"/api/workspace/status")["username"] is None
    fails(lambda:post(guest,"/api/v4/account/reset",{"username":AUTH["username"],"code":code,"new_password":new}))
    post(a,"/api/workspace/login",{**AUTH,"password":new})
    delete(a,"/api/workspace/account",{"password":new})
    delete(b,"/api/workspace/account",{"password":OTHER["password"]})
    print("PASS: separate-process persistence, restored recipe and CSV, password hashes, single-use recovery and tenant isolation")

if __name__=="__main__":
    if os.environ.get("DATADOCTOR_CI_TEST")!="1":
        raise SystemExit("Use only an isolated CI database with DATADOCTOR_CI_TEST=1.")
    if sys.argv[1:] == ["seed"]: seed()
    elif sys.argv[1:] == ["verify"]: verify()
    else: raise SystemExit("Choose seed or verify.")
