"""SQLite aggregate history, including backward-compatible schema migration."""
import sqlite3,json,os
from pathlib import Path
DB=Path(os.environ.get("DATADOCTOR_DB",Path(__file__).resolve().parents[1]/"data"/"history.sqlite3"))
def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=10);c.row_factory=sqlite3.Row
    c.execute("BEGIN IMMEDIATE")
    c.execute("""CREATE TABLE IF NOT EXISTS scans (id TEXT PRIMARY KEY, created_at TEXT NOT NULL, dataset TEXT NOT NULL, rows INTEGER NOT NULL, cols INTEGER NOT NULL, health REAL NOT NULL, coverage INTEGER NOT NULL, affected INTEGER NOT NULL, drift INTEGER NOT NULL, anomaly INTEGER NOT NULL, alerts TEXT NOT NULL, drift_available INTEGER)""")
    if "drift_available" not in [r["name"] for r in c.execute("PRAGMA table_info(scans)")]:
        c.execute("ALTER TABLE scans ADD COLUMN drift_available INTEGER")
    c.commit()
    return c

def save(scan):
    with connect() as c:
        c.execute("INSERT INTO scans (id,created_at,dataset,rows,cols,health,coverage,affected,drift,anomaly,alerts,drift_available) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",(scan["id"],scan["created_at"],scan["dataset"],scan["rows"],scan["cols"],scan["quality"]["score"],scan["quality"]["coverage"],scan["quality"]["affected_rows"],scan["drift"]["count"],scan["anomalies"]["count"],json.dumps([{"severity":x["severity"],"message":x["message"]} for x in scan["alerts"]]),int(scan["drift"]["available"])))
def history():
    with connect() as c:return [dict(r) for r in c.execute("SELECT * FROM scans ORDER BY created_at DESC LIMIT 100").fetchall()]
def clear():
    with connect() as c:c.execute("DELETE FROM scans")
