"""Public, sample-only DataDoctor portfolio demo using its original ML engine."""
from pathlib import Path
import sys
import os
import json
import copy

# Keep BLAS threads bounded on shared free-tier machines.
for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st
from datadoctor.demo import demo_pair, RULES, experiment
from datadoctor.benchmark import benchmark_data, corrupt_wine, wine_experiment
from datadoctor.service import scan
from datadoctor.engine import quality
from datadoctor.repair import repair
from datadoctor.monitor import evaluate
from datadoctor.report import pdf_report

st.set_page_config(page_title="DataDoctor | Cloud demo", page_icon="🩺", layout="wide")
BLUE, TEAL, RED, GOLD = "#3d63ce", "#129e88", "#d75a6a", "#db9b39"

@st.cache_data(show_spinner=False, max_entries=12, ttl=3600)
def sample_scan(dataset, contamination, alpha, ks, js):
    if dataset == "Customer churn":
        current, reference = demo_pair()
        rules = copy.deepcopy(RULES)
        name, ref_name, target = "demo_current.csv", "demo_reference.csv", "churn"
    else:
        reference, clean, _, rules = benchmark_data()
        current, _ = corrupt_wine(clean, .10)
        name, ref_name, target = "wine_current.csv", "wine_reference.csv", "target"
    result = scan(current, reference, name, ref_name, rules, target, contamination, alpha, ks, js)
    return current, reference, result

@st.cache_data(show_spinner=False, max_entries=2, ttl=3600)
def experiment_result(dataset):
    if dataset == "Wine (UCI)":
        return wine_experiment()
    return experiment()

@st.cache_data(show_spinner=False, max_entries=1, ttl=3600)
def model_result():
    frame = pd.read_csv(ROOT / "data" / "demo_predictions.csv")
    return evaluate(frame, "churn", "predicted_churn", "classification")

def json_bytes(obj):
    def convert(v):
        if isinstance(v, np.generic):
            return v.item()
        raise TypeError(f"Unsupported type: {type(v).__name__}")
    return json.dumps(obj, indent=2, default=convert, allow_nan=False).encode("utf-8")

def table(rows, columns=None):
    if not rows:
        st.info("No records to display.")
        return
    df = pd.DataFrame(rows)
    if columns:
        df = df.reindex(columns=columns)
    # Lists/dicts are displayed as readable text rather than mixed Arrow values.
    for c in df.columns:
        if df[c].map(lambda x: isinstance(x, (list, dict))).any():
            df[c] = df[c].map(lambda x: json.dumps(x, default=str, ensure_ascii=False) if isinstance(x, (list, dict)) else x)
    st.dataframe(df, hide_index=True, width="stretch")

def bar(df, x, y, color=TEAL, domain=None, title=None):
    chart = alt.Chart(df).mark_bar(cornerRadiusEnd=4, color=color).encode(
        x=alt.X(x, title=None, sort=None),
        y=alt.Y(y, title=title, scale=alt.Scale(domain=domain) if domain else alt.Scale(zero=True)),
        tooltip=list(df.columns)
    ).properties(height=250)
    st.altair_chart(chart, width="stretch")

def grouped(df, label, series, value, max_value=100, colors=(BLUE, TEAL), y_title="Percent"):
    order = list(dict.fromkeys(df[label].astype(str)))
    order_series = list(dict.fromkeys(df[series]))
    chart = alt.Chart(df).mark_bar(cornerRadiusEnd=3).encode(
        x=alt.X(label, title=None, sort=order, type="nominal"),
        xOffset=alt.XOffset(series, sort=order_series),
        y=alt.Y(value, title=y_title, scale=alt.Scale(domain=[0,max_value])),
        color=alt.Color(series, title=None, sort=order_series, scale=alt.Scale(range=list(colors))),
        tooltip=[label,series,alt.Tooltip(value,format=".2f")]
    ).properties(height=300)
    st.altair_chart(chart, width="stretch")

def heatmap(values, rowlabels, collabels, correlation=False):
    cells = pd.DataFrame([{"row":str(r), "col":str(c), "value":values[i][j]}
                          for i,r in enumerate(rowlabels) for j,c in enumerate(collabels)])
    cells = cells.dropna(subset=["value"])
    if cells.empty:
        st.info("No numerical associations to display.")
        return
    base = alt.Chart(cells).encode(x=alt.X("col:N", title="Predicted" if not correlation else None,sort=[str(x) for x in collabels]),
                                   y=alt.Y("row:N", title="Actual" if not correlation else None,sort=[str(x) for x in rowlabels]))
    scale=alt.Scale(domain=[-1,1],range=["#d75a6a","#f5f7fa","#355ac3"]) if correlation else alt.Scale(scheme="tealblues")
    rect=base.mark_rect(cornerRadius=5).encode(color=alt.Color("value:Q",scale=scale),tooltip=["row","col","value"])
    labels=base.mark_text(fontWeight=600).encode(text=alt.Text("value:Q",format=".2f" if correlation else "d"),
                    color=alt.condition(alt.datum.value>(.6 if correlation else cells["value"].max()*.7),alt.value("white"),alt.value("#14253a")))
    st.altair_chart((rect+labels).properties(height=max(220, min(500,len(rowlabels)*34))), width="stretch")

