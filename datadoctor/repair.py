"""Explicit, auditable non-destructive repair operations."""
import pandas as pd
import numpy as np
from .engine import kind,num,quality

SUPPORTED={"impute","convert_numeric","trim","drop_exact_duplicates","invalid_to_missing"}
def repair(df, reference, rules, actions):
    out=df.copy(deep=True); audit=[]
    for item in actions:
        action=item["action"]; c=item.get("column")
        if action not in SUPPORTED: raise ValueError("Unsupported repair action.")
        if action=="drop_exact_duplicates":
            n=len(out); out=out.drop_duplicates().reset_index(drop=True)
            audit.append({"action":action,"column":"all","changed":n-len(out)}); continue
        if c not in out: raise ValueError(f"Column not found: {c}")
        s=out[c].copy(); baseline=reference[c] if reference is not None and c in reference else s
        if action=="trim":
            out[c]=s.map(lambda v:v.strip() if isinstance(v,str) else v)
        elif action=="convert_numeric":
            out[c]=num(s)
        elif action=="invalid_to_missing":
            _,masks=quality(out,reference,rules)
            mask=np.zeros(len(out),dtype=bool)
            for key in [("invalid",c),("allowed",c)]:
                if key in masks: mask|=masks[key]
            out.loc[mask,c]=np.nan
        elif action=="impute":
            method=item.get("method","median" if kind(baseline)=="numeric" else "mode")
            if method in {"median","mean"}:
                b=num(baseline); fill=b.median() if method=="median" else b.mean()
            elif method=="mode":
                m=baseline.mode(dropna=True); fill=m.iloc[0] if len(m) else None
            else: raise ValueError("Imputation must be median, mean or mode.")
            if fill is None or pd.isna(fill): raise ValueError(f"No valid reference values for {c}.")
            # Existing mixed-type strings stay intact; convert separately if requested.
            out[c]=s.fillna(fill)
        changed=int((~(s.eq(out[c]) | (s.isna()&out[c].isna()))).fillna(True).sum())
        audit.append({"action":action,"column":c,"changed":changed})
    if out.empty: raise ValueError("Repair would leave no records.")
    return out,audit

def suggestions(df, q):
    result=[]; seen=set()
    def add(action,c,description,method=None):
        if (action,c) in seen:return
        seen.add((action,c))
        item={"action":action,"description":description}
        if c is not None:item["column"]=c
        if method:item["method"]=method
        result.append(item)
    for i in q["issues"]:
        c=i["column"]; code=i["code"]
        if code=="missing":
            add("impute",c,f"Fill missing {c} using a reference statistic","median" if kind(df[c])=="numeric" else "mode")
        elif code in {"invalid","allowed"}:
            add("invalid_to_missing",c,f"Set invalid {c} values to missing for review")
            add("impute",c,f"Fill missing {c} using a reference statistic","median" if kind(df[c])=="numeric" else "mode")
        elif code=="whitespace":
            add("trim",c,f"Trim whitespace in {c}")
        elif code=="duplicate_row":
            add("drop_exact_duplicates",None,"Remove exact duplicate rows after confirming repeats are not valid")
    # Deduplicate the original records before imputation can make distinct rows equal.
    return sorted(result,key=lambda a:{"drop_exact_duplicates":0,"trim":1,"invalid_to_missing":2,"impute":3}[a["action"]])
