import io,json,os,tempfile,unittest
from pathlib import Path
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from datadoctor import store
from datadoctor.engine import clean_input,quality,anomalies,describe
from datadoctor.drift import drift,bh
from datadoctor.repair import repair
from datadoctor.monitor import evaluate
from datadoctor.ingest import load_bytes
from datadoctor.demo import demo_pair,RULES,experiment
from datadoctor.service import validate_rules
from app import app

class CoreTests(unittest.TestCase):
    def test_quality_counts_and_coverage(self):
        d=pd.DataFrame({"age":[20,-1,np.nan,20],"id":[1,2,3,1]})
        q,_=quality(d,None,{"age":{"type":"numeric","min":0},"id":{"unique":True}})
        self.assertEqual(q["missing_cells"],1)
        self.assertEqual(q["duplicates"],1)
        self.assertEqual(q["invalid_cells"],1)
        self.assertEqual(q["affected_rows"],3)
        self.assertLess(q["coverage"],100)
    def test_schema(self):
        a=pd.DataFrame({"a":[1,2],"b":["a","b"]}); b=pd.DataFrame({"a":["x","y"],"c":[4,5]})
        q,_=quality(b,a)
        self.assertEqual({x["status"] for x in q["schema"]},{"type changed","removed","added"})
    def test_timeliness(self):
        df=pd.DataFrame({"t":[pd.Timestamp.now(tz="UTC").isoformat(),"2000-01-01T00:00:00Z"]})
        q,_=quality(df,rules={"t":{"timeliness_hours":24}})
        self.assertEqual(next(x["score"] for x in q["dimensions"] if x["name"]=="Timeliness"),50)
    def test_drift_and_bh(self):
        rng=np.random.default_rng(4)
        a=pd.DataFrame({"x":rng.normal(0,1,500),"y":rng.normal(0,1,500)})
        b=a.copy();b["x"]+=3
        r=drift(b,a)
        self.assertTrue(next(x for x in r["features"] if x["column"]=="x")["drift"])
        self.assertFalse(next(x for x in r["features"] if x["column"]=="y")["drift"])
        self.assertTrue(np.allclose(bh([.01,.04,.03]),[.03,.04,.04]))
    def test_anomaly(self):
        a=pd.DataFrame({"x":[*range(100),5000]})
        r,m=anomalies(a)
        self.assertTrue(m["IQR"][-1])
        self.assertTrue(m["Z-score"][-1])
        self.assertTrue(m["Isolation Forest"][-1])
        self.assertGreater(r["count"],0)
    def test_repair_is_copy(self):
        df=pd.DataFrame({"age":[20,-1,np.nan,20]})
        ref=pd.DataFrame({"age":[20,30,40]})
        out,audit=repair(df,ref,{"age":{"min":0,"type":"numeric"}},[{"action":"invalid_to_missing","column":"age"},{"action":"impute","column":"age","method":"median"}])
        self.assertEqual(out["age"].tolist(),[20,30,30,20])
        self.assertEqual(df["age"].iloc[1],-1)
        self.assertEqual(audit[1]["changed"],2)
    def test_ingestion_and_validation(self):
        d=load_bytes("data.csv",b"x,y\n1,2\n2,")
        self.assertTrue(pd.isna(d.y.iloc[1]))
        with self.assertRaises(ValueError):load_bytes("data.txt",b"x")
        with self.assertRaises(ValueError):clean_input(pd.DataFrame())
        with self.assertRaises(ValueError):validate_rules({"x":{"min":4,"max":2}})
        self.assertEqual(len(load_bytes("data.json",b'[{"a":1},{"a":2}]')),2)
    def test_sqlite_excel_ingestion(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as p:
            db=Path(p)/"x.db"
            with sqlite3.connect(db) as conn:
                conn.execute("CREATE TABLE clients (id INT, name TEXT)")
                conn.execute("INSERT INTO clients VALUES (1, 'test')")
            self.assertEqual(load_bytes("x.db",db.read_bytes(),"clients").iloc[0,0],1)
        buf=io.BytesIO();pd.DataFrame({"x":[1,2]}).to_excel(buf,index=False)
        self.assertEqual(len(load_bytes("a.xlsx",buf.getvalue())),2)
    def test_model(self):
        d=pd.DataFrame({"truth":[0,1,1,0],"pred":[0,1,0,0]})
        self.assertEqual(evaluate(d,"truth","pred","classification")["metrics"]["Accuracy"],.75)
        self.assertEqual(evaluate(d,"truth","pred","regression")["metrics"]["MAE"],.25)
        with self.assertRaises(ValueError):evaluate(d,"truth","truth","classification")
    def test_edge_cases(self):
        d=pd.DataFrame({"all_null":[np.nan,np.nan],"constant":[1,1],"text":["a","a"]})
        self.assertEqual(anomalies(d)[0]["count"],0)
        self.assertEqual(describe(d)["columns"][0]["missing"],2)
        self.assertEqual(drift(d,d)["tested"],0)

class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        store.DB=Path(cls.tmp.name)/"test.sqlite3"
        cls.c=TestClient(app)
        response=cls.c.post("/api/demo")
        assert response.status_code==200,response.text
        cls.s=response.json();cls.id=cls.s["id"]
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_demo_health(self):
        self.assertEqual(self.s["rows"],1020)
        self.assertGreater(self.s["drift"]["count"],0)
        self.assertGreater(self.s["quality"]["affected_rows"],0)
        self.assertEqual(self.c.get("/api/health").status_code,200)
    def test_exports_and_history(self):
        base=f"/api/scan/{self.id}"
        self.assertTrue(self.c.get(base+"/pdf").content.startswith(b"%PDF"))
        self.assertEqual(self.c.get(base+"/json").json()["id"],self.id)
        self.assertTrue(any(x["id"]==self.id for x in self.c.get("/api/history").json()))
        self.assertEqual(self.c.get("/").status_code,200)
        self.assertEqual(self.c.get("/assets/app.js").status_code,200)
    def test_repair_export(self):
        base=f"/api/scan/{self.id}"
        r=self.c.post(base+"/repair",json=self.s["suggestions"])
        self.assertEqual(r.status_code,200,r.text)
        self.assertLess(r.json()["after_affected"],r.json()["before_affected"])
        self.assertEqual(self.c.get(base+"/repair.csv").status_code,200)
        self.assertEqual(self.c.get(base).json()["rows"],1020)
    def test_upload_and_monitor(self):
        raw=self.c.get("/api/samples/predictions").content
        r=self.c.post("/api/scan",files={"current":("predictions.csv",raw)},data={"target":"churn"})
        self.assertEqual(r.status_code,200,r.text)
        m=self.c.post("/api/scan/"+r.json()["id"]+"/monitor",json={"target":"churn","prediction":"predicted_churn","task":"classification"})
        self.assertEqual(m.status_code,200,m.text);self.assertGreater(m.json()["current"]["metrics"]["Accuracy"],.5)
    def test_invalid_upload(self):
        r=self.c.post("/api/scan",files={"current":("x.txt",b"bad")})
        self.assertEqual(r.status_code,400)
        self.assertEqual(self.c.get("/api/scan/missing").status_code,404)
    def test_experiment(self):
        r=self.c.post("/api/experiment")
        self.assertEqual(r.status_code,200,r.text)
        result=r.json()["results"]
        self.assertEqual(result[0]["corrupted_rows"],0)
        self.assertEqual(result[0]["clean_accuracy"],result[0]["repaired_accuracy"])
        self.assertGreater(result[-1]["quality_recall"],.9)
if __name__=="__main__":unittest.main()