with st.sidebar:
    st.title("DataDoctor.")
    st.caption("Data quality & ML observability")
    st.markdown("**Cloud portfolio demo · v2.0**")
    view = st.radio("Workspace", ["Overview", "Data profile", "Quality checks", "Drift monitoring",
                                 "Anomaly detection", "Data repair", "Model performance", "Experiment lab"])
    st.divider()
    with st.form("scan_config_form"):
        st.markdown("**Scan settings**")
        selected = st.selectbox("Sample dataset", ["Customer churn", "Wine (UCI)"])
        contamination = st.number_input("Anomaly contamination", min_value=.01,max_value=.20,value=.02,step=.01,format="%.2f")
        alpha=st.number_input("FDR alpha",min_value=.01,max_value=.25,value=.05,step=.01,format="%.2f")
        ks=st.number_input("KS effect threshold",min_value=.0,max_value=1.,value=.10,step=.05,format="%.2f")
        js=st.number_input("JS effect threshold",min_value=.0,max_value=1.,value=.10,step=.05,format="%.2f")
        submitted=st.form_submit_button("Analyze sample",type="primary",width="stretch")
    if submitted or "scan_config" not in st.session_state:
        st.session_state.scan_config=(selected,contamination,alpha,ks,js)
        st.session_state.pop("repair_result", None)
    st.caption("Sample-only workspace. No account, file uploads or persistent scan history.")
    st.link_button("Source code on GitHub","https://github.com/kameshvishwakarma/DataDoctor",width="stretch")

dataset,*settings=st.session_state.scan_config
with st.spinner("Analyzing sample with the DataDoctor engine…"):
    current, reference, result=sample_scan(dataset,*settings)
q=result["quality"]; d=result["drift"]; a=result["anomalies"]
st.title(view)
if view not in ("Model performance","Experiment lab"):
    st.caption(f'{result["dataset"]}  ·  {result["rows"]:,} rows  ·  {result["cols"]} columns  ·  baseline: {result["reference"]}')
else:
    st.caption("Independent sample-based evaluation using the original analysis engine.")
st.info("Public demonstration • curated synthetic and public benchmark data only. For private datasets, use the original local app.")

if view=="Overview":
    cards=st.columns(4)
    cards[0].metric("Data health",f'{q["score"]:.1f}/100',help=f'{q["coverage"]}% scoring weight measured')
    cards[1].metric("Rows scanned",f'{result["rows"]:,}')
    cards[2].metric("Affected quality rows",f'{q["affected_rows"]:,}',help="A row may have multiple findings.")
    cards[3].metric("Drifted features",f'{d["count"]}/{d["tested"]}')
    if q["affected_rows"]:
        st.warning(f'Review required: {q["affected_rows"]/result["rows"]:.1%} of rows have findings. A high aggregate score does not prove accuracy.')
    l,r=st.columns([1.15,1])
    with l:
        st.subheader("Health dimensions")
        for dim in q["dimensions"]:
            if dim["score"] is None: st.caption(f'{dim["name"]}: Not measured')
            else:
                st.progress(float(dim["score"])/100,text=f'{dim["name"]} · {dim["score"]:.1f}%')
        st.caption(f'Coverage: {q["coverage"]}% of scoring weight. Unmeasured dimensions excluded.')
    with r:
        st.subheader("Priority findings")
        for issue in result["alerts"][:6]:
            st.markdown(f'**{issue["severity"].upper()}** · {issue["message"]}')
            st.caption(issue["detail"])
        if not result["alerts"]: st.success("No alerts generated.")
    l,r=st.columns(2)
    with l:
        st.subheader("Quality issue distribution")
        issues=pd.DataFrame(q["issues"])
        if not issues.empty:
            counts=issues.groupby("code",as_index=False)["count"].sum().rename(columns={"code":"Check","count":"Findings"})
            bar(counts,"Check:N","Findings:Q",GOLD,title="Findings (may overlap)")
        else: st.info("No detected findings.")
    with r:
        st.subheader("Potential anomaly flags")
        methods=pd.DataFrame(a["methods"]).rename(columns={"name":"Method","count":"Rows"})
        if not methods.empty: bar(methods[["Method","Rows"]],"Method:N","Rows:Q",BLUE,title="Rows flagged")
        st.caption(f'{a["count"]} consensus flags; unusual records are not confirmed errors.')
    st.subheader("Export scan")
    c1,c2,c3,c4=st.columns(4)
    c1.download_button("Diagnostic PDF",pdf_report(result),"datadoctor_report.pdf","application/pdf")
    c2.download_button("Scan JSON",json_bytes(result),"datadoctor_report.json","application/json")
    c3.download_button("Current CSV",current.to_csv(index=False).encode(),result["dataset"],"text/csv")
    c4.download_button("Reference CSV",reference.to_csv(index=False).encode(),result["reference"],"text/csv")

