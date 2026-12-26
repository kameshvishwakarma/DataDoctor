"""Local disk-backed CSV cleaner and Parquet conversion for large datasets.
No raw records are written to a remote service. Temporary indexed rows are
stored only on the local disk and deleted after the job. Never overwrite inputs.
"""
import argparse
import csv
import json
import sqlite3
import tempfile
from pathlib import Path
from large_csv import process

MAX_LOCAL_ROWS=10_000_000
MAX_LOCAL_CELLS=100_000_000

class DiskIndex:
    def __init__(self,path):
        self.con=sqlite3.connect(path)
        self.con.execute("PRAGMA cache_size=-8192")
        self.con.execute("PRAGMA journal_mode=DELETE")
        self.con.execute("CREATE TABLE seen (row BLOB PRIMARY KEY) WITHOUT ROWID")
        self.count=0
    def add_if_new(self,row):
        key=json.dumps(row,ensure_ascii=False,separators=(",",":")).encode("utf8")
        added=self.con.execute("INSERT OR IGNORE INTO seen(row) VALUES (?)",(key,)).rowcount==1
        self.count+=1
        if self.count%10000==0:self.con.commit()
        return added
    def close(self):self.con.close()

def parquet_from_csv(src,dst,compression="snappy"):
    """Convert an already validated cleaned CSV to Parquet with text semantics."""
    import pyarrow as pa
    import pyarrow.parquet as pq
    with src.open(encoding="utf8",newline="") as handle:
        reader=csv.reader(handle);names=next(reader)
        schema=pa.schema([(n,pa.string()) for n in names])
        with pq.ParquetWriter(dst,schema,compression=compression) as writer:
            pending=[]
            for row in reader:
                pending.append(row)
                if len(pending)>=2048:
                    writer.write_table(pa.Table.from_arrays([pa.array(x,type=pa.string()) for x in zip(*pending)],schema=schema))
                    pending=[]
            if pending:writer.write_table(pa.Table.from_arrays([pa.array(x,type=pa.string()) for x in zip(*pending)],schema=schema))

def clean_file(src,dst,config,row_limit=MAX_LOCAL_ROWS,cell_limit=MAX_LOCAL_CELLS):
    src=Path(src);dst=Path(dst)
    if src.resolve()==dst.resolve() or dst.exists():raise ValueError("Select a new output path.")
    if dst.suffix.lower() not in {".csv",".parquet"}:raise ValueError("Output must be .csv or .parquet.")
    if not 1<=row_limit<=MAX_LOCAL_ROWS or not 1<=cell_limit<=MAX_LOCAL_CELLS:raise ValueError("Invalid local resource limit.")
    # Temporary files stay local; use a disk with sufficient free space.
    with tempfile.TemporaryDirectory(prefix="datadoctor-bigdata-",dir=dst.parent) as directory:
        d=Path(directory);csvpath=d/"cleaned.csv";index=DiskIndex(d/"index.sqlite") if config.get("deduplicate") else None
        try:
            with src.open(encoding="utf-8-sig",newline="") as source,csvpath.open("wb") as sink:
                report=process(source,sink,config,row_limit=row_limit,cell_limit=cell_limit,disk_index=index)
        finally:
            if index:index.close()
        result=d/"output.parquet" if dst.suffix.lower()==".parquet" else csvpath
        if result!=csvpath:parquet_from_csv(csvpath,result)
        # Exclusive destination creation does not overwrite any existing file.
        created=False
        try:
            import shutil
            with result.open("rb") as reader,dst.open("xb") as writer:
                created=True;shutil.copyfileobj(reader,writer,1024*1024)
        except BaseException:
            if created:dst.unlink(missing_ok=True)
            raise
        report.update({"mode":"local disk-backed","output_bytes":dst.stat().st_size,"format":dst.suffix[1:]})
        return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=Path);p.add_argument("output",type=Path)
    p.add_argument("--trim",action="store_true");p.add_argument("--deduplicate",action="store_true")
    p.add_argument("--drop-missing",action="store_true");p.add_argument("--fill")
    args=p.parse_args()
    opts={"trim":args.trim,"deduplicate":args.deduplicate,"drop_missing":args.drop_missing,"fill_missing":args.fill is not None,"fill_value":args.fill or ""}
    print(json.dumps(clean_file(args.input,args.output,opts),indent=2))
if __name__=="__main__":main()
