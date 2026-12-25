"""Build the iframe from the original, unmodified HTML, CSS and JavaScript."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]

def build_html():
    html=(ROOT/"web"/"index.html").read_text()
    css=(ROOT/"web"/"style.css").read_text()+"\nhtml,body{height:100%;overflow:hidden}.shell{height:100vh;min-height:0;overflow:hidden}.shell>main{min-width:0;height:100vh;overflow:auto;overscroll-behavior:contain}"
    js=(ROOT/"web"/"app.js").read_text()
    bridge=(ROOT/"cloud_demo"/"classic_bridge.js").read_text()
    html=html.replace('<link rel="stylesheet" href="/assets/style.css">','<style>'+css+'</style>')
    html=html.replace("Local workspace","Cloud workspace").replace("Private analysis","Sample-only analysis").replace("Local engine","Cloud engine")
    html=html.replace("Local processing · No external API required","Public demo · Included sample datasets only")
    html=html.replace('href="/docs"','href="https://github.com/kameshvishwakarma/DataDoctor/blob/main/docs/DEVELOPER_GUIDE.md"')
    html=html.replace("Upload data to diagnose its quality and compare it to a reference.","Choose a bundled sample and optional reference. Private uploads are available in the original local app.")
    html=re.sub(r'<label>Current dataset .*?</label><label>Reference dataset .*?</label>',
        '<label>Current dataset <select id="sampleChoice" name="sample"><option value="churn">Customer churn (1,020 rows)</option><option value="wine">UCI Wine (63 rows)</option><option value="predictions">Sample predictions (600 rows)</option></select></label><label>Reference dataset <select name="baseline"><option value="yes">Included reference (if available)</option><option value="no">No reference</option></select></label>',html,count=1)
    html=re.sub(r'<label>Current SQLite table.*?</label><label>Reference SQLite table.*?</label><label>Excluded target column.*?</label>','',html,count=1)
    html=html.replace("Column names must match the dataset header.","Column names must match the selected sample. Empty rules use sample defaults.")
    js=re.sub(r'async function api\(url,options=\{\}\)\{[^\n]+\}', 'async function api(url,options={}){return ddRequest(url,options)}',js,count=1)
    swaps={
      "Upload your own data or run the included reproducible demo.":"Choose a bundled sample or run the included reproducible demo.",
      "Upload dataset":"Choose sample dataset",
      "in one local workspace":"in one sample-only cloud workspace",
      "Scanning file and fitting anomaly detectors…":"Scanning sample and fitting anomaly detectors…",
      "For a quick example, download sample predictions, upload that CSV as current data, then select churn and predicted_churn.":"For a quick example, choose Sample predictions in New scan, then select churn and predicted_churn.",
      "Persistent scan summaries stored locally.":"Scan summaries for this browser session.",
      "Aggregate scan summaries persist across app restarts.":"Scan summaries are isolated to this browser session and are not persisted.",
      "Raw uploaded records are not persisted. Up to 100 latest summaries. N/A = no reference; v1 zero could mean unmeasured.":"Up to 100 recent sample scans in this session. N/A = no reference.",
      "Clear the local aggregate history and cached scans.":"Clear this session's sample history and cached scans.",
      "Clear local history":"Clear session history",
      "Local scan history cleared.":"Session scan history cleared.",
      "Delete all DataDoctor aggregate scan history and cached scans?":"Clear this session's history and cached sample scans?",
      "Local project controls and technical documentation.":"Sample-only cloud workspace and original project documentation.",
      "FastAPI exposes an interactive OpenAPI specification.":"The original local FastAPI app exposes an OpenAPI specification.",
      'href="/docs"':'href="https://github.com/kameshvishwakarma/DataDoctor/blob/main/docs/DEVELOPER_GUIDE.md"',
      "Open API documentation":"Open developer guide",
      "For local use only. Do not expose to a public network without authentication and resource controls.":"This cloud edition accepts only included samples; use the original local app for private files.",
      "CSV / XLSX / JSON objects / SQLite tables: 25 MB, 150,000 rows, 100 columns maximum.":"Cloud demo: bundled churn, Wine and prediction samples only. Local app supports CSV / XLSX / JSON / SQLite.",
      "Up to six current scans in memory; aggregate history only on disk. Dataset names, column names and alert messages may be stored.":"Up to six scans in session-local memory and 100 summaries; not persisted on disk.",
      "The experiment typically takes several seconds and runs locally.":"The experiment typically takes several seconds on the cloud engine.",
      "No reference uploaded; schema conformity is not measured.":"No reference selected; schema conformity is not measured.",
      "Run a scan with a baseline file or use the demo.":"Run a sample scan with a baseline or use the demo.",
    }
    for old,new in swaps.items(): js=js.replace(old,new)
    js=js.replace('window.scrollTo({top:0,behavior:"instant"})','document.querySelector(".shell>main").scrollTo({top:0,behavior:"instant"})')
    js=js.replace('api("/api/health").then(r=>$("engineStatus").textContent="Online").catch(()=>$("engineStatus").textContent="Offline");render();',
        'render();window.addEventListener("dd-ready",()=>{$("engineStatus").textContent="Online";runDemo()},{once:true});')
    assert "return ddRequest(url,options)" in js and "dd-ready" in js and "type=\"file\"" not in html
    return html.replace('<script src="/assets/app.js" defer></script>','<script>'+bridge+'</script><script>'+js+'</script>')