elif view=="Data profile":
    st.subheader("Column inventory")
    table(result["profile"]["columns"],["name","type","missing_pct","unique","mean","median","std","min","max"])
    p=result["profile"]["correlation"]
    st.subheader("Pearson correlation")
    st.caption("Numeric non-ID features. Correlation is not causation.")
    if p["columns"]: heatmap(p["values"],p["columns"],p["columns"],True)
    else: st.info("No eligible numeric columns.")
    feature=st.selectbox("Inspect distribution",[x["name"] for x in result["profile"]["columns"]])
    item=next(x for x in result["profile"]["columns"] if x["name"]==feature)
    if item.get("distribution"):
        bar(pd.DataFrame(item["distribution"]),"label:N","count:Q",BLUE,title="Records")
    st.subheader("Current sample")
    st.dataframe(current.head(50),hide_index=True,width="stretch")

elif view=="Quality checks":
    for col, (label,value) in zip(st.columns(4),[("Missing cells",q["missing_cells"]),("Exact duplicates",q["duplicates"]),("Invalid cells",q["invalid_cells"]),("Affected rows",q["affected_rows"])]):
        col.metric(label,f"{value:,}")
    st.subheader("Detected findings")
    st.caption("Sample positions are 1-based. Counts can overlap.")
    filter_text=st.text_input("Filter findings",placeholder="e.g. monthly_spend")
    findings=[x for x in q["issues"] if filter_text.lower() in json.dumps(x,default=str).lower()]
    table(findings,["column","code","severity","count","message","rows","action"])
    st.subheader("Schema comparison")
    table(q["schema"])
    st.subheader("Diagnostic hypotheses")
    table(result["diagnoses"])
    with st.expander("Configured validation rules"):
        st.json(result["rules"])

elif view=="Drift monitoring":
    for col,(label,value) in zip(st.columns(4),[("Flagged",d["count"]),("Tested",d["tested"]),("Not flagged",d["tested"]-d["count"]),("FDR alpha",d["alpha"])]): col.metric(label,value)
    st.caption(d["note"])
    if d["features"]:
        feature=st.selectbox("Distribution comparison",[x["column"] for x in d["features"]])
        f=next(x for x in d["features"] if x["column"]==feature)
        l,r=st.columns([1.4,1])
        with l:
            bins=pd.DataFrame(f["bins"]).rename(columns={"label":"Bin","reference":"Reference","current":"Current"})
            chart=bins.melt("Bin",var_name="Series",value_name="Percent")
            grouped(chart,"Bin","Series","Percent",max(10,float(chart.Percent.max())*1.1))
        with r:
            st.subheader("Statistical evidence")
            st.metric(f["effect_name"],f'{f["effect"]:.4f}',help="Effect threshold: "+str(f["threshold"]))
            st.metric("Adjusted q",f'{f["q"]:.3g}')
            st.metric("Missingness shift",f'{f["missing_shift_pp"]:.2f} pp')
            st.write("Drift detected" if f["drift"] else "Not flagged (not proof of equivalence)")
        st.subheader("Feature-level drift")
        table([{**x,"status":"Drift" if x["drift"] else "Not flagged"} for x in d["features"]],
              ["column","type","test","effect","q","missing_shift_pp","status"])
    else:st.info("No eligible feature comparison.")

elif view=="Anomaly detection":
    st.metric("Consensus flags",f'{a["count"]:,}')
    st.caption(a["note"])
    st.subheader("Detector results")
    table(a["methods"])
    st.subheader("Potential anomalies")
    table(a["rows"],["row","votes","methods","values"])
    with st.expander("Feature-level statistical bounds"):
        table(a["features"])

