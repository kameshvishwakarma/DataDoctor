"""CLI for one-shot or repeated folder/file checks. No scheduler is started automatically."""
import argparse,json,time
from pathlib import Path
from datadoctor.ingest import load_bytes
from datadoctor.service import scan,validate_rules
from datadoctor.report import pdf_report
from datadoctor import store

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("current",type=Path);p.add_argument("--reference",type=Path)
    p.add_argument("--rules",type=Path);p.add_argument("--out",type=Path,default=Path("reports"))
    p.add_argument("--target");p.add_argument("--current-table");p.add_argument("--reference-table")
    p.add_argument("--watch-seconds",type=int,default=0,help="Poll for changes; 0 runs once. Ctrl+C stops.")
    args=p.parse_args()
    if args.watch_seconds and args.watch_seconds<5:p.error("Watch interval must be >= 5 seconds.")
    rules=validate_rules(json.loads(args.rules.read_text(encoding="utf-8"))) if args.rules else {}
    args.out.mkdir(parents=True,exist_ok=True)
    last=None
    while True:
        try:
            version=(args.current.stat().st_mtime_ns,args.reference.stat().st_mtime_ns if args.reference else None)
            if version!=last:
                df=load_bytes(args.current.name,args.current.read_bytes(),args.current_table)
                ref=load_bytes(args.reference.name,args.reference.read_bytes(),args.reference_table) if args.reference else None
                s=scan(df,ref,args.current.name,args.reference.name if args.reference else None,rules,args.target)
                prefix=args.out/f"scan_{s['id']}"
                prefix.with_suffix(".json").write_text(json.dumps(s,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
                prefix.with_suffix(".pdf").write_bytes(pdf_report(s));store.save(s)
                print(f"Health {s['quality']['score']:.2f} /100; {len(s['alerts'])} alerts. Reports: {prefix}.*",flush=True)
                for a in s["alerts"]: print(f"[{a['severity'].upper()}] {a['message']}",flush=True)
                last=version
        except Exception as e:
            if not args.watch_seconds:raise
            print(f"Scan failed: {e}",flush=True)
        if not args.watch_seconds:break
        time.sleep(args.watch_seconds)
if __name__=="__main__":
    try:main()
    except KeyboardInterrupt:print("Monitoring stopped.")
