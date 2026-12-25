"""Smoke tests for the sample-only classic UI and per-session backend."""
import sys
from pathlib import Path
import base64
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from classic_backend import Workspace
from classic_layout import build_html
from streamlit.testing.v1 import AppTest

def main():
    a,b=Workspace(),Workspace()
    s=a.dispatch("POST","/api/demo")
    assert (s["rows"],s["quality"]["affected_rows"],s["drift"]["count"])==(1020,189,5)
    path="/api/scan/"+s["id"]
    assert a.dispatch("GET",path)==s
    try: b.dispatch("GET",path)
    except ValueError: pass
    else: raise AssertionError("Session data leaked")
    assert b.dispatch("GET","/api/history")==[]
    r=a.dispatch("POST",path+"/repair",s["suggestions"])
    assert r["after"]==100 and r["after_rows"]==1000 and r["after_affected"]==0
    assert base64.b64decode(a.dispatch("GET",path+"/pdf")["download"]).startswith(b"%PDF")
    assert json.loads(base64.b64decode(a.dispatch("GET",path+"/json")["download"]))["rows"]==1020
    assert len(base64.b64decode(a.dispatch("GET",path+"/repair.csv")["download"]).splitlines())==1001
    s2=a.dispatch("POST",path+"/rescan",{"alpha":.05,"ks_threshold":.5,"js_threshold":.5})
    assert s2["drift"]["count"]==0
    s3=a.dispatch("POST","/api/scan",{"sample":"predictions"})
    model=a.dispatch("POST","/api/scan/"+s3["id"]+"/monitor",{"target":"churn","prediction":"predicted_churn","task":"classification"})
    assert model["current"]["correct_predictions"]==410
    for dataset in ("synthetic","wine"):
        result=a.dispatch("POST","/api/experiment?dataset="+dataset)
        assert len(result["results"])==5 and result["results"][-1]["repaired_accuracy"]>result["results"][-1]["raw_accuracy"]
    wine=a.dispatch("POST","/api/scan",{"sample":"wine"})
    assert wine["rows"]==63
    try: a.dispatch("GET","/api/samples/../../app.py")
    except ValueError: pass
    else: raise AssertionError("Unsafe path accepted")
    a.dispatch("DELETE","/api/history")
    assert a.dispatch("GET","/api/history")==[] and b.dispatch("GET","/api/history")==[]
    html=build_html()
    assert "DataDoctor" in html and "--nav:#111f32" in html and 'id="sampleChoice"' in html and 'type="file"' not in html
    assert "ddRequest(url,options)" in html and 'streamlit:componentReady' in html
    at=AppTest.from_file(str(Path(__file__).with_name("streamlit_app.py")),default_timeout=60).run()
    assert not at.exception, [e.message for e in at.exception]
    print("PASS: original UI generation, Streamlit entrypoint, sample scans, drift, repair, PDF/CSV/JSON exports, model, benchmarks and session isolation")

if __name__=="__main__":
    main()
