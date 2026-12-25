"""Generate real API fixtures for the Node view smoke test; never persist user data."""
import json, tempfile, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from datadoctor import store
from app import app
def main(path):
    with tempfile.TemporaryDirectory() as p:
        store.DB=Path(p)/"test.sqlite3"
        c=TestClient(app)
        def get(r):
            r.raise_for_status();return r.json()
        demo=get(c.post("/api/demo"))
        repair=get(c.post("/api/scan/"+demo["id"]+"/repair",json=demo["suggestions"]))
        raw=c.get("/api/samples/predictions").content
        pred=get(c.post("/api/scan",files={"current":("demo_predictions.csv",raw)},data={"target":"churn"}))
        model=get(c.post("/api/scan/"+pred["id"]+"/monitor",json={"target":"churn","prediction":"predicted_churn","task":"classification"}))
        out={"demo":demo,"repair":repair,"pred":pred,"model":model,"synthetic":get(c.post("/api/experiment")),"wine":get(c.post("/api/experiment?dataset=wine")),"history":get(c.get("/api/history"))}
        Path(path).write_text(json.dumps(out,allow_nan=False))
        for name in ["synthetic","wine"]:
            print(name,out[name]["train_rows"],out[name]["test_rows"])
            for row in out[name]["results"]:print(row)
        print("Demo",demo["quality"]["score"],demo["quality"]["coverage"],demo["drift"]["count"],demo["quality"]["affected_rows"],repair)
        print("Model",model["current"])
if __name__=="__main__":main(sys.argv[1])
