"""Deterministic data quality, profiling, schema and anomaly checks."""
from __future__ import annotations
import math
import re
import numpy as np
import pandas as pd
from pandas.api.types import is_numeric_dtype, is_bool_dtype, is_datetime64_any_dtype
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor

MAX_ROWS = 150_000
MAX_COLS = 100
MAX_ML_ROWS = 20_000
MISSING_TOKENS = {"", "null", "none", "nan", "n/a", "na"}

def clean_input(df):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    if not len(df) or not len(df.columns):
        raise ValueError("The dataset must contain at least one row and one column.")
    if len(df) > MAX_ROWS or len(df.columns) > MAX_COLS:
        raise ValueError(f"Limit: {MAX_ROWS:,} rows and {MAX_COLS} columns per upload. Sample larger datasets first.")
    if df.columns.duplicated().any() or any(not c for c in df.columns):
        raise ValueError("Column names must be unique and non-empty.")
    for c in df.select_dtypes(include=["object", "string"]).columns:
        df[c] = df[c].map(lambda v: np.nan if isinstance(v, str) and v.strip().lower() in MISSING_TOKENS else v)
    for c in df.select_dtypes(include=["number"]).columns:
        df[c] = df[c].replace([np.inf, -np.inf], np.nan)
    return df.reset_index(drop=True)

def kind(s):
    if is_bool_dtype(s): return "categorical"
    if is_numeric_dtype(s): return "numeric"
    if is_datetime64_any_dtype(s): return "datetime"
    nonnull = s.dropna()
    if len(nonnull) and pd.to_numeric(nonnull, errors="coerce").notna().mean() >= .95:
        return "numeric"
    return "categorical"

def num(s):
    # Convert infinities to missing before any statistics.
    return pd.to_numeric(s, errors="coerce").replace([np.inf, -np.inf], np.nan)

def val(v):
    if v is None or pd.isna(v): return None
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (np.floating, float)): return float(v) if math.isfinite(v) else None
    if isinstance(v, (np.bool_, bool)): return bool(v)
    if isinstance(v, (str, int)): return v
    return str(v)

def is_identifier(c):
    return bool(re.search(r"(^id$|^id_|_id$|identifier|^uuid$)", c.lower()))

def describe(df):
    cols=[]
    for c in df:
        s=df[c]; t=kind(s); n=num(s).dropna() if t=="numeric" else None
        p={"name":c,"type":t,"dtype":str(s.dtype),"missing":int(s.isna().sum()),"missing_pct":round(s.isna().mean()*100,2),
           "unique":int(s.nunique(dropna=True)), "examples":[val(v) for v in s.dropna().head(3)]}
        if n is not None and len(n):
            p.update({"mean":val(n.mean()),"median":val(n.median()),"std":val(n.std()),"min":val(n.min()),"max":val(n.max()),
                      "skew":val(n.skew()),"q1":val(n.quantile(.25)),"q3":val(n.quantile(.75))})
            counts, edges=np.histogram(n, bins=min(12,max(1,n.nunique())))
            p["distribution"]=[{"label":f"{edges[i]:.3g}–{edges[i+1]:.3g}","count":int(x)} for i,x in enumerate(counts)]
        else:
            p["distribution"]=[{"label":str(k)[:80],"count":int(v)} for k,v in s.astype("string").value_counts().head(12).items()]
        cols.append(p)
    nc=[c for c in df if kind(df[c])=="numeric" and not is_identifier(c)][:20]
    corr=pd.DataFrame({c:num(df[c]) for c in nc}).corr() if nc else pd.DataFrame()
    return {"columns":cols,"correlation":{"columns":nc,"values":[[val(x) for x in r] for r in corr.to_numpy()]}}

def schema_check(df, ref):
    if ref is None: return [], None
    result=[]
    for c in ref:
        expected=kind(ref[c])
        if c not in df:
            result.append({"column":c,"expected":expected,"actual":"missing","status":"removed"}); continue
        actual=kind(df[c])
        status="unchanged" if expected==actual else "type changed"
        if df[c].dropna().empty: status="unverifiable"
        result.append({"column":c,"expected":expected,"actual":actual,"status":status})
    for c in df:
        if c not in ref: result.append({"column":c,"expected":"—","actual":kind(df[c]),"status":"added"})
    comparable=[r for r in result if r["status"]!="unverifiable"]
    score=100*sum(r["status"]=="unchanged" for r in comparable)/len(comparable) if comparable else None
    return result,score

def issue(code, c, mask, df, severity, message, action):
    indices=np.flatnonzero(np.asarray(mask,dtype=bool))
    if not len(indices): return None
    return {"code":code,"column":c,"count":int(len(indices)),"severity":severity,"message":message,
            "action":action,"rows":[int(i+1) for i in indices[:12]],"fraction":round(len(indices)/len(df)*100,2)}

