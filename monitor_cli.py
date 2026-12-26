"""CLI for one-shot or repeated folder/file checks. No scheduler is started automatically."""
import argparse,json,time,os,sys,ssl,smtplib
from email.message import EmailMessage
from pathlib import Path
from datadoctor.ingest import load_bytes
from datadoctor.service import scan,validate_rules
from datadoctor.report import pdf_report
from datadoctor import store
sys.path.insert(0,str(Path(__file__).resolve().parent/"cloud_demo"))
from monitoring import check,policy,DEFAULT_POLICY

def alert_email(recipient,report):
    # Enabled only by explicit --email-to; credentials are environment secrets.
    host=os.environ.get("DATADOCTOR_SMTP_HOST")
    sender=os.environ.get("DATADOCTOR_SMTP_FROM")
    if not host or not sender:raise ValueError("Configure DATADOCTOR_SMTP_HOST and DATADOCTOR_SMTP_FROM.")
    if any(c in recipient for c in "\r\n") or "@" not in recipient:raise ValueError("Invalid alert address.")
    msg=EmailMessage();msg["From"]=sender;msg["To"]=recipient;msg["Subject"]="DataDoctor threshold alerts"
    # Aggregate metrics only; no raw rows, file names, credentials or user-defined values.
    msg.set_content("DataDoctor detected threshold violations:\n"+"\n".join(
        f'{a["name"]}: {a["value"]} (threshold {a["operator"]} {a["threshold"]})' for a in report["alerts"]))
    port=int(os.environ.get("DATADOCTOR_SMTP_PORT","465"))
    with smtplib.SMTP_SSL(host,port,timeout=15,context=ssl.create_default_context()) as client:
        if os.environ.get("DATADOCTOR_SMTP_USER"):
            client.login(os.environ["DATADOCTOR_SMTP_USER"],os.environ["DATADOCTOR_SMTP_PASSWORD"])
        client.send_message(msg)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("current",type=Path);p.add_argument("--reference",type=Path)
    p.add_argument("--rules",type=Path);p.add_argument("--out",type=Path,default=Path("reports"))
    p.add_argument("--target");p.add_argument("--current-table");p.add_argument("--reference-table")
    p.add_argument("--watch-seconds",type=int,default=0,help="Poll for changes; 0 runs once. Ctrl+C stops.")
    p.add_argument("--policy",type=Path,help="JSON threshold settings; see docs/V4_OPERATIONS.md.")
    p.add_argument("--periodic",action="store_true",help="Rescan each polling interval even if files are unchanged.")
    p.add_argument("--email-to",help="Opt-in recipient for threshold alerts; configure TLS SMTP environment first.")
    args=p.parse_args()
    if args.watch_seconds and args.watch_seconds<5:p.error("Watch interval must be >= 5 seconds.")
    rules=validate_rules(json.loads(args.rules.read_text(encoding="utf-8"))) if args.rules else {}
    args.out.mkdir(parents=True,exist_ok=True)
    last=None;last_alerts=None
    config=policy(json.loads(args.policy.read_text(encoding="utf8"))) if args.policy else DEFAULT_POLICY.copy()
    while True:
        try:
            version=(args.current.stat().st_mtime_ns,args.reference.stat().st_mtime_ns if args.reference else None)
            if version!=last or args.periodic:
                df=load_bytes(args.current.name,args.current.read_bytes(),args.current_table)
                ref=load_bytes(args.reference.name,args.reference.read_bytes(),args.reference_table) if args.reference else None
                s=scan(df,ref,args.current.name,args.reference.name if args.reference else None,rules,args.target)
                prefix=args.out/f"scan_{s['id']}"
                prefix.with_suffix(".json").write_text(json.dumps(s,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
                prefix.with_suffix(".pdf").write_bytes(pdf_report(s));store.save(s)
                row={"dataset":s["dataset"],"created_at":s["created_at"],"health":s["quality"]["score"],"affected":s["quality"]["affected_rows"],"anomaly":s["anomalies"]["count"],"rows":s["rows"],"drift":s["drift"]["count"],"drift_available":s["drift"]["available"]}
                monitored=check(row,config)
                prefix.with_suffix(".alerts.json").write_text(json.dumps(monitored,indent=2,allow_nan=False),encoding="utf8")
                signature=tuple(a["name"] for a in monitored["alerts"])
                if args.email_to and signature and signature!=last_alerts:
                    try:alert_email(args.email_to,monitored)
                    except Exception as exc:print(f"Alert delivery failed ({type(exc).__name__}); local report saved.",flush=True)
                last_alerts=signature
                for a in monitored["alerts"]:print(f'[THRESHOLD] {a["name"]}: {a["value"]} (threshold {a["operator"]} {a["threshold"]})',flush=True)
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
