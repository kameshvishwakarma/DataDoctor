"""Run with Python after installing cloud_demo/requirements.txt."""
from pathlib import Path
from streamlit.testing.v1 import AppTest

def main():
    at=AppTest.from_file(str(Path(__file__).with_name("streamlit_native.py")),default_timeout=90).run()
    def verify(label):
        assert not at.exception, f"{label}: {[e.message for e in at.exception]}"
        print(f"PASS: {label}",flush=True)
    def values():
        return {m.label:m.value for m in at.metric}
    verify("Overview")
    assert values()["Rows scanned"]=="1,020"
    assert values()["Affected quality rows"]=="189"
    assert values()["Drifted features"]=="5/7"
    for page in ["Data profile","Quality checks","Drift monitoring","Anomaly detection","Data repair","Model performance","Experiment lab"]:
        at.sidebar.radio[0].set_value(page).run()
        verify(page)
        if page=="Data repair":
            for cb in at.checkbox:cb.check()
            next(b for b in at.button if b.label=="Apply selected repairs").click().run()
            verify("Repair interaction")
            assert values()["Repaired health"]=="100.00/100"
            assert values()["Affected rows after repair"]=="0"
            assert values()["Rows after repair"]=="1000"
        if page=="Model performance":
            assert values()["Accuracy"]=="68.33%"
            assert values()["Correct predictions"]=="410/600"
        if page=="Experiment lab":
            for dataset in ["Wine (UCI)","Customer churn"]:
                next(x for x in at.selectbox if x.label=="Experiment dataset").set_value(dataset)
                next(b for b in at.button if b.label=="Run experiment").click().run()
                verify(dataset+" experiment")
                assert "Repaired at highest rate" in values()
                if dataset=="Wine (UCI)":
                    assert values()["Corrupted at highest rate"]=="66.7%"
                    assert values()["Repaired at highest rate"]=="100.0%"
    at.sidebar.radio[0].set_value("Overview")
    next(x for x in at.sidebar.selectbox if x.label=="Sample dataset").set_value("Wine (UCI)")
    next(b for b in at.sidebar.button if b.label=="Analyze sample").click().run()
    verify("Wine sample scan switch")
    assert values()["Rows scanned"]=="63"
    print("All cloud demo smoke tests passed.",flush=True)

if __name__=="__main__":
    main()
