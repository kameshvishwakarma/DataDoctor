"""Non-destructive, replayable cleaning recipes for a bounded cloud dataframe."""
from dataclasses import dataclass, field
import math
import json
import pandas as pd
import numpy as np
from cloud_ingest import MAX_FRAME_BYTES, MAX_TEXT, headers
from datadoctor.engine import num, kind, val

MAX_STEPS = 16
OPS = {"drop_duplicates", "trim", "fill_mean", "fill_median", "fill_mode",
       "fill_value", "drop_missing", "replace", "numeric", "text", "datetime",
       "rename", "drop_column"}

def safe_value(raw):
    try:
        v=json.loads(raw)
    except (ValueError, TypeError):
        raise ValueError('Enter a JSON scalar, e.g. 25, "Unknown", or null.')
    if isinstance(v,(dict,list)) or (isinstance(v,str) and len(v)>MAX_TEXT):
        raise ValueError("Use a scalar value up to 2,048 characters.")
    if isinstance(v,(int,float)) and not isinstance(v,bool) and (not math.isfinite(v) or abs(v)>1e100):
        raise ValueError("Unsupported numeric value.")
    return v

def canonical(raw):
    if not isinstance(raw,dict) or raw.get("op") not in OPS:
        raise ValueError("Choose a supported cleaning operation.")
    op={"op":raw["op"]}
    for k in ("column","value","replacement"):
        if k in raw:
            if not isinstance(raw[k],str) or len(raw[k])>4096:
                raise ValueError("Invalid cleaning parameter.")
            op[k]=raw[k]
    return op

def mem(df):
    return int(df.memory_usage(index=True,deep=True).sum())

def eq(a,b):
    return ((a.eq(b)) | (a.isna()&b.isna())).fillna(False)

def execute(df,steps):
    out=df.copy(deep=True)
    ancestry={c:c for c in df.columns}
    audit=[]
    for raw in steps:
        step=canonical(raw); op=step["op"]; c=step.get("column"); old_n=len(out)
        if op=="drop_duplicates":
            out=out.drop_duplicates(); count=old_n-len(out); detail="rows removed"
        elif c not in out:
            raise ValueError("Select an existing column.")
        elif op=="drop_column":
            if len(out.columns)==1: raise ValueError("At least one column must remain.")
            out=out.drop(columns=[c]); ancestry.pop(c); count=old_n; detail="cells removed with column"
        elif op=="rename":
            new=step.get("value","").strip(); headers([new])
            if new in out and new!=c: raise ValueError("Column name already exists.")
            out=out.rename(columns={c:new}); ancestry[new]=ancestry.pop(c); count=int(c!=new); detail="column headers changed"
        elif op=="drop_missing":
            out=out.loc[out[c].notna()]; count=old_n-len(out); detail="rows removed"
        else:
            a=out[c]; b=a
            if op=="trim":
                b=a.map(lambda v:v.strip() if isinstance(v,str) else v)
                b=b.map(lambda v:np.nan if isinstance(v,str) and not v else v)
            elif op in {"fill_mean","fill_median"}:
                n=num(a)
                if (a.notna()&n.isna()).any(): raise ValueError("Convert mixed values to numeric first.")
                fill=n.mean() if op=="fill_mean" else n.median()
                if pd.isna(fill): raise ValueError("No valid numeric values for imputation.")
                b=n.fillna(fill)
            elif op=="fill_mode":
                m=a.mode(dropna=True)
                if m.empty: raise ValueError("No non-missing value to use.")
                b=a.fillna(m.iloc[0])
            elif op=="fill_value":
                v=safe_value(step.get("value",""))
                if v is None: raise ValueError("Choose a non-null fill value.")
                b=a.astype(object).where(a.notna(),v)
            elif op=="replace":
                v=safe_value(step.get("value","")); new=safe_value(step.get("replacement",""))
                mask=a.isna() if v is None else a.eq(v).fillna(False)
                b=a.astype(object).where(~mask,new)
            elif op=="numeric":
                b=num(a)
                if (b.abs()>1e100).any(): raise ValueError("Numeric magnitude exceeds the supported limit.")
            elif op=="text":
                b=a.astype("string")
            elif op=="datetime":
                b=pd.to_datetime(a,errors="coerce",format="mixed",utc=True)
            count=int((~eq(a,b)).sum()); detail="cell values changed"
            if str(a.dtype)!=str(b.dtype): detail+="; type "+str(a.dtype)+" → "+str(b.dtype)
            out[c]=b
        if out.empty: raise ValueError("This operation would remove every row.")
        if mem(out)>MAX_FRAME_BYTES: raise ValueError("Working data exceeds the memory budget.")
        audit.append({"operation":op,"column":c or "(all)","count":int(count),"detail":detail})
    return out, ancestry, audit

def compact(v):
    v=val(v)
    return v[:120]+"…" if isinstance(v,str) and len(v)>120 else v

def metrics(df):
    return {"rows":len(df),"columns":len(df.columns),"missing":int(df.isna().sum().sum()),
            "duplicates":int(df.duplicated().sum())}

