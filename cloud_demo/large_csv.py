"""Streaming large CSV cleaner; never builds a full DataFrame.

The cloud adapter retains bounded input/output bytes in session memory; the local
CLI streams from disk directly. Deduplication retains SHA-256 row digests, not
raw row values. A cryptographic collision is theoretically possible.
"""
import csv
import io
import hashlib
import math
import time
import argparse
import json
from pathlib import Path

MAX_LARGE_BYTES=25*1024*1024
MAX_LARGE_ROWS=1_000_000
MAX_LARGE_CELLS=10_000_000
MAX_COLS=100
MAX_TEXT=2048
MISSING={"","null","none","nan","n/a","na"}

def option_config(raw):
    options={}
    if not isinstance(raw,dict): raise ValueError("Invalid large CSV options.")
    for k in ("trim","deduplicate","drop_missing","fill_missing"):
        if k in raw and type(raw[k]) is not bool: raise ValueError("Invalid option "+k)
        options[k]=raw.get(k,False)
    value=raw.get("fill_value","")
    if not isinstance(value,str) or len(value)>128: raise ValueError("Fill text must be at most 128 characters.")
    if options["drop_missing"] and options["fill_missing"]: raise ValueError("Choose drop or fill missing rows, not both.")
    if options["fill_missing"] and value.strip().lower() in MISSING: raise ValueError("Enter a non-missing fill value.")
    options["fill_value"]=value
    return options

def process(source, sink, options, *, input_limit=None, output_limit=None, row_limit=MAX_LARGE_ROWS, cell_limit=MAX_LARGE_CELLS, disk_index=None):
    """Read/write incrementally; source is UTF-8 text, sink is binary."""
    cfg=option_config(options)
    started=time.perf_counter()
    reader=csv.reader(source,strict=True)
    writer_row=io.StringIO(newline="")
    writer=csv.writer(writer_row,lineterminator="\n")
    written=0
    def write(row):
        nonlocal written
        writer_row.seek(0);writer_row.truncate(0)
        writer.writerow(row)
        chunk=writer_row.getvalue().encode("utf-8")
        if output_limit is not None and written+len(chunk)>output_limit:
            raise ValueError("Cleaned CSV exceeds 25 MiB. Reduce file size or use the local CLI.")
        sink.write(chunk);written+=len(chunk)
    try:
        cols=next(reader,None)
        if cols is None: raise ValueError("CSV is empty.")
        cols=[c.strip() for c in cols]
        if not 1<=len(cols)<=MAX_COLS or any(not c or len(c)>128 or any(ord(x)<32 for x in c) for c in cols) or len(set(cols))!=len(cols):
            raise ValueError("Use 1–100 unique, non-empty column headers.")
        write(cols)
        n=out=trimmed=filled=dropped=duplicates=0
        m0=[0]*len(cols);m1=[0]*len(cols)
        seen=set() if cfg["deduplicate"] and disk_index is None else None
        for row in reader:
            # A blank physical line is not a record; a quoted empty cell is.
            if not row: continue
            n+=1
            if n>row_limit or n*len(cols)>cell_limit: raise ValueError(f"Large CSV limit: {row_limit:,} rows and {cell_limit:,} cells.")
            if len(row)!=len(cols): raise ValueError(f"CSV row {n:,} has a different number of fields than its header.")
            if any(len(v)>MAX_TEXT or "\x00" in v for v in row): raise ValueError("Text cell exceeds 2,048 characters or contains NUL.")
            miss=[v.strip().lower() in MISSING for v in row]
            for j,m in enumerate(miss): m0[j]+=m
            if cfg["trim"]:
                trimmed+=sum(v!=v.strip() for v in row); row=[v.strip() for v in row]
            if cfg["drop_missing"] and any(miss):
                dropped+=1;continue
            if cfg["fill_missing"]:
                for j,m in enumerate(miss):
                    if m: row[j]=cfg["fill_value"];filled+=1
            if cfg["deduplicate"] and disk_index is not None:
                if not disk_index.add_if_new(row):
                    duplicates+=1;continue
            if seen is not None:
                digest=hashlib.sha256(json.dumps(row,ensure_ascii=False,separators=(",",":")).encode("utf-8")).digest()
                if digest in seen:
                    duplicates+=1;continue
                seen.add(digest)
            for j,v in enumerate(row): m1[j]+=v.strip().lower() in MISSING
            write(row);out+=1
        if n==0: raise ValueError("CSV contains no data rows.")
        if out==0: raise ValueError("Selected cleaning would remove all records.")
    except (csv.Error,UnicodeError) as exc:
        raise ValueError("Invalid UTF-8 CSV or malformed quoting.") from exc
    return {"rows_in":n,"rows_out":out,"columns":len(cols),"missing_before":sum(m0),"missing_after":sum(m1),
            "trimmed":trimmed,"filled":filled,"dropped_missing":dropped,"duplicates_removed":duplicates,
            "column_stats":[{"column":c,"missing_before":a,"missing_after":b} for c,a,b in zip(cols,m0,m1)],
            "csv_bytes":written,"seconds":round(time.perf_counter()-started,3),"options":cfg}

def cloud_clean(data, options):
    if not 0<len(data)<=MAX_LARGE_BYTES: raise ValueError("Large CSV upload limit is 25 MiB.")
    output=io.BytesIO()
    with io.TextIOWrapper(io.BytesIO(data),encoding="utf-8-sig",newline="") as source:
        report=process(source,output,options,output_limit=MAX_LARGE_BYTES)
    return report, output.getvalue()

def main():
    p=argparse.ArgumentParser(description="Stream and clean up to one million CSV rows without loading a dataframe.")
    p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--trim",action="store_true");p.add_argument("--deduplicate",action="store_true")
    p.add_argument("--drop-missing",action="store_true");p.add_argument("--fill")
    args=p.parse_args()
    if args.input.resolve()==args.output.resolve() or args.output.exists(): p.error("Choose a new output path.")
    cfg={"trim":args.trim,"deduplicate":args.deduplicate,"drop_missing":args.drop_missing,"fill_missing":args.fill is not None,"fill_value":args.fill or ""}
    created=False
    try:
        with args.input.open(encoding="utf-8-sig",newline="") as src:
            with args.output.open("xb") as dst:
                created=True
                report=process(src,dst,cfg)
        print(json.dumps(report,indent=2))
    except Exception:
        if created: args.output.unlink(missing_ok=True)
        raise

if __name__=="__main__": main()
