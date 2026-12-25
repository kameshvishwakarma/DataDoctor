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
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt TEXT NOT NULL, digest TEXT NOT NULL, created TEXT NOT NULL)")
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_projects (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES dd_users(id) ON DELETE CASCADE, name TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL)")
            self.sql(con,"CREATE TABLE IF NOT EXISTS dd_history (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES dd_users(id) ON DELETE CASCADE, payload TEXT NOT NULL, created TEXT NOT NULL)")
            self.sql(con,"CREATE INDEX IF NOT EXISTS dd_project_user ON dd_projects(user_id)")
            self.sql(con,"CREATE INDEX IF NOT EXISTS dd_history_user ON dd_history(user_id,created)")
    @contextmanager
    def connect(self):
        if self.dsn:
            import psycopg
            # Do not allow plaintext network database connections.
            with psycopg.connect(self.dsn,connect_timeout=5,sslmode="verify-full",options="-c statement_timeout=5000") as con:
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
        return {"id":ident,"username":name}
    def login(self,username,password):
        name=self.username(username);password=self.password(password);self.rate(name)
        with self.connect() as con:
            row=self.sql(con,"SELECT id,salt,digest FROM dd_users WHERE username=?",(name,)).fetchone()
        computed=self.digest(password,bytes.fromhex(row[1]) if row else self.dummy_salt)
        expected=bytes.fromhex(row[2]) if row else b"\x00"*32
        if not hmac.compare_digest(computed,expected) or row is None:
            raise ValueError("Incorrect username or password.")
        return {"id":row[0],"username":name}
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

@lru_cache(maxsize=1)
def default_store():
    return AccountStore(path=os.environ.get("DATADOCTOR_DB_PATH"),dsn=os.environ.get("DATADOCTOR_DATABASE_URL"))
