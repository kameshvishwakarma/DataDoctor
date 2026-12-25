import uuid,time,math
from datetime import datetime,timezone
from .engine import describe,quality,anomalies
from .drift import drift
from .repair import suggestions

def validate_rules(rules):
    if not isinstance(rules,dict): raise ValueError("Rules must be a JSON object keyed by column.")
    allowed={"type","min","max","allowed","unique","required","trim","timeliness_hours"}
    for c,r in rules.items():
        if not isinstance(r,dict) or set(r)-allowed: raise ValueError(f"Invalid rule keys for {c}.")
        if r.get("type") not in {None,"numeric","categorical","datetime"}: raise ValueError(f"Unsupported type rule for {c}.")
        for k in ("min","max","timeliness_hours"):
            if k in r and (isinstance(r[k],bool) or not isinstance(r[k],(int,float)) or not math.isfinite(r[k])): raise ValueError(f"{k} for {c} must be numeric.")
        if "timeliness_hours" in r and r["timeliness_hours"]<=0: raise ValueError(f"timeliness_hours for {c} must be positive.")
        if "min" in r and "max" in r and r["min"]>r["max"]: raise ValueError(f"Invalid range for {c}.")
        if "allowed" in r and (not isinstance(r["allowed"],list) or any(isinstance(v,(dict,list)) for v in r["allowed"])): raise ValueError(f"allowed for {c} must be a flat list.")
        for k in ("unique","required","trim"):
            if k in r and not isinstance(r[k],bool): raise ValueError(f"{k} for {c} must be boolean.")
    return rules

def scan(df,reference,name,ref_name,rules,target=None,contamination=.02,alpha=.05,ks_threshold=.10,js_threshold=.10):
    started=time.perf_counter()
    q,_=quality(df,reference,rules); a,_=anomalies(df,reference,contamination,skip=[target] if target else None); d=drift(df,reference,alpha,ks_threshold,js_threshold)
    alerts=[]; diagnoses=[]
    for i in sorted(q["issues"],key=lambda x:({"high":0,"medium":1,"low":2}[x["severity"]],-(x["count"] or 0)))[:25]:
        alerts.append({"severity":i["severity"],"message":i["column"]+": "+i["message"],"detail":i["action"]})
    if d["count"]: alerts.append({"severity":"high","message":f"{d['count']} feature distributions have shifted","detail":"Investigate source, seasonality or population changes before retraining."})
    if a["count"]: alerts.append({"severity":"medium","message":f"{a['count']} rows flagged by multiple anomaly detectors","detail":"Review flagged records; unusual values need not be errors."})
    for code,hypothesis in [("missing","Upstream ingestion gaps or optional fields"),("invalid","Transformation or domain-rule mismatch"),("duplicate_row","Possible repeated ingestion or legitimate repeated events"),("schema","Possible upstream data contract change"),("whitespace","Inconsistent text normalization"),("stale","Delayed pipeline refresh or inconsistent timestamp timezone")]:
        matching=[i for i in q["issues"] if i["code"]==code]
        if matching: diagnoses.append({"hypothesis":hypothesis,"evidence":", ".join(f"{i['column']} ({i['count'] if i['count'] is not None else 'schema'})" for i in matching[:8]),"status":"Suspected — verify source"})
    if d["count"]: diagnoses.append({"hypothesis":"Population shift or collection change","evidence":", ".join(x["column"] for x in d["features"] if x["drift"]),"status":"Suspected — not proof of model degradation"})
    return {"id":uuid.uuid4().hex,"created_at":datetime.now(timezone.utc).isoformat(),"dataset":name,"reference":ref_name,"rows":len(df),"cols":len(df.columns),
            "quality":q,"profile":describe(df),"anomalies":a,"drift":d,"alerts":alerts,"diagnoses":diagnoses,
            "suggestions":suggestions(df,q),"rules":rules,"configuration":{"target":target,"contamination":contamination,"alpha":alpha,"ks_threshold":ks_threshold,"js_threshold":js_threshold},"elapsed":round(time.perf_counter()-started,3)}
