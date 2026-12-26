"""DataDoctor v4 workspace: pipelines, insights, recovery and monitoring."""
import json
import time
from urllib.parse import urlsplit
from advanced_backend import AdvancedWorkspace
from classic_backend import WORK_LOCK, download, repaired_csv
from studio import Studio, MAX_STEPS, canonical, recommendations, execute
from insights import overview, distribution, relationship, target_associations, answer
from monitoring import DEFAULT_POLICY, policy, check

def parse_recipe(raw):
    if not isinstance(raw,dict) or raw.get("version")!=1 or set(raw)-{"version","steps"}:
        raise ValueError("Use a DataDoctor recipe JSON object with version 1 and steps.")
    steps=raw.get("steps")
    if not isinstance(steps,list) or not 1<=len(steps)<=MAX_STEPS:raise ValueError("Use 1–16 cleaning operations.")
    return {"version":1,"steps":[canonical(x) for x in steps]}

class ProWorkspace(AdvancedWorkspace):
    def __init__(self,store=None):
        super().__init__(store)
        self.monitor=DEFAULT_POLICY.copy()
    def clear(self):
        super().clear()
        self.monitor=DEFAULT_POLICY.copy()

    def save(self,df,ref,*args,**kwargs):
        result=super().save(df,ref,*args,**kwargs)
        cfg=self.monitor
        if self.user:
            try:cfg=self.store.monitor_config(self.user["id"]) or DEFAULT_POLICY
            except Exception:self.db_warning=True
        evaluated=check(self.history[0],cfg)
        result["monitoring"]={"policy":cfg,"alerts":evaluated["alerts"]}
        # Surface automatically evaluated thresholds with ordinary scan alerts.
        result["alerts"].extend({"severity":"medium","message":"Monitor: "+a["name"],
           "detail":f'Observed {a["value"]}; configured threshold {a["operator"]} {a["threshold"]}.'} for a in evaluated["alerts"])
        return result

    def monitoring_data(self):
        if self.user:
            uid=self.user_id()
            cfg=self.store.monitor_config(uid) or DEFAULT_POLICY.copy()
            records=self.store.history(uid)
        else:cfg=self.monitor;records=self.history
        return {"policy":cfg,"account":bool(self.user),"records":[check(row,cfg) for row in records[:100]]}

    def dispatch(self,method,url,body=None):
        if not isinstance(url,str):raise ValueError("Invalid request.")
        path=urlsplit(url).path
        if not path.startswith("/api/v4/"):return super().dispatch(method,url,body)
        if time.monotonic()-self.last_active>900:self.clear();self.user=None
        if path.startswith(("/api/v4/pipeline","/api/v4/eda","/api/v4/assistant")):
            if not WORK_LOCK.acquire(blocking=False):raise ValueError("Cloud engine busy. Try again shortly.")
            try:return super().dispatch(method,url,body)
            finally:WORK_LOCK.release()
        return super().dispatch(method,url,body)

    def _dispatch(self,method,url,body=None):
        parsed=urlsplit(url);path=parsed.path
        if not path.startswith("/api/v4/"):return super()._dispatch(method,url,body)
        if parsed.scheme or parsed.netloc or parsed.query or len(url)>240 or method not in {"GET","POST"}:
            raise ValueError("Invalid request.")
        if len(json.dumps(body,allow_nan=False).encode("utf8"))>24000:raise ValueError("Request too large.")
        body=body or {}
        if not isinstance(body,dict):raise ValueError("Invalid body.")

        if path=="/api/v4/account/recovery" and method=="POST":
            self.user_id()
            return {"code":self.store.recovery_code(self.user,body.get("password"))}
        if path=="/api/v4/account/reset" and method=="POST":
            if self.user:raise ValueError("Sign out before resetting a password.")
            self.store.reset_password(body.get("username"),body.get("code"),body.get("new_password"))
            return {"status":"password_reset"}
        if path=="/api/v4/account/password" and method=="POST":
            self.user_id()
            self.user=self.store.change_password(self.user,body.get("password"),body.get("new_password"))
            return {"status":"password_changed"}

        if path=="/api/v4/monitor" and method=="GET":return self.monitoring_data()
        if path=="/api/v4/monitor" and method=="POST":
            cfg=policy(body)
            if self.user:self.store.save_monitor_config(self.user_id(),cfg)
            else:self.monitor=cfg
            return self.monitoring_data()
        if path=="/api/v4/monitor/report" and method=="GET":
            return download(json.dumps(self.monitoring_data(),ensure_ascii=False,allow_nan=False,indent=2).encode(),"application/json","datadoctor_monitor.json")

        s,df=self.active()
        if path=="/api/v4/pipeline" and method=="GET":
            return {"recipe":{"version":1,"steps":self.studio.steps},"columns":list(df),
                "candidates":[i for i in recommendations(df,s["quality"]["issues"]) if i["step"]][:MAX_STEPS]}
        if path=="/api/v4/pipeline/export" and method=="GET":
            if not self.studio.steps:raise ValueError("Build a cleaning recipe first.")
            return download(json.dumps({"version":1,"steps":self.studio.steps},indent=2,ensure_ascii=False).encode(),"application/json","datadoctor_pipeline.json")
        if path in {"/api/v4/pipeline/preview","/api/v4/pipeline/apply"} and method=="POST":
            recipe=parse_recipe(body.get("recipe"))
            candidate=Studio(s["id"])
            candidate.load(df,recipe["steps"])
            state=candidate.state(df)
            if path.endswith("/apply"):
                if body.get("confirm") is not True:raise ValueError("Confirm the full recipe before replacing the working copy.")
                # Replace only after successful validation. Source remains unchanged.
                # Treat every pipeline step as an ordinary undoable studio operation.
                self.studio=candidate
            return state
        if path=="/api/v4/eda" and method=="GET":return overview(df)
        if path=="/api/v4/eda/distribution" and method=="POST":
            col=body.get("column")
            if col not in df:raise ValueError("Select an existing column.")
            return distribution(df,col)
        if path=="/api/v4/eda/scatter" and method=="POST":return relationship(df,body.get("x"),body.get("y"))
        if path=="/api/v4/eda/target" and method=="POST":return target_associations(df,body.get("target"),body.get("task","auto"))
        if path=="/api/v4/eda/report" and method=="GET":
            return download(json.dumps({"dataset":s["dataset"],**overview(df)},indent=2,ensure_ascii=False,allow_nan=False).encode(),"application/json","datadoctor_eda.json")
        if path=="/api/v4/assistant" and method=="POST":return answer(df,s,body.get("question"),body.get("column") or None)
        raise ValueError("Operation unavailable.")
