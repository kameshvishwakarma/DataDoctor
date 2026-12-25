"""File ingestion for local tabular datasets; uploaded SQLite is queried read-only."""
from pathlib import Path
import io,sqlite3,tempfile,json
import pandas as pd
from .engine import clean_input
MAX_BYTES=25*1024*1024

def load_bytes(name,data,table=None):
    if not data or len(data)>MAX_BYTES: raise ValueError("File is empty or exceeds 25 MB.")
    ext=Path(name).suffix.lower()
    f=io.BytesIO(data)
    if ext==".csv":
        df=pd.read_csv(f,encoding="utf-8-sig",nrows=150001)
    elif ext==".xlsx":
        df=pd.read_excel(f,engine="openpyxl",nrows=150001)
    elif ext==".json":
        raw=json.loads(data)
        if not isinstance(raw,list) or any(not isinstance(x,dict) for x in raw): raise ValueError("JSON must contain an array of objects.")
        df=pd.DataFrame(raw)
    elif ext in {".sqlite",".sqlite3",".db"}:
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"upload.sqlite";p.write_bytes(data)
            with sqlite3.connect(p.as_uri()+"?mode=ro",uri=True) as con:
                tables=[x[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
                if not tables: raise ValueError("SQLite database contains no user tables.")
                if table is None or not table.strip():
                    if len(tables)>1: raise ValueError("Specify a SQLite table: "+", ".join(tables[:20]))
                    table=tables[0]
                if table not in tables: raise ValueError("Unknown table in SQLite upload.")
                quoted='"'+table.replace('"','""')+'"'
                df=pd.read_sql_query(f"SELECT * FROM {quoted} LIMIT 150001",con)
    else: raise ValueError("Supported file formats: CSV, XLSX, JSON, SQLite.")
    # Reject nested JSON cells before pandas operations.
    if any(df[c].map(lambda x:isinstance(x,(dict,list))).any() for c in df.select_dtypes(include="object").columns):
        raise ValueError("Only scalar tabular cells are supported.")
    return clean_input(df)
