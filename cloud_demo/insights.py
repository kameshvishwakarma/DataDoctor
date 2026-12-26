"""Bounded exploratory statistics and a local NLP intent assistant.
All answers are computed from the active scan; no external text/data transmission.
"""
from functools import lru_cache
import math
import re
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from datadoctor.engine import kind, num
from studio import metrics, recommendations

def number(x):
    try:
        x=float(x)
        return round(x,6) if math.isfinite(x) else None
    except (ValueError, TypeError, OverflowError):return None

def numeric_series(df,c):
    if c not in df or kind(df[c])!="numeric":return None
    return num(df[c]).replace([np.inf,-np.inf],np.nan)

def is_id(c):
    return bool(re.search(r"(^|[_\s])(id|identifier)([_\s]|$)",str(c).lower()))

def distribution(df,c):
    s=df[c];n=numeric_series(df,c);missing=int(s.isna().sum())
    base={"column":c,"type":"numeric" if n is not None else "categorical","missing":missing,
          "unique":int(s.nunique(dropna=True)),"observations":int(s.notna().sum())}
    if n is not None:
        v=n.dropna()
        if len(v):
            lo,q1,med,q3,hi=v.quantile([0,.25,.5,.75,1]).tolist()
            # Histogram bins bounded, using complete valid numeric observations.
            counts,edges=np.histogram(v.to_numpy(dtype=float),bins=min(18,max(1,int(math.sqrt(len(v))))))
            base.update({"numeric_count":len(v),"mean":number(v.mean()),"std":number(v.std()),
                "min":number(lo),"q1":number(q1),"median":number(med),"q3":number(q3),"max":number(hi),
                "iqr_outliers":int(((v<q1-1.5*(q3-q1))|(v>q3+1.5*(q3-q1))).sum()),
                "histogram":[{"label":f"{number(a):g}–{number(b):g}","count":int(count)} for a,b,count in zip(edges[:-1],edges[1:],counts)]})
        else:base.update({"numeric_count":0,"mean":None,"std":None,"min":None,"q1":None,"median":None,"q3":None,"max":None,"iqr_outliers":0,"histogram":[]})
    else:
        counts=s.dropna().value_counts().head(12)
        base["categories"]=[{"label":str(k)[:120],"count":int(v)} for k,v in counts.items()]
        base["other"]=int(s.notna().sum()-counts.sum())
    return base

def overview(df):
    nums=[c for c in df if numeric_series(df,c) is not None]
    selected=[c for c in nums if not is_id(c)][:12]
    mat=pd.DataFrame({c:numeric_series(df,c) for c in selected})
    corr=mat.corr(method="pearson",min_periods=3)
    n=mat.notna().astype("int64"); counts=n.T.dot(n)
    summaries=[]
    for c in df:
        info=distribution(df,c)
        summaries.append({k:v for k,v in info.items() if k not in {"histogram","categories","other"}})
    return {"metrics":metrics(df),"columns":list(df.columns),"numeric":nums,
        "summaries":summaries,"correlation":{"columns":selected,"values":[[number(x) for x in row] for row in corr.to_numpy()],
        "counts":counts.to_numpy().tolist()}}

def relationship(df,x,y):
    a=numeric_series(df,x);b=numeric_series(df,y)
    if a is None or b is None or x==y:raise ValueError("Select two different numeric columns.")
    pair=pd.DataFrame({"x":a,"y":b}).dropna()
    coeff=number(pair.x.corr(pair.y)) if len(pair)>=3 and pair.x.nunique()>1 and pair.y.nunique()>1 else None
    points=pair.sample(n=min(600,len(pair)),random_state=42) if len(pair) else pair
    return {"x":x,"y":y,"pairs":len(pair),"pearson":coeff,
            "points":[[number(a),number(b)] for a,b in points.to_numpy()]}

def target_associations(df,target,task="auto"):
    if target not in df:raise ValueError("Choose a target column.")
    if task not in {"auto","categorical","numeric"}:raise ValueError("Unknown target type.")
    t=df[target];n=numeric_series(df,target)
    categorical=task=="categorical" or (task=="auto" and (n is None or t.nunique(dropna=True)<=10))
    if not categorical and n is None:raise ValueError("Select a numeric target or classification task.")
    classes=t.dropna().value_counts()
    if categorical and not 2<=len(classes)<=30:raise ValueError("Classification targets need 2–30 populated classes.")
    result=[]
    for c in df:
        v=numeric_series(df,c)
        if c==target or is_id(c) or v is None:continue
        pair=pd.DataFrame({"v":v,"t":t if categorical else n}).dropna()
        if len(pair)<3 or pair.v.nunique()<2:continue
        if categorical:
            center=pair.v.mean(); total=float(((pair.v-center)**2).sum())
            between=sum(len(g)*(g.mean()-center)**2 for _,g in pair.groupby("t")["v"])
            value=number(between/total) if total>0 else None
            method="Eta squared"
        else:value=number(pair.v.corr(pair.t));method="Pearson r"
        if value is not None:result.append({"column":c,"effect":value,"method":method,"pairs":len(pair)})
    result.sort(key=lambda x:abs(x["effect"]),reverse=True)
    return {"target":target,"task":"classification" if categorical else "regression",
        "classes":[{"label":str(k)[:120],"count":int(v)} for k,v in classes.items()] if categorical else [],
        "missing":int(t.isna().sum()),"associations":result[:30]}