elif view=="Data repair":
    st.subheader("Select recommended operations")
    st.caption("Operations are opt-in. The original sample is not modified.")
    actions=result["suggestions"]
    if not actions:
        st.success("No repair suggestions were generated.")
    else:
        with st.form("repair_form_"+result["id"]):
            chosen=[action for i,action in enumerate(actions) if st.checkbox(action["description"],key=f'repair_{result["id"]}_{i}')]
            apply=st.form_submit_button("Apply selected repairs",type="primary")
        if apply:
            if not chosen:
                st.warning("Choose at least one operation.")
            else:
                try:
                    fixed,audit=repair(current,reference,result["rules"],chosen)
                    after,_=quality(fixed,reference,result["rules"])
                    st.session_state.repair_result=(result["id"],fixed,audit,after)
                except ValueError as exc: st.error(str(exc))
        saved=st.session_state.get("repair_result")
        if saved and saved[0]==result["id"]:
            _,fixed,audit,after=saved
            st.subheader("Before / after assessment")
            c1,c2,c3=st.columns(3)
            c1.metric("Repaired health",f'{after["score"]:.2f}/100',f'{after["score"]-q["score"]:+.2f} points')
            c2.metric("Rows after repair",len(fixed),len(fixed)-len(current),delta_color="off")
            c3.metric("Affected rows after repair",after["affected_rows"],after["affected_rows"]-q["affected_rows"],delta_color="inverse")
            st.caption("Removing flags does not prove imputed values are correct.")
            table(audit)
            st.download_button("Download repaired CSV",fixed.to_csv(index=False).encode(),"datadoctor_repaired.csv","text/csv",type="primary")

elif view=="Model performance":
    st.subheader("Customer churn · sample predictions")
    st.caption("Actual churn versus predicted_churn. This independent dataset contains 600 prediction pairs.")
    m=model_result()
    for col,(name,value) in zip(st.columns(4),m["metrics"].items()): col.metric(name,f"{value:.2%}")
    c1,c2,c3=st.columns(3)
    c1.metric("Correct predictions",f'{m["correct_predictions"]}/{m["rows_used"]}')
    c2.metric("Majority baseline",f'{m["majority_baseline"]:.1%}')
    c3.metric("Actual classes",m["actual_classes"])
    st.subheader("Confusion matrix")
    heatmap(m["confusion"]["matrix"],m["confusion"]["labels"],m["confusion"]["labels"])
    st.subheader("Class-level metrics")
    table(m["per_class"])
    st.download_button("Download metrics JSON",json_bytes(m),"model_metrics.json","application/json")

elif view=="Experiment lab":
    st.subheader("Controlled corruption experiment")
    st.caption("The original benchmark engine trains on the train split and evaluates the same fixed model on held-out clean, corrupted and repaired samples.")
    benchmark=st.selectbox("Experiment dataset",["Customer churn","Wine (UCI)"])
    if st.button("Run experiment",type="primary"):
        with st.spinner("Running seeded experiment…"):
            st.session_state.experiment_result=(benchmark,experiment_result(benchmark))
    entry=st.session_state.get("experiment_result")
    if entry and entry[0]==benchmark:
        e=entry[1]; rows=pd.DataFrame(e["results"])
        c1,c2,c3=st.columns(3)
        last=rows.iloc[-1]
        c1.metric("Clean accuracy",f'{last["clean_accuracy"]:.1%}')
        c2.metric("Corrupted at highest rate",f'{last["raw_accuracy"]:.1%}')
        c3.metric("Repaired at highest rate",f'{last["repaired_accuracy"]:.1%}',
                  f'{(last["repaired_accuracy"]-last["raw_accuracy"])*100:+.1f} pp')
        rates=rows.assign(Rate=rows.rate.map(lambda x:f"{x:.0%}"))
        rates=rates.rename(columns={"raw_accuracy":"Corrupted","repaired_accuracy":"Repaired"})
        chart=rates[["Rate","Corrupted","Repaired"]].melt("Rate",var_name="Condition",value_name="Accuracy")
        chart["Accuracy"]*=100
        st.subheader("Accuracy across corruption levels")
        grouped(chart,"Rate","Condition","Accuracy",100,y_title="Accuracy (%)")
        st.subheader("Detection performance at highest rate")
        for c in ("quality_precision","quality_recall","isolation_f1"):
            st.progress(float(last[c]),text=f'{c.replace("_"," ").title()} · {last[c]:.1%}')
        st.caption(f'{e["model"]} · {e["train_rows"]} train / {e["test_rows"]} test rows.')
        st.dataframe(rows,hide_index=True,width="stretch")
        st.warning(e["note"])
        st.download_button("Download experiment results",json_bytes(e),"experiment_results.json","application/json")

st.divider()
st.caption("DataDoctor by Kamesh Vishwakarma · MCA Data Science capstone · Sample-only cloud edition")
