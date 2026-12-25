import os, json, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import numpy as np
from fastapi.testclient import TestClient
from app import app
from datadoctor import store
from datadoctor.monitor import evaluate
from datadoctor.drift import drift
from datadoctor.service import validate_rules
from datadoctor.benchmark import benchmark_data, corrupt_wine

class V2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.old_db=store.DB
        store.DB=Path(self.tmp.name)/"history.sqlite3"
        self.c=TestClient(app)
    def tearDown(self):
        store.DB=self.old_db
        self.tmp.cleanup()
    def test_confusion_matrix_and_missing_labels(self):
        d=pd.DataFrame({"truth":[0,1,1,0,None],"pred":[0,1,0,0,1]})
        r=evaluate(d,"truth","pred","classification")
        self.assertEqual(r["confusion"],{"labels":["0","1"],"matrix":[[2,0],[1,1]]})
        self.assertEqual(r["correct_predictions"],3)
        self.assertEqual(r["rows_excluded"],1)
        self.assertEqual(r["majority_baseline"],.5)
        self.assertEqual(sum(x["support"] for x in r["per_class"]),4)
    def test_unexpected_labels_warning(self):
        d=pd.DataFrame({"truth":[0,1,1],"pred":[30,20,40]})
        r=evaluate(d,"truth","pred","classification")
        self.assertEqual(r["metrics"]["Accuracy"],0)
        self.assertTrue(r["warnings"])
    def test_regression_residuals(self):
        r=evaluate(pd.DataFrame({"actual":[1,2,3],"pred":[0,2,4]}),"actual","pred","regression")
        self.assertEqual(r["residual_summary"]["mean"],0)
        self.assertEqual(len(r["sample_pairs"]),3)
    def test_rescan_thresholds_history(self):
        d=self.c.post("/api/demo").json()
        self.assertGreater(d["drift"]["count"],0)
        r=self.c.post("/api/scan/"+d["id"]+"/rescan",json={"alpha":.05,"ks_threshold":1,"js_threshold":1})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["drift"]["count"],0)
        self.assertNotEqual(d["id"],r.json()["id"])
        self.assertEqual(d["quality"],r.json()["quality"])
        self.assertEqual(len(self.c.get("/api/history").json()),2)
        bad=self.c.post("/api/scan/"+d["id"]+"/rescan",json={"alpha":2,"ks_threshold":.1,"js_threshold":.1})
        self.assertEqual(bad.status_code,400)
    def test_history_migration(self):
        with sqlite3.connect(store.DB) as c:
            c.execute("CREATE TABLE scans (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, dataset TEXT NOT NULL, rows INTEGER NOT NULL, cols INTEGER NOT NULL, health REAL NOT NULL, coverage INTEGER NOT NULL, affected INTEGER NOT NULL, drift INTEGER NOT NULL, anomaly INTEGER NOT NULL, alerts TEXT NOT NULL)")
            c.execute("INSERT INTO scans VALUES ('old','2026-01-01','old.csv',3,2,100,60,0,0,0,'[]')")
        self.assertIsNone(store.history()[0]["drift_available"])
        r=self.c.post("/api/scan",files={"current":("new.csv",b"x,y\n1,2\n2,3\n3,4")})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(store.history()[0]["drift_available"],0)
    def test_invalid_rules_threshold(self):
        for rules in [{"x":{"min":float("nan")}},{"x":{"max":float("inf")}},{"x":{"timeliness_hours":float("inf")}}]:
            with self.assertRaises(ValueError):validate_rules(rules)
        r=self.c.post("/api/scan",files={"current":("x.csv",b"a\n1\n2")},data={"alpha":"0"})
        self.assertEqual(r.status_code,400)
    def test_wine_benchmark(self):
        tr,te,features,rules=benchmark_data()
        self.assertEqual(len(tr)+len(te),178)
        self.assertEqual(len(features),13)
        corrupt,mask=corrupt_wine(te,.3)
        self.assertEqual(int(mask.sum()),3*int(len(te)*.3))
        self.assertTrue(corrupt.target.equals(te.target))
        r=self.c.post("/api/experiment?dataset=wine")
        self.assertEqual(r.status_code,200,r.text)
        b=r.json()
        self.assertEqual(b["train_rows"]+b["test_rows"],178)
        self.assertEqual(b["results"][-1]["quality_f1"],1)
        for sample in ["wine_reference","wine_current","wine_rules"]:
            self.assertEqual(self.c.get("/api/samples/"+sample).status_code,200)
    def test_private_mode_and_origin(self):
        with patch.dict(os.environ,{"DATADOCTOR_USERNAME":"owner","DATADOCTOR_PASSWORD":"test-only-16-char-password"}):
            self.assertEqual(self.c.get("/").status_code,401)
            self.assertEqual(self.c.get("/api/health").status_code,200)
            self.assertEqual(self.c.get("/api/history",auth=("owner","wrong")).status_code,401)
            r=self.c.get("/",auth=("owner","test-only-16-char-password"))
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.headers["cache-control"],"no-store")
            self.assertEqual(self.c.post("/api/demo",headers={"Origin":"https://elsewhere.invalid"},auth=("owner","test-only-16-char-password")).status_code,403)

if __name__=="__main__":unittest.main()
