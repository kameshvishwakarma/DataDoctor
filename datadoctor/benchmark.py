"""Real public Wine benchmark: held-out controlled corruption with known mask."""
import numpy as np
from sklearn.datasets import load_wine
from sklearn.model_selection import train_test_split
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from .engine import quality,anomalies
from .repair import repair

SOURCE="UCI Wine Recognition dataset, bundled with scikit-learn (load_wine; 178 records, 13 chemical measurements; class labels 0–2). https://archive.ics.uci.edu/dataset/109/wine"

def benchmark_data():
    data=load_wine(as_frame=True)
    df=data.frame.copy()
    df.columns=[c.replace(" ","_").replace("/","_") for c in df]
    features=list(df.columns.drop("target"))
    rules={c:{"type":"numeric","min":0} for c in features}
    rules["target"]={"allowed":[0,1,2],"required":True}
    tr,te=train_test_split(df,test_size=.35,random_state=12,stratify=df.target)
    return tr.reset_index(drop=True),te.reset_index(drop=True),features,rules

def corrupt_wine(frame,rate,seed=22):
    c=frame.copy();n=int(len(c)*rate);ids=np.random.default_rng(seed).permutation(len(c));mask=np.zeros(len(c),dtype=bool)
    for i,(col,value) in enumerate([("proline",np.nan),("alcohol",-999.0),("magnesium",-9999.0)]):
        idx=ids[i*n:(i+1)*n]
        c.loc[idx,col]=value;mask[idx]=True
    return c,mask

def wine_experiment():
    tr,te,features,rules=benchmark_data()
    model=make_pipeline(SimpleImputer(strategy="median"),StandardScaler(),LogisticRegression(max_iter=1000,random_state=12))
    model.fit(tr[features],tr.target);clean=model.predict(te[features])
    result=[]
    for rate in [0,.05,.10,.20,.30]:
        curr,truth=corrupt_wine(te,rate)
        _,m=quality(curr,tr,rules)
        masks=[v for (code,c),v in m.items() if code in {"missing","invalid","allowed"}]
        found=np.logical_or.reduce(masks) if masks else np.zeros(len(curr),dtype=bool)
        _,am=anomalies(curr,tr,skip=["target"])
        ml=am.get("Isolation Forest",np.zeros(len(curr),dtype=bool))
        actions=[{"action":"invalid_to_missing","column":c} for c in ["alcohol","magnesium"]]
        actions += [{"action":"impute","column":c,"method":"median"} for c in ["proline","alcohol","magnesium"]]
        fixed,_=repair(curr,tr,rules,actions)
        raw=model.predict(curr[features]);repaired=model.predict(fixed[features])
        result.append({"rate":rate,"corrupted_rows":int(truth.sum()),"test_rows":len(te),
                       "quality_precision":float(precision_score(truth,found,zero_division=0)),
                       "quality_recall":float(recall_score(truth,found,zero_division=0)),
                       "quality_f1":float(f1_score(truth,found,zero_division=0)),
                       "isolation_f1":float(f1_score(truth,ml,zero_division=0)),
                       "clean_accuracy":float(accuracy_score(te.target,clean)),
                       "raw_accuracy":float(accuracy_score(te.target,raw)),
                       "repaired_accuracy":float(accuracy_score(te.target,repaired)),
                       "raw_f1":float(f1_score(te.target,raw,average="macro",zero_division=0)),
                       "repaired_f1":float(f1_score(te.target,repaired,average="macro",zero_division=0))})
    return {"dataset":"Wine (UCI; public benchmark)","source":SOURCE,"model":"Multiclass Logistic Regression + training-only preprocessing",
            "train_rows":len(tr),"test_rows":len(te),"f1_average":"macro","results":result,
            "note":"Real public chemical measurements, with synthetic corruptions on disjoint held-out rows. Labels are unchanged. Small test set; results are specific to this fixed split and planted rules. Rule-based F1 = 0 at zero corruption by convention; no universal performance claim."}
