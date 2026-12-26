"""DataDoctor v3 cloud features, layered on the tested classic API."""
from urllib.parse import urlsplit, parse_qs
import json
import time
import re
import logging
from classic_backend import Workspace, WORK_LOCK, CHUNK_BYTES, download, repaired_csv
from cloud_ingest import file_name
from studio import Studio, execute, recommendations
from large_csv import MAX_LARGE_BYTES, cloud_clean
from accounts import default_store

class AdvancedWorkspace(Workspace):
    def __init__(self,store=None):
        super().__init__()
        self.studio=None
        self.large=None
        self.upload_mode=None
        self.user=None
        self._store=store
        self.db_warning=False

    @property
    def store(self):
        if self._store is None:self._store=default_store()
        return self._store

    def clear(self):
        super().clear()
        self.studio=None;self.large=None;self.upload_mode=None

    def save(self,df,ref,*args,**kwargs):
        result=super().save(df.reset_index(drop=True),ref,*args,**kwargs)
        self.studio=Studio(result["id"])
        self.large=None
        if self.user:
            try:
                if self.store.valid_session(self.user):self.store.add_history(self.user["id"],dict(self.history[0]))
                else:self.user=None
            except Exception:
                self.db_warning=True
                logging.warning("Account history write failed")
        return result

    def upload_start(self,body):
        result=super().upload_start(body)
        self.studio=None;self.large=None;self.upload_mode="normal"
        return result

    def upload_chunk(self,body):
        result=super().upload_chunk(body)
        self.upload_started=time.monotonic() # expiry measures idle time between chunks
        return result

    def upload_scan(self,body):
        if self.upload_mode!="normal": raise ValueError("Start a normal dataset upload first.")
        self.upload_mode=None
        return super().upload_scan(body)

    def active(self):
        if not self.cache: raise ValueError("Run a normal dataset scan first.")
        s,df,ref,repaired=next(iter(self.cache.values()))
        if self.studio is None or self.studio.scan_id!=s["id"]:
            self.studio=Studio(s["id"])
        return s,df

    def account(self):
        try:
            if self.user and not self.store.valid_session(self.user):
                self.clear();self.user=None
            storage=self.store.status()
        except Exception:storage={"storage":"Account database unavailable; guest mode still works","ephemeral":True}
        return {"username":self.user["username"] if self.user else None,
                "storage":storage["storage"],"ephemeral":storage["ephemeral"],"history_warning":self.db_warning}
    def user_id(self):
        if not self.user: raise ValueError("Sign in to your workspace first.")
        if not self.store.valid_session(self.user):
            self.clear();self.user=None
            raise ValueError("Your account credentials changed. Sign in again.")
        return self.user["id"]

    def dispatch(self,method,url,body=None):
        if not isinstance(url,str) or not isinstance(method,str) or len(url)>240: raise ValueError("Invalid request.")
        # Inactive accounts expire along with data; database summaries remain.
        if time.monotonic()-self.last_active>900:
            self.user=None; self.db_warning=False
        path=urlsplit(url).path
        extended=path.startswith(("/api/studio","/api/large","/api/recommendations","/api/workspace"))
        if not extended:return super().dispatch(method,url,body)
        # same lock as classic operations; login KDF has its own bounded database service
        heavy=path.startswith(("/api/studio","/api/recommendations")) or path in {"/api/large/run","/api/large/csv","/api/workspace/project/restore","/api/workspace/project/save"}
        if heavy:
            if not WORK_LOCK.acquire(blocking=False): raise ValueError("Cloud engine is busy. Try again shortly.")
            try:return super().dispatch(method,url,body)
            finally:WORK_LOCK.release()
        return super().dispatch(method,url,body)

    def _dispatch(self,method,url,body=None):
        parsed=urlsplit(url);path=parsed.path
        if not path.startswith(("/api/studio","/api/large","/api/recommendations","/api/workspace")):
            return super()._dispatch(method,url,body)
        if parsed.scheme or parsed.netloc or method not in {"GET","POST","DELETE"}:
            raise ValueError("Invalid request.")
        if len(json.dumps(body,allow_nan=False).encode("utf8"))>24000:raise ValueError("Request too large.")
        if path.startswith("/api/studio") or path=="/api/recommendations":
            s,df=self.active()
            query=parse_qs(parsed.query)
            row=int(query.get("row",[0])[0]);col=int(query.get("col",[0])[0])
            if path=="/api/studio" and method=="GET":return self.studio.state(df,row,col)
            if path=="/api/studio/apply" and method=="POST":
                self.studio.apply(df,body);return self.studio.state(df,row,col)
            if path=="/api/studio/move" and method=="POST":
                if body.get("action") not in {"undo","redo","reset"}:raise ValueError("Invalid recipe action.")
                self.studio.move(df,body["action"]);return self.studio.state(df,row,col)
            if path=="/api/studio/csv" and method=="GET":
                out,_,_=execute(df,self.studio.steps)
                return download(repaired_csv(out),"text/csv","datadoctor_studio.csv")
            if path=="/api/studio/audit" and method=="GET":
                out,_,audit=execute(df,self.studio.steps)
                return download(json.dumps({"steps":self.studio.steps,"audit":audit},indent=2,allow_nan=False).encode(),"application/json","datadoctor_recipe.json")
            if path=="/api/recommendations" and method=="GET":
                return {"items":recommendations(df,s["quality"]["issues"])}
        if path=="/api/large/start" and method=="POST":
            if body.get("consent") is not True:raise ValueError("Confirm non-confidential data processing.")
            meta=body.get("files",{});entry=meta.get("current",{})
            if set(meta)!={"current"} or type(entry.get("size")) is not int or not 0<entry["size"]<=MAX_LARGE_BYTES:
                raise ValueError("Select one CSV file up to 25 MiB.")
            name=file_name(entry.get("name"))
            if not name.lower().endswith(".csv"):raise ValueError("Large streaming mode accepts CSV only.")
            self.cache.clear();self.studio=None;self.large=None
            self.pending_upload={"current":{"name":name,"size":entry["size"],"bytes":bytearray()}}
            self.upload_mode="large";self.upload_started=time.monotonic()
            return {"status":"ready"}
        if path=="/api/large/run" and method=="POST":
            if self.upload_mode!="large" or not self.pending_upload:raise ValueError("Start a large CSV upload first.")
            pending=self.pending_upload["current"];self.pending_upload=None;self.upload_mode=None
            if len(pending["bytes"])!=pending["size"]:raise ValueError("Upload incomplete.")
            try:report,content=cloud_clean(pending["bytes"],body)
            finally:pending["bytes"].clear()
            report["dataset"]=pending["name"]
            self.large=(report,content)
            return report
        if path=="/api/large" and method=="GET":return self.large[0] if self.large else None
        if path=="/api/large/csv" and method=="GET" and self.large:
            return download(self.large[1],"text/csv","datadoctor_large_cleaned.csv")
        if path=="/api/large" and method=="DELETE":
            self.large=None;self.pending_upload=None;self.upload_mode=None;return {"status":"cleared"}
        if path=="/api/workspace/status" and method=="GET": return self.account()
        if path in {"/api/workspace/register","/api/workspace/login"} and method=="POST":
            if self.user:raise ValueError("Sign out before switching accounts.")
            if body.get("consent") is not True:raise ValueError("Confirm account storage and non-confidential use.")
            action=self.store.register if path.endswith("/register") else self.store.login
            # Credentials are never included in a response.
            account=action(body.get("username"),body.get("password"))
            self.clear();self.user=account;self.db_warning=False
            return self.account()
        if path=="/api/workspace/logout" and method=="POST":
            self.clear();self.user=None;self.db_warning=False;return self.account()
        if path=="/api/workspace/projects" and method=="GET":return self.store.projects(self.user_id())
        if path=="/api/workspace/project/save" and method=="POST":
            ident=self.user_id();s,df=self.active()
            summary={"dataset":s["dataset"],"rows":s["rows"],"columns":s["cols"],"health":s["quality"]["score"]}
            if body.get("consent") is not True:raise ValueError("Confirm saving your recipe and summary, without raw rows.")
            self.store.save_project(ident,body.get("name"),{"summary":summary,"recipe":self.studio.steps})
            return self.store.projects(ident)
        if path=="/api/workspace/project/restore" and method=="POST":
            ident=self.user_id();_,df=self.active()
            payload=self.store.project(ident,body.get("id"))
            self.studio.load(df,payload["recipe"])
            return self.studio.state(df)
        if path=="/api/workspace/project" and method=="DELETE":
            ident=self.user_id();self.store.delete_project(ident,body.get("id"));return self.store.projects(ident)
        if path=="/api/workspace/history" and method=="GET":return self.store.history(self.user_id())
        if path=="/api/workspace/history" and method=="DELETE":
            self.store.clear_history(self.user_id());return []
        if path=="/api/workspace/account" and method=="DELETE":
            ident=self.user_id()
            self.store.login(self.user["username"],body.get("password"))
            self.store.delete_account(ident);self.clear();self.user=None;return self.account()
        raise ValueError("Operation unavailable.")