def quality(df, reference=None, rules=None):
    rules=rules or {}
    issues=[]; invalid_total=0; validity_checks=0; key_duplicates=np.zeros(len(df),dtype=bool); consistency_total=0; consistency_checks=0; timely_total=0; timely_checks=0
    masks={}
    def add(code,c,mask,sev,msg,action):
        a=issue(code,c,mask,df,sev,msg,action)
        if a: issues.append(a); masks[(code,c)]=np.asarray(mask,dtype=bool)
    for c in df:
        s=df[c]; missing=s.isna()
        add("missing",c,missing,"high" if missing.mean()>.15 else "medium","Missing or blank cells","Review missingness; impute or retain.")
        rule=rules.get(c,{})
        expected=rule.get("type","numeric" if "min" in rule or "max" in rule else ("datetime" if "timeliness_hours" in rule else (kind(reference[c]) if reference is not None and c in reference else kind(s))))
        bad=np.zeros(len(df),dtype=bool)
        if expected=="numeric":
            numeric=num(s); bad |= (s.notna() & numeric.isna()).to_numpy()
            if "min" in rule: bad |= (numeric<rule["min"]).fillna(False).to_numpy()
            if "max" in rule: bad |= (numeric>rule["max"]).fillna(False).to_numpy()
            validity_checks+=int(s.notna().sum()); invalid_total+=int(bad.sum())
            add("invalid",c,bad,"high","Value violates numeric type or configured range","Convert or replace invalid values; review ranges.")
        elif expected=="datetime":
            bad=(s.notna() & pd.to_datetime(s,errors="coerce",format="mixed").isna()).to_numpy()
            validity_checks+=int(s.notna().sum()); invalid_total+=int(bad.sum())
            add("invalid",c,bad,"high","Value cannot be parsed as datetime","Review date format.")
        if "allowed" in rule:
            invalid=(s.notna() & ~s.isin(rule["allowed"])).to_numpy()
            # Do not double count numeric/datetime validation; this is a separate check.
            validity_checks+=int(s.notna().sum()); invalid_total+=int(invalid.sum())
            add("allowed",c,invalid,"high","Value is outside the configured allowed set","Review category; replace only when justified.")
        if rule.get("unique"):
            dup=(s.notna() & s.duplicated(keep="first")).to_numpy()
            key_duplicates|=dup
            add("duplicate_key",c,dup,"high","Repeated value in configured unique key","Review entity identity; duplicates may be legitimate.")
        if rule.get("required"):
            add("required",c,missing,"high","Required value is missing","Recover source value or impute with approval.")
        if "timeliness_hours" in rule:
            timestamps=pd.to_datetime(s,errors="coerce",format="mixed",utc=True)
            age=(pd.Timestamp.now(tz="UTC")-timestamps).dt.total_seconds()/3600
            stale=(s.notna() & (timestamps.isna() | (age>rule["timeliness_hours"]) | (age<(-5/60)))).to_numpy()
            timely_checks+=int(s.notna().sum()); timely_total+=int(stale.sum())
            add("stale",c,stale,"high","Timestamp is stale, in the future, or unparseable","Check source refresh and timestamp timezone.")
        if rule.get("trim"):
            inconsistent=s.map(lambda x:isinstance(x,str) and x!=x.strip()).fillna(False).to_numpy()
            consistency_total+=int(inconsistent.sum()); consistency_checks+=int(s.notna().sum())
            add("whitespace",c,inconsistent,"low","Leading or trailing whitespace","Trim whitespace.")
    exact=df.duplicated(keep="first").to_numpy()
    add("duplicate_row","(all columns)",exact,"medium","Exact repeated rows (after first occurrence)","Confirm repeated events are not valid before removing.")
    schema,schema_score=schema_check(df,reference)
    for r in schema:
        if r["status"] in {"removed","added","type changed"}:
            issues.append({"code":"schema","column":r["column"],"count":None,"severity":"high" if r["status"]!="added" else "medium",
                           "message":f"Schema {r['status']}: {r['expected']} → {r['actual']}","action":"Review data contract and upstream pipeline.","rows":[],"fraction":None})
    for c,rule in rules.items():
        if c not in df and rule.get("required"):
            issues.append({"code":"schema","column":c,"count":None,"severity":"high","message":"Required column missing","action":"Restore required column from source.","rows":[],"fraction":None})
    dims={"Completeness":100*(1-df.isna().to_numpy().mean()),"Uniqueness":100*(1-(exact|key_duplicates).mean()),
          "Validity":100*(1-invalid_total/validity_checks) if validity_checks else None,
          "Consistency":100*(1-consistency_total/consistency_checks) if consistency_checks else None,"Schema conformity":schema_score,"Timeliness":100*(1-timely_total/timely_checks) if timely_checks else None}
    weights={"Completeness":25,"Uniqueness":15,"Validity":20,"Consistency":15,"Schema conformity":15,"Timeliness":10}
    # Unknown dimensions are excluded; scope/coverage is reported explicitly.
    active=sum(weights[k] for k,v in dims.items() if v is not None)
    score=sum(weights[k]*v for k,v in dims.items() if v is not None)/active
    return {"score":round(score,2),"coverage":active,"dimensions":[{"name":k,"score":round(v,2) if v is not None else None,"weight":weights[k]} for k,v in dims.items()],
            "issues":issues,"schema":schema,"duplicates":int(exact.sum()),"missing_cells":int(df.isna().sum().sum()),
            "invalid_cells":int(invalid_total),"affected_rows":int(np.logical_or.reduce(list(masks.values())).sum()) if masks else 0},masks

