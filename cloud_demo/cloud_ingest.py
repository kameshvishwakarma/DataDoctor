"""Bounded, in-memory parsers for public uploads; do not use for confidential data."""
import csv
import io
import json
import math
import re
import sqlite3
import time
import zipfile
from pathlib import Path
import pandas as pd
import numpy as np
from datadoctor.engine import clean_input

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 100_000
MAX_COLS = 100
MAX_CELLS = 2_000_000
MAX_FRAME_BYTES = 48 * 1024 * 1024
MAX_TEXT = 2048
MAX_HEADER = 128
MAX_ZIP_EXPANDED = 40 * 1024 * 1024
EXTENSIONS = {".csv", ".xlsx", ".json", ".sqlite", ".sqlite3", ".db", ".parquet"}

def file_name(name):
    if not isinstance(name,str) or not name.strip() or len(name)>200:
        raise ValueError("Choose a file with a name of at most 200 characters.")
    name = name.replace("\\","/").rsplit("/",1)[-1]
    if Path(name).suffix.lower() not in EXTENSIONS or any(ord(c)<32 for c in name):
        raise ValueError("Supported formats: CSV, XLSX, JSON, SQLite and Parquet.")
    return name

def dimensions(rows, cols):
    if not 1<=cols<=MAX_COLS:
        raise ValueError(f"Limit: 1–{MAX_COLS} columns per dataset.")
    if rows>MAX_ROWS or rows*cols>MAX_CELLS:
        raise ValueError(f"Limit: {MAX_ROWS:,} rows and {MAX_CELLS:,} total cells per dataset. Reduce the number of rows or columns.")

def headers(values):
    out=[str(v).strip() if v is not None else "" for v in values]
    dimensions(0,len(out))
    if any(not c or len(c)>MAX_HEADER or any(ord(ch)<32 for ch in c) for c in out) or len(set(out))!=len(out):
        raise ValueError("Column names must be unique, non-empty, and at most 128 characters without control characters.")
    return out

def check_scalar(v):
    if isinstance(v,(dict,list,tuple,bytes,bytearray,memoryview)):
        raise ValueError("Only scalar tabular cells are supported; binary and nested values are not supported.")
    if isinstance(v,str) and len(v)>MAX_TEXT:
        raise ValueError(f"A text cell exceeds the {MAX_TEXT:,}-character cloud limit.")
    if isinstance(v,(int,float)) and not isinstance(v,bool) and abs(v)>1e100:
        raise ValueError("A numeric value exceeds the supported magnitude.")

def load_csv(data):
    # Strict structural preflight avoids silent truncation and duplicate header mangling.
    text=data.decode("utf-8-sig")
    if "\x00" in text: raise ValueError("CSV must be UTF-8 text without NUL bytes.")
    reader=csv.reader(io.StringIO(text,newline=""),strict=True)
    cols=None
    count=0
    for row in reader:
        if not row or (len(row)==1 and not row[0].strip()): continue
        if cols is None:
            cols=headers(row)
            continue
        if len(row)!=len(cols):
            raise ValueError("CSV rows must have the same number of fields as the header.")
        count+=1
        dimensions(count,len(cols))
        for v in row: check_scalar(v)
    if cols is None or not count: raise ValueError("CSV must contain a header and data rows.")
    df=pd.read_csv(io.BytesIO(data),encoding="utf-8-sig",nrows=MAX_ROWS+1)
    if len(df)!=count or len(df.columns)!=len(cols):
        raise ValueError("CSV structure could not be read consistently.")
    df.columns=cols
    return df

def load_excel(data):
    from openpyxl import load_workbook
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members=z.infolist()
        if len(members)>300 or sum(x.file_size for x in members)>MAX_ZIP_EXPANDED:
            raise ValueError("Expanded Excel workbook is too large. Save the required sheet as CSV.")
        if any(x.flag_bits & 1 for x in members):
            raise ValueError("Encrypted workbooks are not supported.")
        if any("vbaproject" in x.filename.lower() for x in members):
            raise ValueError("Macro-enabled workbooks are not accepted.")
    workbook=load_workbook(io.BytesIO(data),read_only=True,data_only=True,keep_links=False)
    try:
        sheet=workbook.worksheets[0]
        if sheet.max_column is None or sheet.max_row is None:
            raise ValueError("Excel sheet dimensions are unavailable. Save the sheet as CSV.")
        dimensions(max(0,sheet.max_row-1),sheet.max_column)
        # Read actual rows and detect any understated dimensions rather than truncating.
        sheet.reset_dimensions()
        iterator=sheet.iter_rows(values_only=True)
        first=next(iterator,None)
        if not first: raise ValueError("Excel sheet is empty.")
        cols=headers(first)
        values=[]
        for physical_row,row in enumerate(iterator,start=1):
            dimensions(physical_row,len(cols))
            if len(row)>len(cols):
                if any(v is not None for v in row[len(cols):]):
                    raise ValueError("A data row has values outside the header.")
                row=row[:len(cols)]
            if len(row)<len(cols): row=tuple(row)+(None,)*(len(cols)-len(row))
            if all(v is None for v in row): continue
            dimensions(len(values)+1,len(cols))
            for v in row: check_scalar(v)
            values.append(row)
        return pd.DataFrame(values,columns=cols)
    finally:
        workbook.close()

def load_json(data):
    raw=json.loads(data.decode("utf-8-sig"))
    if not isinstance(raw,list) or not raw or len(raw)>MAX_ROWS or any(not isinstance(r,dict) for r in raw):
        raise ValueError("JSON must be a non-empty array of up to 100,000 flat objects.")
    columns={}
    for r in raw:
        for k in r:
            columns[k]=None
            if len(columns)>MAX_COLS: raise ValueError("Limit: 100 columns per dataset.")
    cols=headers(list(columns))
    dimensions(len(raw),len(cols))
    for r in raw:
        for v in r.values(): check_scalar(v)
    df=pd.DataFrame(raw,columns=list(columns))
    df.columns=cols
    return df