EXAMPLES={
 "missing":["missing values null blank empty incomplete na counts","which column has the most missing values","how many missing entries","kitne missing value hai","missing data"],
 "duplicates":["duplicate rows repeated records duplicated data","remove duplicate count","how many duplicate rows","duplicates kitne hai"],
 "health":["data quality health score reliability issues errors","why is my dataset quality low","how good is my dataset","quality score kya hai"],
 "drift":["data drift baseline reference distribution shift changed features","which features drifted","distribution changes","drift kya hai"],
 "anomaly":["anomalies unusual outliers anomaly detection flagged records","how many outlier rows","find anomalies"],
 "clean":["cleaning repair recommendations fix dataset improve quality","how should i clean my data","what should i fix first","data clean kaise kare"],
 "describe":["summary describe dataset columns rows shape size statistics","average mean median distribution column statistics","tell me about the dataset","dataset ka summary"],
 "correlation":["correlation relationship strongest features association heatmap","which columns are correlated","pearson correlation"],
 "class":["class imbalance target labels classification distribution","class balance minority class","target distribution"]
}
@lru_cache(maxsize=1)
def intent_model():
    keys=[];phrases=[]
    for key,examples in EXAMPLES.items():
        keys.extend([key]*len(examples));phrases.extend(examples)
    vectorizer=TfidfVectorizer(ngram_range=(1,2),strip_accents="unicode",lowercase=True)
    return vectorizer,vectorizer.fit_transform(phrases),keys

def answer(df,scan,question,column=None):
    if not isinstance(question,str) or not 1<=len(question.strip())<=400:raise ValueError("Enter a question (1–400 characters).")
    if column and column not in df:raise ValueError("Select a column from the active dataset.")
    vectorizer,examples,keys=intent_model()
    scores=(examples@vectorizer.transform([question]).T).toarray().ravel()
    idx=int(scores.argmax()); intent=keys[idx] if scores[idx]>=.16 else "unknown"
    q=scan["quality"];d=scan["drift"];a=scan["anomalies"];rows=len(df)
    facts=[];suggestion="";line=""
    if intent=="missing":
        values=df.isna().sum().sort_values(ascending=False)
        if column:
            line=f"{column}: {int(values[column]):,} missing values ({values[column]/rows:.1%} of rows)."
        else:
            line=f"The active dataset has {int(values.sum()):,} missing cells across {int((values>0).sum())} columns."
        facts=[{"label":str(c),"value":f"{int(v):,} ({v/rows:.1%})"} for c,v in values.head(8).items() if v>0]
        suggestion="Inspect source causes before filling or dropping missing values. See Recommendations for reviewable candidates."
    elif intent=="duplicates":
        line=f"There are {int(df.duplicated().sum()):,} exact repeated rows after the first occurrence."
        suggestion="Exact repetition is not always an error; confirm its meaning before applying deduplication in Cleaning studio."
    elif intent=="health":
        line=f"Data health is {q['score']:.2f}/100, with {q['affected_rows']:,} affected quality rows ({q['affected_rows']/rows:.1%}). A high score can mask individual issues."
        facts=[{"label":i["column"]+": "+i["code"],"value":str(i["count"]) if i["count"] is not None else "review"} for i in q["issues"][:8]]
    elif intent=="drift":
        line=f"{d['count']} of {d['tested']} tested features are flagged for distribution shift." if d["available"] else "No reference was supplied. Drift cannot be measured."
        facts=[{"label":i["column"],"value":"Flagged"} for i in d.get("features",[]) if i.get("drift")][:12]
        suggestion="Distribution shift is not proof of reduced prediction accuracy."
    elif intent=="anomaly":
        line=f"{a['count']:,} rows met the scan's consensus anomaly criterion."
        suggestion="Anomalies are unusual records, not automatically confirmed errors."
    elif intent=="clean":
        line="These evidence-based candidates should be reviewed before modifying the working copy."
        facts=[{"label":i["title"],"value":i["evidence"]+" "+i["reason"]} for i in recommendations(df,q["issues"])[:8]]
        suggestion="Choose and explicitly approve operations in Cleaning studio or Cleaning pipelines."
    elif intent=="describe":
        if column:
            info=distribution(df,column);line=f"{column}: {info['type']}, {info['observations']:,} populated values."
            facts=[{"label":k.replace("_"," ").title(),"value":str(info[k])} for k in ("unique","missing","mean","median","std","min","max") if k in info]
        else:line=f"{scan['dataset']} contains {rows:,} rows and {len(df.columns)} columns.";facts=[{"label":str(c),"value":kind(df[c])} for c in df.columns[:20]]
    elif intent=="correlation":
        m=overview(df)["correlation"];v=m["values"];cols=m["columns"]
        pairs=sorted([(abs(v[i][j]),v[i][j],cols[i],cols[j],m["counts"][i][j]) for i in range(len(cols)) for j in range(i) if v[i][j] is not None],reverse=True)
        line="Strongest absolute Pearson correlations among the first 12 eligible numeric columns." if pairs else "Not enough varying numeric pairs for correlation."
        facts=[{"label":f"{x} ↔ {y}","value":f"r={r:.3f}; n={n}"} for _,r,x,y,n in pairs[:6]]
        suggestion="Correlation does not establish causation."
    elif intent=="class":
        if not column:line="Choose a target column to inspect class distribution."
        else:
            c=target_associations(df,column,"categorical");line=f"Class distribution for {column}; missing labels: {c['missing']:,}."
            facts=[{"label":i["label"],"value":str(i["count"])} for i in c["classes"]]
    else:
        line="I could not match that question to a supported dataset analysis."
        suggestion="Ask about missing values, duplicates, quality, drift, anomalies, cleaning, summary, correlation or class imbalance. Select a column for column-specific questions."
    return {"intent":intent,"question":question.strip(),"answer":line,"facts":facts,"suggestion":suggestion,
        "method":"TF-IDF / cosine similarity intent routing; measured results, not a generative model."}