def anomalies(df, ref=None, contamination=.02, skip=None):
    if not 0<contamination<=.5: raise ValueError("Contamination must be between 0 and 0.5.")
    skip=set(skip or [])
    source=ref if ref is not None else df
    cols=[c for c in df if c in source and c not in skip and not is_identifier(c) and kind(source[c])=="numeric" and num(source[c]).nunique()>1][:30]
    if not cols: return {"methods":[],"features":[],"rows":[],"count":0,"note":"No usable non-ID numeric features."},{}
    n=len(df); base=pd.DataFrame({c:num(source[c]) for c in cols}); current=pd.DataFrame({c:num(df[c]) for c in cols})
    iqr=np.zeros(n,dtype=bool); z=np.zeros(n,dtype=bool); features=[]
    for c in cols:
        b=base[c].dropna(); x=current[c]
        q1,q3=b.quantile([.25,.75]); spread=q3-q1; sd=b.std(ddof=0)
        a=((x<q1-1.5*spread)|(x>q3+1.5*spread)).fillna(False).to_numpy() if spread>0 else np.zeros(n,dtype=bool)
        zz=((x-b.mean()).abs()>3*sd).fillna(False).to_numpy() if sd>0 else np.zeros(n,dtype=bool)
        iqr|=a; z|=zz
        features.append({"column":c,"iqr_count":int(a.sum()),"z_count":int(zz.sum()),"lower":val(q1-1.5*spread),"upper":val(q3+1.5*spread)})
    marks={"IQR":iqr,"Z-score":z}
    # Fit against reference (or current when no baseline); median imputation solely for detection.
    med=base.median(); bx=base.fillna(med).to_numpy(); cx=current.fillna(med).to_numpy()
    rng=np.random.default_rng(17)
    if len(bx)>MAX_ML_ROWS: bx=bx[rng.choice(len(bx),MAX_ML_ROWS,replace=False)]
    if len(bx)>=10:
        iso=IsolationForest(n_estimators=70,max_samples=min(256,len(bx)),contamination=contamination,random_state=17,n_jobs=1)
        iso.fit(bx); marks["Isolation Forest"]=iso.predict(cx)==-1
        # Scale LOF with reference robust dispersion; use novelty mode for held-out input.
        scale=base.quantile(.75)-base.quantile(.25); scale=scale.mask(scale<=0,1).fillna(1).to_numpy()
        # Cap LOF training sample to avoid quadratic cost and batch query scoring.
        lf=bx[:min(len(bx),4000)]/scale
        lof=LocalOutlierFactor(n_neighbors=min(20,len(lf)-1),novelty=True,contamination=contamination)
        lof.fit(lf)
        marks["Local Outlier Factor"]=np.concatenate([lof.predict(cx[i:i+2000]/scale)==-1 for i in range(0,n,2000)])
    consensus=np.sum(np.stack(list(marks.values())),axis=0)
    ranked=np.flatnonzero(consensus>=2); ranked=ranked[np.argsort(-consensus[ranked],kind="stable")]
    rows=[{"row":int(i+1),"votes":int(consensus[i]),"methods":[k for k,v in marks.items() if v[i]],"values":{c:val(df[c].iloc[i]) for c in cols[:6]}} for i in ranked[:100]]
    return {"methods":[{"name":k,"count":int(v.sum()),"pct":round(v.mean()*100,2)} for k,v in marks.items()],
            "features":features,"rows":rows,"count":int((consensus>=2).sum()),"note":"Potential anomalies require review. Consensus = at least two detectors; contamination is a model assumption, not a confirmed error rate."},marks