@dataclass
class Studio:
    scan_id: str
    steps: list = field(default_factory=list)
    undone: list = field(default_factory=list)

    def apply(self,df,step):
        if len(self.steps)>=MAX_STEPS: raise ValueError("Recipe limit: 16 operations. Export or rescan your result.")
        steps=self.steps+[canonical(step)]
        execute(df,steps) # validate the complete recipe before committing
        self.steps=steps
        self.undone=[]

    def move(self,df,action):
        if action=="undo" and self.steps:
            self.undone.append(self.steps.pop())
        elif action=="redo" and self.undone:
            steps=self.steps+[self.undone[-1]]
            execute(df,steps)
            self.steps=steps
            self.undone.pop()
        elif action=="reset":
            self.steps=[];self.undone=[]

    def load(self,df,steps):
        if not isinstance(steps,list) or len(steps)>MAX_STEPS: raise ValueError("Invalid or oversized saved recipe.")
        steps=[canonical(s) for s in steps]
        execute(df,steps)
        self.steps=steps;self.undone=[]

    def state(self,df,row=0,col=0):
        out,ancestry,audit=execute(df,self.steps)
        # Align previews by immutable original row positions, even after deletion.
        row=max(0,min(int(row),max(0,len(df)-1)))
        col=max(0,min(int(col),max(len(df.columns),len(out.columns))-1))
        # Columns are independently paged. Renamed columns retain ancestry.
        before_cols=list(df.columns)[col:col+8]; after_cols=list(out.columns)[col:col+8]
        before=[]; after=[]
        for i in range(row,min(row+12,len(df))):
            original=df.iloc[i]
            before.append({"row":i+1,"values":[compact(original[c]) for c in before_cols]})
            if i not in out.index:
                after.append({"row":i+1,"removed":True,"values":[],"changed":[]})
            else:
                r=out.loc[i]
                changed=[]
                for c in after_cols:
                    orig=original[ancestry[c]]; now=r[c]
                    unchanged=(pd.isna(orig) and pd.isna(now)) or (not pd.isna(orig) and not pd.isna(now) and orig==now and c==ancestry[c])
                    changed.append(not bool(unchanged))
                after.append({"row":i+1,"removed":False,"values":[compact(r[c]) for c in after_cols],"changed":changed})
        return {"original":metrics(df),"working":metrics(out),"columns":list(out.columns),
                "before_cols":before_cols,"after_cols":after_cols,"before":before,"after":after,
                "row":row,"col":col,"steps":self.steps,"audit":audit,"can_redo":bool(self.undone)}

def recommendations(df, findings):
    """Evidence-based heuristics, not an LLM or automatic correctness claim."""
    items=[]
    if df.duplicated().any():
        items.append({"title":"Review exact duplicates","evidence":f"{int(df.duplicated().sum()):,} exact repeated rows after the first occurrence.",
                      "reason":"Repeated events can be legitimate; remove only after confirming their meaning.","risk":"review",
                      "step":{"op":"drop_duplicates"}})
    for c in df:
        s=df[c]; missing=int(s.isna().sum()); fraction=missing/len(s)
        if missing:
            n=num(s).dropna()
            numeric=kind(s)=="numeric" and len(n)==int(s.notna().sum())
            skew=float(n.skew()) if numeric and len(n)>2 else 0
            # No auto-imputation for wholly missing columns, identifiers or heavy missingness.
            if fraction>=.4 or str(c).lower().endswith("_id") or str(c).lower()=="id":
                method=None; reason="High missingness or an identifier warrants source review; automatic imputation can invent data."
            elif numeric and len(n):
                method="fill_median" if not math.isfinite(skew) or abs(skew)>1 else "fill_mean"
                reason="Median is less sensitive to skew and outliers." if method=="fill_median" else "Mean is a candidate for a roughly symmetric numeric distribution."
            else:
                method="fill_mode" if s.notna().any() else None
                reason="Mode can preserve a common category but may distort the category distribution."
            items.append({"title":"Missing values: "+c,"evidence":f"{missing:,} missing values ({fraction:.1%}).",
                          "reason":reason,"risk":"review" if method is None or fraction>.15 else "candidate",
                          "step":{"op":method,"column":c} if method else None})
        whitespace=int(s.map(lambda v:isinstance(v,str) and v!=v.strip()).sum())
        if whitespace:
            items.append({"title":"Text normalization: "+c,"evidence":f"{whitespace:,} cells have surrounding whitespace.",
                          "reason":"Trimming may harmonize categories; check whether whitespace has meaning.","risk":"candidate",
                          "step":{"op":"trim","column":c}})
        if kind(s)!="numeric" and s.notna().any():
            ratio=float(num(s).notna().sum()/s.notna().sum())
            if .75<=ratio<1:
                items.append({"title":"Mixed numeric/text values: "+c,"evidence":f"{ratio:.1%} of populated cells parse as numeric.",
                              "reason":"Conversion changes unparseable values to missing. Review examples before converting.","risk":"review",
                              "step":{"op":"numeric","column":c}})
    for issue in findings:
        if issue["code"] in {"invalid","allowed","duplicate_key","schema","stale"}:
            items.append({"title":issue["column"]+": "+issue["code"].replace("_"," "),
                          "evidence":issue["message"]+(" ("+str(issue["count"])+")" if issue["count"] is not None else ""),
                          "reason":issue["action"],"risk":"review","step":None})
    return items[:100]
