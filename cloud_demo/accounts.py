"""Optional account database; credentials are salted scrypt hashes, never raw.
Default cloud SQLite is ephemeral. Set DATADOCTOR_DB_PATH on persistent storage
or DATADOCTOR_DATABASE_URL for a managed PostgreSQL database with TLS.
"""
from contextlib import contextmanager
from collections import deque
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import tempfile
import time
import uuid
from pathlib import Path
from threading import Lock, BoundedSemaphore
from functools import lru_cache

KDF_LOCK=BoundedSemaphore(1)

class AccountStore:
    def __init__(self,path=None,dsn=None):
        self.dsn=dsn
        self.ca_path=None
        pem=os.environ.get("DATADOCTOR_DB_CA_PEM")
        if dsn and pem:
            if len(pem)>65536 or "-----BEGIN CERTIFICATE-----" not in pem:raise ValueError("Invalid PostgreSQL CA certificate.")
            self.ca_path=Path(tempfile.mkdtemp(prefix="dd-db-ca-"))/"ca.pem"
            fd=os.open(self.ca_path,os.O_CREAT|os.O_WRONLY|os.O_EXCL,0o600)
            with os.fdopen(fd,"w",encoding="utf8") as handle:handle.write(pem)
        self.ephemeral=not dsn and path is None
        self.path=Path(path) if path else Path(tempfile.mkdtemp(prefix="dd-accounts-"))/"accounts.sqlite3"
        self.lock=Lock()
        self.attempts={}
        self.global_attempts=deque()
        self.dummy_salt=secrets.token_bytes(16)
        if not dsn:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            fd=os.open(self.path,os.O_CREAT|os.O_WRONLY,0o600);os.close(fd)
        with self.connect() as con:
            if self.dsn:
                # Managed deployments normally pre-create the isolated schema with
                # its restricted runtime role as owner. Avoid requiring CREATE on
                # the database for that role when the schema already exists.
                exists=self.sql(con,"SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname=?",("datadoctor_private",)).fetchone()
                if not exists:self.sql(con,"CREATE SCHEMA IF NOT EXISTS datadoctor_private")
                self.sql(con,"REVOKE ALL ON SCHEMA datadoctor_private FROM PUBLIC")
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt TEXT NOT NULL, digest TEXT NOT NULL, created TEXT NOT NULL)")
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_projects (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES dd_users(id) ON DELETE CASCADE, name TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL)")
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_history (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES dd_users(id) ON DELETE CASCADE, payload TEXT NOT NULL, created TEXT NOT NULL)")
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_recovery (user_id TEXT PRIMARY KEY REFERENCES dd_users(id) ON DELETE CASCADE, code_hash TEXT NOT NULL)")
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_monitor (user_id TEXT PRIMARY KEY REFERENCES dd_users(id) ON DELETE CASCADE, config TEXT NOT NULL)")
            self.sql(con,"CREATE INDEX IF NOT EXISTS dd_project_user ON dd_projects(user_id)")
            self.sql(con,"CREATE INDEX IF NOT EXISTS dd_history_user ON dd_history(user_id,created)")
    @contextmanager
    def connect(self):
        if self.dsn:
            import psycopg
            # Do not allow plaintext network database connections.
            tls={"sslmode":"verify-full"}
            if self.ca_path:tls["sslrootcert"]=str(self.ca_path)
            with psycopg.connect(self.dsn,connect_timeout=5,**tls) as con:
                # Never create credential tables in a provider's exposed public schema.
                con.execute("SET LOCAL statement_timeout = '5s'")
                con.execute("SET LOCAL search_path TO datadoctor_private, pg_catalog")
                yield con
        else:
            con=sqlite3.connect(self.path,timeout=5)
            try:
                con.execute("PRAGMA foreign_keys=ON")
                with con: yield con
            finally: con.close()
    def sql(self,con,statement,params=()):
        return con.execute(statement.replace("?","%s") if self.dsn else statement,params)
    @staticmethod
    def stamp():
        from datetime import datetime,timezone
        return datetime.now(timezone.utc).isoformat()
    @staticmethod
    def username(value):
        if not isinstance(value,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{4,32}",value):
            raise ValueError("Use 4–32 letters, digits, dots, dashes or underscores for a username.")
        return value.lower()
    @staticmethod
    def password(value):
        if not isinstance(value,str) or not 12<=len(value)<=128 or len(value.encode("utf8"))>512:
            raise ValueError("Use a unique password of 12–128 characters.")
        return value
    @staticmethod
    def digest(password,salt):
        if not KDF_LOCK.acquire(timeout=3): raise ValueError("Account service is busy. Try again shortly.")
        try:return hashlib.scrypt(password.encode("utf8"),salt=salt,n=2**14,r=8,p=1,dklen=32)
        finally:KDF_LOCK.release()
    def rate(self,name):
        now=time.monotonic()
        with self.lock:
            while self.global_attempts and now-self.global_attempts[0]>60: self.global_attempts.popleft()
            # Remove old username buckets to bound memory.
            self.attempts={k:v for k,v in self.attempts.items() if v and now-v[-1]<300}
            if len(self.global_attempts)>=60: raise ValueError("Account service is busy. Wait one minute.")
            q=self.attempts.setdefault(name,deque())
            while q and now-q[0]>300: q.popleft()
            if len(q)>=8: raise ValueError("Too many account attempts. Try again in five minutes.")
            q.append(now);self.global_attempts.append(now)
    def register(self,username,password):
        name=self.username(username);password=self.password(password)
        self.rate(name)
        ident=uuid.uuid4().hex;salt=secrets.token_bytes(16);digest=self.digest(password,salt)
        with self.lock,self.connect() as con:
            if self.sql(con,"SELECT count(*) FROM dd_users").fetchone()[0]>=500:
                raise ValueError("Demo account limit reached. Guest mode remains available.")
            if self.sql(con,"SELECT id FROM dd_users WHERE username=?",(name,)).fetchone():
                raise ValueError("Username unavailable.")
            self.sql(con,"INSERT INTO dd_users(id,username,salt,digest,created) VALUES (?,?,?,?,?)",
                     (ident,name,salt.hex(),digest.hex(),self.stamp()))
        return {"id":ident,"username":name,"credential_epoch":digest.hex()}
    def login(self,username,password):
        name=self.username(username);password=self.password(password);self.rate(name)
        with self.connect() as con:
            row=self.sql(con,"SELECT id,salt,digest FROM dd_users WHERE username=?",(name,)).fetchone()
        computed=self.digest(password,bytes.fromhex(row[1]) if row else self.dummy_salt)
        expected=bytes.fromhex(row[2]) if row else b"\x00"*32
        if not hmac.compare_digest(computed,expected) or row is None:
            raise ValueError("Incorrect username or password.")
        return {"id":row[0],"username":name,"credential_epoch":row[2]}
    def valid_session(self, account):
        with self.connect() as con:
            row=self.sql(con,"SELECT digest FROM dd_users WHERE id=?",(account["id"],)).fetchone()
        return bool(row and hmac.compare_digest(row[0],account.get("credential_epoch","")))
    def recovery_code(self, account, password):
        verified=self.login(account["username"],password)
        if verified["id"]!=account["id"] or not self.valid_session(account):
            raise ValueError("Sign in again.")
        code=secrets.token_urlsafe(32)
        digest=hashlib.sha256(code.encode()).hexdigest()
        with self.lock,self.connect() as con:
            self.sql(con,"INSERT INTO dd_recovery(user_id,code_hash) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET code_hash=excluded.code_hash",(account["id"],digest))
        return code
    def reset_password(self, username, code, password):
        name=self.username(username); password=self.password(password);self.rate(name)
        if not isinstance(code,str) or not 40<=len(code)<=64:
            raise ValueError("Invalid username or recovery code.")
        token=hashlib.sha256(code.encode()).hexdigest()
        salt=secrets.token_bytes(16);digest=self.digest(password,salt).hex()
        with self.lock,self.connect() as con:
            row=self.sql(con,"SELECT id FROM dd_users WHERE username=?",(name,)).fetchone()
            if not row: raise ValueError("Invalid username or recovery code.")
            # Atomic consumption; a second concurrent reset cannot reuse the code.
            used=self.sql(con,"DELETE FROM dd_recovery WHERE user_id=? AND code_hash=?",(row[0],token))
            if used.rowcount!=1: raise ValueError("Invalid username or recovery code.")
            self.sql(con,"UPDATE dd_users SET salt=?,digest=? WHERE id=?",(salt.hex(),digest,row[0]))
    def change_password(self, account, old, new):
        new=self.password(new)
        verified=self.login(account["username"],old)
        if verified["id"]!=account["id"] or not self.valid_session(account):
            raise ValueError("Sign in again.")
        salt=secrets.token_bytes(16);digest=self.digest(new,salt).hex()
        with self.lock,self.connect() as con:
            changed=self.sql(con,"UPDATE dd_users SET salt=?,digest=? WHERE id=? AND digest=?",
                (salt.hex(),digest,account["id"],verified["credential_epoch"]))
            if changed.rowcount!=1:raise ValueError("Sign in again.")
            self.sql(con,"DELETE FROM dd_recovery WHERE user_id=?",(account["id"],))
        return {**account,"credential_epoch":digest}
    def monitor_config(self, user_id):
        with self.connect() as con:
            row=self.sql(con,"SELECT config FROM dd_monitor WHERE user_id=?",(user_id,)).fetchone()
        return json.loads(row[0]) if row else None
    def save_monitor_config(self,user_id,config):
        with self.lock,self.connect() as con:
            self.sql(con,"INSERT INTO dd_monitor(user_id,config) VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET config=excluded.config",
                     (user_id,json.dumps(config,allow_nan=False)))
    def save_project(self,user_id,name,payload):
        if not isinstance(name,str) or not 1<=len(name.strip())<=80 or any(ord(c)<32 for c in name):
            raise ValueError("Enter a project name (1–80 characters).")
        serialized=json.dumps(payload,ensure_ascii=False,allow_nan=False)
        if len(serialized.encode("utf8"))>32*1024: raise ValueError("Project recipe is too large.")
        ident=uuid.uuid4().hex;created=self.stamp()
        with self.lock,self.connect() as con:
            if self.sql(con,"SELECT count(*) FROM dd_projects WHERE user_id=?",(user_id,)).fetchone()[0]>=30:
                raise ValueError("At most 30 projects per account. Delete an old project first.")
            self.sql(con,"INSERT INTO dd_projects(id,user_id,name,payload,created) VALUES (?,?,?,?,?)",
                     (ident,user_id,name.strip(),serialized,created))
        return ident
    def projects(self,user_id):
        with self.connect() as con:
            rows=self.sql(con,"SELECT id,name,payload,created FROM dd_projects WHERE user_id=? ORDER BY created DESC LIMIT 30",(user_id,)).fetchall()
        return [{"id":r[0],"name":r[1],"summary":json.loads(r[2])["summary"],"steps":len(json.loads(r[2])["recipe"]),"created":r[3]} for r in rows]
    def project(self,user_id,ident):
        with self.connect() as con:
            r=self.sql(con,"SELECT payload FROM dd_projects WHERE id=? AND user_id=?",(ident,user_id)).fetchone()
        if not r: raise ValueError("Project unavailable.")
        return json.loads(r[0])
    def delete_project(self,user_id,ident):
        with self.connect() as con:
            self.sql(con,"DELETE FROM dd_projects WHERE id=? AND user_id=?",(ident,user_id))
    def add_history(self,user_id,summary):
        blob=json.dumps(summary,ensure_ascii=False,allow_nan=False)
        with self.lock,self.connect() as con:
            self.sql(con,"INSERT INTO dd_history(id,user_id,payload,created) VALUES (?,?,?,?)",
                     (uuid.uuid4().hex,user_id,blob,self.stamp()))
            self.sql(con,"DELETE FROM dd_history WHERE user_id=? AND id NOT IN (SELECT id FROM dd_history WHERE user_id=? ORDER BY created DESC LIMIT 100)",(user_id,user_id))
    def history(self,user_id):
        with self.connect() as con:
            rows=self.sql(con,"SELECT payload FROM dd_history WHERE user_id=? ORDER BY created DESC LIMIT 100",(user_id,)).fetchall()
        return [json.loads(r[0]) for r in rows]
    def clear_history(self,user_id):
        with self.connect() as con:self.sql(con,"DELETE FROM dd_history WHERE user_id=?",(user_id,))
    def delete_account(self,user_id):
        with self.connect() as con:self.sql(con,"DELETE FROM dd_users WHERE id=?",(user_id,))
    def status(self):
        return {"storage":"PostgreSQL (configured)" if self.dsn else "SQLite (deployment-lifetime)" if self.ephemeral else "SQLite (configured path)",
                "ephemeral":self.ephemeral}

# Record a bounded, credential-free diagnostic for managed deployments.
_db_log_lock=Lock()
_db_log_time=-60.0

def _log_db_failure(exc):
    global _db_log_time
    import logging
    with _db_log_lock:
        now=time.monotonic()
        if now-_db_log_time<60:return
        _db_log_time=now
    message=str(exc).lower()
    checks=(
        ("root certificate file","TLS root CA unavailable"),
        ("certificate verify failed","TLS certificate verification failed"),
        ("does not match host name","TLS hostname verification failed"),
        ("certificate","TLS certificate error"),
        ("tenant or user not found","Pooler tenant or user not found"),
        ("password authentication failed","Database authentication rejected"),
        ("authentication","Database authentication error"),
        ("permission denied","Database permission error"),
        ("timeout","Database connection timeout"),
        ("could not translate host name","Database DNS resolution failed"),
        ("connection refused","Database connection refused"),
        ("network is unreachable","Database network unreachable"),
        ("server closed the connection","Database connection closed"),
        ("invalid connection","Invalid database connection configuration"),
    )
    category=next((label for pattern,label in checks if pattern in message),"Other database initialization error")
    code=getattr(exc,"sqlstate",None)
    logging.warning("DataDoctor account storage unavailable: %s; SQLSTATE=%s",category,code if isinstance(code,str) and re.fullmatch(r"[0-9A-Z]{5}",code) else "none")

@lru_cache(maxsize=1)
def default_store():
    try:
        return AccountStore(path=os.environ.get("DATADOCTOR_DB_PATH"),dsn=os.environ.get("DATADOCTOR_DATABASE_URL"))
    except Exception as exc:
        _log_db_failure(exc)
        raise
