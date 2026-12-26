"""Build the iframe from the original, unmodified HTML, CSS and JavaScript."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

def build_html():
    html=(ROOT/"web"/"index.html").read_text()
    css=(ROOT/"web"/"style.css").read_text()+"\n"+(ROOT/"cloud_demo"/"advanced.css").read_text()+"\n"+(ROOT/"cloud_demo"/"pro.css").read_text()+"\n[hidden]{display:none!important}html,body{height:100%;overflow:hidden}.shell{height:100vh;min-height:0;overflow:hidden}.shell>main{min-width:0;height:100vh;overflow:auto;overscroll-behavior:contain}"
    js=(ROOT/"web"/"app.js").read_text()
    bridge=(ROOT/"cloud_demo"/"classic_bridge.js").read_text()
    advanced=(ROOT/"cloud_demo"/"advanced.js").read_text()
    pro=(ROOT/"cloud_demo"/"pro.js").read_text()
    html=html.replace('<link rel="stylesheet" href="/assets/style.css">','<style>'+css+'</style>')
    html=html.replace('<div class="nav-label">MACHINE LEARNING</div>','<button data-page="studio"><span>▧</span> Cleaning studio</button><button data-page="large"><span>▤</span> Large CSV</button><button data-page="pipelines"><span>↪</span> Cleaning pipelines</button><button data-page="eda"><span>▥</span> Exploratory analysis</button><div class="nav-label">MACHINE LEARNING</div><button data-page="recommendations"><span>✦</span> Recommendations</button><button data-page="assistant"><span>✦</span> Data assistant</button>')
    html=html.replace('<div class="nav-label">MANAGEMENT</div>','<div class="nav-label">MANAGEMENT</div><button data-page="workspace"><span>◉</span> My workspace</button><button data-page="monitor"><span>◷</span> Monitoring center</button>')
    html=html.replace('accept=".csv,.xlsx,.json,.sqlite,.sqlite3,.db"','accept=".csv,.xlsx,.json,.sqlite,.sqlite3,.db,.parquet"')
    html=html.replace('<button class="primary" id="newScanBtn">','<button type="button" class="ghost" id="proDark" aria-pressed="false">☾ Dark</button><button class="primary" id="newScanBtn">')
    html=html.replace("DataDoctor v2.0 · MCA capstone","DataDoctor v4.0 · MCA capstone")
    html=html.replace("Local workspace","Cloud workspace").replace("Private analysis","Session analysis").replace("Local engine","Cloud engine")
    html=html.replace("Local processing · No external API required","Public cloud · Non-confidential data only")
    html=html.replace('href="/docs"','href="https://github.com/kameshvishwakarma/DataDoctor/blob/main/docs/DEVELOPER_GUIDE.md"')
    html=html.replace("Upload data to diagnose its quality and compare it to a reference.","Upload your dataset and optional reference, or choose a bundled sample.")
    source_fields = '<label>Dataset source<select name="source" id="sourceChoice"><option value="upload" selected>Upload my dataset</option><option value="sample">Use sample dataset</option></select></label>'
    sample_fields = '<div id="sampleFields" hidden><label>Current sample<select id="sampleChoice" name="sample"><option value="churn">Customer churn (1,020 rows)</option><option value="wine">UCI Wine (63 rows)</option><option value="predictions">Sample predictions (600 rows)</option></select></label><label>Reference dataset<select name="baseline"><option value="yes">Included reference (if available)</option><option value="no">No reference</option></select></label></div>'
    upload_note = '<div class="notice">Per file: 10 MiB · 100,000 rows · 100 columns · 2 million cells · 48 MiB parsed data. CSV, XLSX (first sheet), JSON (flat records), SQLite, Parquet.</div><label style="display:flex;align-items:flex-start;gap:8px"><input id="cloudConsent" name="consent" type="checkbox" required style="width:auto;margin:4px 0"> <span>I confirm these files contain no confidential or personal data. Files are processed in hosted session memory, not intentionally saved to disk. Starting a new upload replaces the active dataset.</span></label>'
    html=re.sub(r'(<label>Current dataset .*?</label><label>Reference dataset .*?</label>)',lambda m:source_fields+'<div id="uploadFields">'+m.group(1)+upload_note+'</div>'+sample_fields,html,count=1)
    html=html.replace("Column names must match the dataset header.","Column names must match your dataset header. Configure ranges, allowed categories or trim whitespace as needed. Empty rules use sample defaults only for bundled samples.")
    js=re.sub(r'async function api\(url,options=\{\}\)\{[^\n]+\}', 'async function api(url,options={}){return ddRequest(url,options)}',js,count=1)
    swaps={
      "Upload your own data or run the included reproducible demo.":"Upload your own non-confidential data or run the included reproducible demo.",
      "Upload dataset":"Upload dataset",
      "in one local workspace":"in one cloud workspace",
      "Scanning file and fitting anomaly detectors…":"Scanning dataset and fitting anomaly detectors…",
      "For a quick example, download sample predictions, upload that CSV as current data, then select churn and predicted_churn.":"For a quick example, choose Sample predictions in New scan, then select churn and predicted_churn.",
      "Persistent scan summaries stored locally.":"Scan summaries for this browser session.",
      "Aggregate scan summaries persist across app restarts.":"Scan summaries are isolated to this browser session and are not persisted.",
      "Raw uploaded records are not persisted. Up to 100 latest summaries. N/A = no reference; v1 zero could mean unmeasured.":"Up to 100 recent scans in this session. N/A = no reference.",
      "Clear the local aggregate history and cached scans.":"Clear this session's history and current dataset.",
      "Clear local history":"Clear session history",
      "Local scan history cleared.":"Session scan history cleared.",
      "Delete all DataDoctor aggregate scan history and cached scans?":"Clear this session's history and current dataset?",
      "Local project controls and technical documentation.":"Cloud workspace and original project documentation.",
      "FastAPI exposes an interactive OpenAPI specification.":"The original local FastAPI app exposes an OpenAPI specification.",
      'href="/docs"':'href="https://github.com/kameshvishwakarma/DataDoctor/blob/main/docs/DEVELOPER_GUIDE.md"',
      "Open API documentation":"Open developer guide",
      "For local use only. Do not expose to a public network without authentication and resource controls.":"Public cloud processing is for non-confidential data only; use the original local app for sensitive files.",
      "CSV / XLSX / JSON objects / SQLite tables: 25 MB, 150,000 rows, 100 columns maximum.":"Cloud per file: CSV / XLSX / JSON / SQLite / Parquet, 10 MiB, 100,000 rows, 100 columns, 2 million cells, 48 MiB parsed data. Repaired CSV export is limited to 25 MiB. Resource availability may limit actual capacity.",
      "Up to six current scans in memory; aggregate history only on disk. Dataset names, column names and alert messages may be stored.":"One current scan and optional reference in session memory, up to 100 summaries. Clear session history to release your data. Inactive sessions may expire; no intentional raw data persistence.",
      "The experiment typically takes several seconds and runs locally.":"The experiment typically takes several seconds on the cloud engine.",
      "No reference uploaded; schema conformity is not measured.":"No reference selected; schema conformity is not measured.",
      "Run a scan with a baseline file or use the demo.":"Upload a baseline file or use the demo.",
    }
    for old,new in swaps.items(): js=js.replace(old,new)
    js=js.replace('S=null;hist=[];rep=null;model=null;render();','S=null;hist=[];rep=null;model=null;advReset();render();')
    js=js.replace('window.scrollTo({top:0,behavior:"instant"})','document.querySelector(".shell>main").scrollTo({top:0,behavior:"instant"})')
    js=js.replace('api("/api/health").then(r=>$("engineStatus").textContent="Online").catch(()=>$("engineStatus").textContent="Offline");render();',
        'render();window.addEventListener("dd-ready",()=>{$("engineStatus").textContent="Online";runDemo()},{once:true});')
    assert "return ddRequest(url,options)" in js and "dd-ready" in js and "type=\"file\"" in html
    return html.replace('<script src="/assets/app.js" defer></script>','<script>'+bridge+'</script><script>'+js+'</script><script>'+advanced+'</script><script>'+pro+'</script>')
