"""Threshold policy and aggregate alerts, shared by cloud and local monitor."""
import math
DEFAULT_POLICY={"min_health":95.0,"max_affected_pct":10.0,"max_drift":0,"max_anomaly_pct":10.0}
def policy(raw):
    if not isinstance(raw,dict):raise ValueError("Invalid monitor policy.")
    out={}
    for k,v in DEFAULT_POLICY.items():
        try:n=float(raw.get(k,v))
        except (TypeError,ValueError):raise ValueError("Enter a valid threshold.")
        if not math.isfinite(n) or not 0<=n<=100:raise ValueError("Thresholds must be between 0 and 100.")
        if k=="max_drift":
            if int(n)!=n:raise ValueError("Maximum drift must be a whole count.")
            n=int(n)
        out[k]=n
    return out

def check(summary,config):
    config=policy(config)
    rows=summary["rows"];affected=100*summary["affected"]/max(rows,1);anomaly=100*summary["anomaly"]/max(rows,1)
    conditions=[("Health below minimum",summary["health"],config["min_health"],"<",summary["health"]<config["min_health"]),
        ("Affected row rate above maximum",affected,config["max_affected_pct"],">",affected>config["max_affected_pct"]),
        ("Anomaly rate above maximum",anomaly,config["max_anomaly_pct"],">",anomaly>config["max_anomaly_pct"])]
    if summary.get("drift_available"):
        conditions.append(("Drifted feature count above maximum",summary["drift"],config["max_drift"],">",summary["drift"]>config["max_drift"]))
    return {"dataset":summary["dataset"],"created_at":summary["created_at"],"health":summary["health"],"rows":rows,
        "affected_pct":round(affected,3),"anomaly_pct":round(anomaly,3),"drift":summary["drift"] if summary.get("drift_available") else None,
        "alerts":[{"name":name,"value":round(value,3),"threshold":threshold,"operator":op} for name,value,threshold,op,fired in conditions if fired]}
