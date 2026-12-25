"""Seeded synthetic tabular datasets and controlled corruption/model experiment."""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from .engine import quality, anomalies
from .repair import repair

RULES={"customer_id":{"unique":True,"required":True},"age":{"type":"numeric","min":18,"max":100},"monthly_spend":{"type":"numeric","min":0,"max":2000},"tenure_months":{"type":"numeric","min":0,"max":120},"support_calls":{"type":"numeric","min":0,"max":40},"plan":{"allowed":["Basic","Plus","Premium"],"trim":True},"region":{"allowed":["North","South","East","West"]},"churn":{"allowed":[0,1]}}
FEATURES=["age","monthly_spend","tenure_months","support_calls","plan","region"]
def make_data(n=1200,seed=42,start=1,shift=0):
    r=np.random.default_rng(seed)
    age=np.clip(r.normal(38+shift,11,n),18,85).round().astype(int)
    tenure=r.integers(1,85,n); calls=r.poisson(2+shift*.05,n)
    spend=np.clip(r.normal(70+shift*2,23,n),5,250).round(2)
    plan=r.choice(["Basic","Plus","Premium"],n,p=[.5,.35,.15] if not shift else [.28,.42,.30])
    region=r.choice(["North","South","East","West"],n)
    logits=-.7+.42*calls-.025*tenure+.014*(spend-70)+.45*(plan=="Basic")
    churn=(r.random(n)<1/(1+np.exp(-logits))).astype(int)
    return pd.DataFrame({"customer_id":np.arange(start,start+n),"age":age,"monthly_spend":spend,"tenure_months":tenure,"support_calls":calls,"plan":plan,"region":region,"churn":churn})

def corrupt(df, rate=.08, seed=7):
    if not 0<=rate<=.5: raise ValueError("Corruption rate must be in [0, 0.5].")
    out=df.copy(); rng=np.random.default_rng(seed); n=int(len(out)*rate); truth=np.zeros(len(out),dtype=bool)
    out["age"]=out["age"].astype(float); out["monthly_spend"]=out["monthly_spend"].astype(float)
    ids=rng.permutation(len(out))
    for i,c in enumerate(["age","monthly_spend","plan"]):
        idx=ids[i*n:min((i+1)*n,len(out))]
        if not len(idx): continue
        out.loc[out.index[idx],c]=np.nan if i==0 else (99999 if i==1 else "INVALID")
        truth[idx]=True
    return out,truth

def demo_pair():
    ref=make_data(1500,42)
    cur=make_data(1000,43,2000,shift=11)
    cur,_=corrupt(cur,.045,9)
    cur.loc[150:169,"tenure_months"]=-8
    cur.loc[210:224,"plan"]=" Plus "
    cur=pd.concat([cur,cur.iloc[:20]],ignore_index=True)
    return cur,ref

def experiment(rates=None):
    rates=rates or [0,.05,.10,.20,.30]
    d=make_data(3500,61)
    tr,te=train_test_split(d,test_size=.35,random_state=12,stratify=d.churn)
    tr=tr.reset_index(drop=True);te=te.reset_index(drop=True)
    nums=FEATURES[:4];cats=FEATURES[4:]
    pipeline=make_pipeline(ColumnTransformer([("num",make_pipeline(SimpleImputer(strategy="median"),StandardScaler()),nums),
                      ("cat",make_pipeline(SimpleImputer(strategy="most_frequent"),OneHotEncoder(handle_unknown="ignore")),cats)]),
                      LogisticRegression(max_iter=500,random_state=12))
    pipeline.fit(tr[FEATURES],tr.churn)
    base=pipeline.predict(te[FEATURES]); result=[]
    for rate in rates:
        curr,known=corrupt(te,rate,22)
        _,m=quality(curr,tr,RULES)
        flagged=np.logical_or.reduce([v for (code,c),v in m.items() if code in {"missing","invalid","allowed"}]) if m else np.zeros(len(curr),dtype=bool)
        # ML detectors are evaluated against planted corruptions as well; they are not error ground truth.
        _,am=anomalies(curr,tr,skip=["churn"])
        ml=am.get("Isolation Forest",np.zeros(len(curr),dtype=bool))
        actions=[{"action":"invalid_to_missing","column":"monthly_spend"},{"action":"invalid_to_missing","column":"plan"},
                 {"action":"impute","column":"age","method":"median"},{"action":"impute","column":"monthly_spend","method":"median"},
                 {"action":"impute","column":"plan","method":"mode"}]
        fixed,_=repair(curr,tr,RULES,actions)
        raw_pred=pipeline.predict(curr[FEATURES]); fixed_pred=pipeline.predict(fixed[FEATURES])
        result.append({"rate":rate,"corrupted_rows":int(known.sum()),"test_rows":len(te),"quality_precision":float(precision_score(known,flagged,zero_division=0)),
                       "quality_recall":float(recall_score(known,flagged,zero_division=0)),"quality_f1":float(f1_score(known,flagged,zero_division=0)),
                       "isolation_f1":float(f1_score(known,ml,zero_division=0)),
                       "clean_accuracy":float(accuracy_score(te.churn,base)),"raw_accuracy":float(accuracy_score(te.churn,raw_pred)),
                       "repaired_accuracy":float(accuracy_score(te.churn,fixed_pred)),
                       "raw_f1":float(f1_score(te.churn,raw_pred)),"repaired_f1":float(f1_score(te.churn,fixed_pred))})
    return {"results":result,"train_rows":len(tr),"test_rows":len(te),"model":"Logistic regression + training-only preprocessing",
            "note":"Actual reproducible experiment on synthetic churn data; labels never corrupted. Rate is per corruption type across disjoint rows (up to 3× rate affected). The 0% condition has no positives; detection F1 is reported as 0 by convention. Repairs may improve or worsen performance."}