def load_sqlite(data,table):
    if not data.startswith(b"SQLite format 3\x00"):
        raise ValueError("Invalid SQLite database.")
    con=sqlite3.connect(":memory:")
    try:
        con.deserialize(data)
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        cutoff=time.monotonic()+10
        con.set_progress_handler(lambda: int(time.monotonic()>cutoff),1000)
        tables=[r[1] for r in con.execute("PRAGMA table_list") if r[0]=="main" and r[2]=="table" and not r[1].startswith("sqlite_")]
        if not tables: raise ValueError("No supported ordinary table found in SQLite database.")
        if not table:
            if len(tables)!=1: raise ValueError("Multiple tables; specify a table in Advanced configuration: "+", ".join(str(t)[:60] for t in tables[:12]))
            table=tables[0]
        if table not in tables: raise ValueError("SQLite table not found.")
        quoted='"'+table.replace('"','""')+'"'
        # No SQL supplied by the browser; only the exact enumerated table is selected.
        cur=con.execute(f"SELECT * FROM {quoted} LIMIT {MAX_ROWS+1}")
        cols=headers([d[0] for d in cur.description])
        values=[]
        while True:
            rows=cur.fetchmany(512)
            if not rows: break
            dimensions(len(values)+len(rows),len(cols))
            for row in rows:
                for v in row: check_scalar(v)
            values.extend(rows)
        return pd.DataFrame(values,columns=cols)
    finally:
        con.close()

def load_parquet(data):
    import pyarrow as pa
    import pyarrow.parquet as pq
    # Require a bounded footer and simple scalar schema, never deserialize Python objects.
    if len(data)<12 or data[:4]!=b"PAR1" or data[-4:]!=b"PAR1":
        raise ValueError("Invalid Parquet file.")
    footer=int.from_bytes(data[-8:-4],"little")
    if not 0<footer<=min(len(data)-12,1024*1024):raise ValueError("Parquet metadata exceeds the cloud limit.")
    try:
        f=pq.ParquetFile(io.BytesIO(data),thrift_string_size_limit=1024*1024,thrift_container_size_limit=100000)
        m=f.metadata
        dimensions(m.num_rows,m.num_columns)
        if m.num_row_groups>1000:raise ValueError("Too many Parquet row groups.")
        schema=f.schema_arrow
        cols=headers(schema.names)
        if len(cols)!=m.num_columns:raise ValueError("Nested Parquet columns are unsupported.")
        allowed=lambda t: pa.types.is_string(t) or pa.types.is_large_string(t) or pa.types.is_integer(t) or pa.types.is_floating(t) or pa.types.is_boolean(t) or pa.types.is_date(t) or pa.types.is_timestamp(t)
        if any(not allowed(field.type) for field in schema):raise ValueError("Only flat scalar Parquet types are supported.")
        if sum(m.row_group(i).total_byte_size for i in range(m.num_row_groups))>MAX_FRAME_BYTES:
            raise ValueError("Expanded Parquet data exceeds 48 MiB.")
        frames=[];size=count=0
        for batch in f.iter_batches(batch_size=512,use_threads=False):
            count+=batch.num_rows;dimensions(count,len(cols))
            for column in batch.columns:
                for v in column.to_pylist():check_scalar(v)
            frame=batch.to_pandas(ignore_metadata=True)
            frame.columns=cols
            size+=int(frame.memory_usage(index=True,deep=True).sum())
            if size>MAX_FRAME_BYTES:raise ValueError("Decoded Parquet data exceeds 48 MiB.")
            frames.append(frame)
        if not frames or count!=m.num_rows:raise ValueError("Parquet contains no rows or inconsistent metadata.")
        return pd.concat(frames,ignore_index=True)
    except (pa.ArrowException,OSError,TypeError,OverflowError) as exc:
        raise ValueError("Could not read Parquet; use a flat unencrypted file.") from exc

def parse_upload(name,data,table=""):
    name=file_name(name)
    if not isinstance(data,(bytes,bytearray)) or not 0<len(data)<=MAX_BYTES:
        raise ValueError("Upload must be non-empty and at most 10 MiB.")
    ext=Path(name).suffix.lower()
    try:
        if ext==".csv": df=load_csv(data)
        elif ext==".xlsx": df=load_excel(data)
        elif ext==".json": df=load_json(data)
        elif ext==".parquet": df=load_parquet(data)
        else: df=load_sqlite(data,table)
    except ValueError:
        raise
    except (csv.Error,UnicodeError,sqlite3.Error,zipfile.BadZipFile,OverflowError,TypeError,KeyError,RecursionError) as exc:
        raise ValueError("Could not parse the file. Check its format and structure.") from exc
    dimensions(len(df),len(df.columns))
    if not len(df): raise ValueError("The dataset must have at least one row.")
    if int(df.memory_usage(index=True,deep=True).sum())>MAX_FRAME_BYTES:
        raise ValueError("Data exceeds the in-memory budget (48 MiB). Reduce rows or long text.")
    for c in df.select_dtypes(include=["number"]).columns:
        n=pd.to_numeric(df[c],errors="coerce")
        if (n.abs()>1e100).any():
            raise ValueError("A numeric value exceeds the supported magnitude.")
    # Reject numerically interpretable text with extreme exponents before statistical inference.
    for c in df.select_dtypes(include=["object","string"]).columns:
        n=pd.to_numeric(df[c],errors="coerce")
        if (n.abs()>1e100).any(): raise ValueError("A numeric value exceeds the supported magnitude.")
    return clean_input(df)
