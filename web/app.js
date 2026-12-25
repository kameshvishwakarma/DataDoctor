"use strict";
const $=id=>document.getElementById(id);
const esc=x=>String(x??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=x=>x==null?"—":typeof x==="number"?Number.isInteger(x)?x.toLocaleString():x.toLocaleString(undefined,{maximumFractionDigits:3}):esc(x);
const pct=x=>x==null?"N/A":Number(x).toFixed(1)+"%";
const perf=x=>x==null?"N/A":Number(x).toFixed(4);
const clamp=x=>Math.max(0,Math.min(100,Number(x)||0));
let S=null,page="overview",busy=false,rep=null,lab=null,model=null,hist=null,feature=null,profileCol=null,qualityFilter="",modelParams=null,labDataset="synthetic";
const names={overview:"Overview",profile:"Data profile",quality:"Quality checks",drift:"Drift monitoring",anomaly:"Anomaly detection",repair:"Data repair",models:"Model performance",lab:"Experiment lab",history:"Scan history",settings:"Help & settings"};
const severity=x=>x==="high"?"bad":x==="medium"?"warn":"neutral";
function badge(t,cls="neutral"){return '<span class="pill '+cls+'">'+esc(t)+'</span>'}
function showNotice(t,cls=""){ $("notice").innerHTML=t?'<div class="notice '+cls+'">'+esc(t)+'</div>':""; }
async function api(url,options={}){const res=await fetch(url,options);if(!res.ok){let msg="Request failed ("+res.status+")";try{const data=await res.json();msg=typeof data.detail==="string"?data.detail:msg}catch{}throw Error(msg)}return res.json()}
function heading(title,desc,actions=""){return '<div class="heading"><div><h1>'+esc(title)+'</h1><p>'+esc(desc)+'</p></div><div class="actions">'+actions+'</div></div>'}
const btn=(text,id,cls="secondary")=>'<button class="'+cls+'" id="'+id+'">'+esc(text)+'</button>';
const link=(text,url,cls="secondary")=>'<a class="'+cls+'" href="'+url+'">'+esc(text)+'</a>';
function card(title,desc,content){return '<section class="card"><div class="card-head"><div><h2>'+esc(title)+'</h2><p class="small">'+esc(desc)+'</p></div></div>'+content+'</section>'}
function kpi(label,value,meta,icon){return '<div class="card kpi"><span class="mini-icon">'+icon+'</span><div class="label">'+esc(label)+'</div><div class="value">'+esc(value)+'</div><div class="meta">'+esc(meta)+'</div></div>'}
function table(headers,rows){return '<div class="table-scroll"><table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join("")+'</tr></thead><tbody>'+ (rows.length?rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join("")+'</tr>').join(""):'<tr><td colspan="'+headers.length+'">No records to display.</td></tr>')+'</tbody></table></div>'}
function tableCard(title,desc,headers,rows,action=""){return '<section class="card table-card"><div class="card-head"><div><h2>'+esc(title)+'</h2><p class="small">'+esc(desc)+'</p></div>'+action+'</div>'+table(headers,rows)+'</section>'}
function bar(label,x,display,cls=""){return '<div class="barrow"><div class="bar-label"><span>'+esc(label)+'</span><b>'+esc(display)+'</b></div><div class="track"><div class="fill '+cls+'" style="width:'+clamp(x)+'%"></div></div></div>'}
function empty(title,desc,actions=""){return '<div class="emptybox"><h2>'+esc(title)+'</h2><p>'+esc(desc)+'</p><div class="actions" style="justify-content:center;margin-top:12px">'+actions+'</div></div>'}
function dataset(){if(!S)return "";return '<div class="dataset-banner"><div class="left"><div class="fileicon">▤</div><div><b>'+esc(S.dataset)+'</b><div class="small">'+fmt(S.rows)+' rows · '+fmt(S.cols)+' columns · '+(S.reference?'Baseline: '+esc(S.reference):'No reference dataset')+'</div></div></div><div class="actions">'+badge("Scan complete","good")+'<span class="small">'+fmt(S.elapsed)+' s</span></div></div>'}
function requireScan(){return empty("No dataset analyzed yet","Upload your own data or run the included reproducible demo.",btn("New scan","emptyScan","primary")+btn("Run demo","emptyDemo"))}
function chart(bins,compare=false,labels=["Reference","Current"],fixedMax=null){
 if(!bins?.length)return '<p class="small">No distribution available.</p>';
 const max=fixedMax||Math.max(1,...bins.flatMap(b=>compare?[b.reference,b.current]:[b.count]));
 const ticks=[max,max*.75,max*.5,max*.25,0];
 return (compare?'<div class="legend"><span><i class="swatch"></i>'+esc(labels[0])+'</span><span><i class="swatch teal"></i>'+esc(labels[1])+'</span></div>':'<div class="legend"><span><i class="swatch"></i>Frequency</span></div>')+
 '<div class="chart-frame"><div class="chart-ticks">'+ticks.map(v=>'<span>'+esc(fmt(v))+(compare?"%":"")+'</span>').join("")+'</div><div class="chart-body"><div class="chart-bars">'+bins.map(b=>'<div class="barcol" title="'+esc(b.label)+': '+esc(compare?fmt(b.reference)+'% / '+fmt(b.current)+'%':fmt(b.count))+'">'+(compare?'<div class="graphbar" style="height:'+clamp(b.reference/max*100)+'%"></div><div class="graphbar compare" style="height:'+clamp(b.current/max*100)+'%"></div>':'<div class="graphbar" style="height:'+clamp(b.count/max*100)+'%"></div>')+'</div>').join("")+'</div><div class="chart-labels">'+bins.map(b=>'<span title="'+esc(b.label)+'">'+esc(b.label)+'</span>').join("")+'</div></div></div>';
}
function alerts(items){return items.length?items.map(x=>'<div class="alertline"><i class="severity-dot '+severity(x.severity).replace("bad","high").replace("warn","medium").replace("neutral","low")+'"></i><div><b>'+esc(x.message)+'</b><p>'+esc(x.detail)+'</p></div>'+badge(x.severity,severity(x.severity))+'</div>').join(""):'<p class="small">No findings in this scan.</p>'}
function home(){
 if(!S)return '<div class="hero"><div><div class="eyebrow">DATA QUALITY & ML OBSERVABILITY</div><h1>Trust your data.<br>Understand every change.</h1><p>Diagnose data quality, discover distribution shifts and evaluate model performance — in one local workspace.</p><div class="actions">'+btn("Run sample analysis","heroDemo","primary")+btn("Upload dataset","heroUpload","secondary")+'</div></div><div class="hero-demo"><div class="eyebrow">ANALYSIS WORKFLOW</div><div class="step"><i>1</i> Import tabular data</div><div class="step"><i>2</i> Profile and diagnose issues</div><div class="step"><i>3</i> Compare with a baseline</div><div class="step"><i>4</i> Review repairs and export</div></div></div><div class="three">'+[["✓","Data quality","Detect missing values, duplicates, invalid fields and schema changes."],["⇄","Drift and anomalies","Statistical tests and machine learning identify potential changes."],["◎","Experiment lab","Measure the impact of controlled corruption on a real trained model."]].map(a=>'<div class="card feature"><div class="mini-icon">'+a[0]+'</div><h3>'+a[1]+'</h3><p>'+a[2]+'</p></div>').join("")+'</div>'+card("Try it with sample data","Download the reproducible synthetic customer dataset and rules.",'<div class="actions">'+link("Current CSV","/api/samples/current")+link("Reference CSV","/api/samples/reference")+link("Validation rules","/api/samples/rules")+'</div>');
 const q=S.quality,d=S.drift,a=S.anomalies,health=q.score>=90?"good":q.score>=75?"warn":"bad",color=health==="good"?"#17a999":health==="warn"?"#d39b32":"#d85768";
 return heading("Data health overview","Review current dataset reliability and changes.",link("↓ PDF report","/api/scan/"+S.id+"/pdf")+link("↓ JSON","/api/scan/"+S.id+"/json"))+dataset()+
 '<div class="kpis">'+kpi("Data health",q.score.toFixed(1)+"/100",q.coverage+"% scoring weight measured","✓")+kpi("Records scanned",fmt(S.rows),S.cols+" columns","▤")+kpi("Affected quality rows",fmt(q.affected_rows),pct(q.affected_rows/S.rows*100)+" of current rows","!")+kpi("Drifted features",d.available?d.count+" / "+d.tested:"N/A",d.available?"Statistical + effect threshold":"Reference needed","⇄")+'</div>'+
 (q.affected_rows/S.rows>=.1?'<div class="callout"><strong>Review required:</strong> '+pct(q.affected_rows/S.rows*100)+' of rows have quality findings. A high aggregate score can mask serious individual problems.</div>':'')+
 '<div class="grid2 wide-narrow">'+card("Health dimensions","Weighted score · missing dimensions excluded",'<div class="score-area"><div class="ring" style="--score:'+clamp(q.score)+';--ring-color:'+color+'"><div class="ring-inner"><b>'+q.score.toFixed(1)+'</b><small>out of 100</small></div></div><div class="dims">'+q.dimensions.map(x=>bar(x.name,x.score,x.score==null?"Not measured":pct(x.score),x.score==null?"":x.score>=90?"good":x.score>=75?"warn":"bad")).join("")+'</div></div>')+
 card("Priority findings","Review flagged issues before downstream use",alerts(S.alerts.slice(0,5))+'<div style="margin-top:12px">'+btn("View all findings","showAlerts")+'</div>')+'</div>'+
 '<div class="grid2">'+card("Quality issue distribution","Counts by check; records can overlap",Object.entries(q.issues.reduce((o,x)=>(o[x.code]=(o[x.code]||0)+(x.count??0),o),{})).map(([k,v])=>bar(k.replaceAll("_"," "),v/Math.max(1,...Object.values(q.issues.reduce((o,x)=>(o[x.code]=(o[x.code]||0)+(x.count??0),o),{})))*100,fmt(v),v?"warn":"")).join("")||'<p>No quality findings.</p>')+
 card("Anomaly detectors","Potential unusual records, not confirmed errors",a.methods.map(x=>bar(x.name,x.pct,fmt(x.count)+" · "+pct(x.pct))).join("")+'<div class="callout">'+fmt(a.count)+' consensus flags (at least two methods).</div>')+'</div>';
}
function profile(){
 const p=S.profile,cols=p.columns; if(!profileCol||!cols.some(x=>x.name===profileCol))profileCol=cols[0].name;const c=cols.find(x=>x.name===profileCol);
 const options=cols.map(x=>'<option value="'+esc(x.name)+'" '+(x.name===profileCol?"selected":"")+'>'+esc(x.name)+'</option>').join("");
 const corr=p.correlation;let corrHtml=corr.columns.length?'<div class="heatmap">'+table(["Feature",...corr.columns],corr.values.map((r,i)=>[esc(corr.columns[i]),...r.map(v=>v==null?"—":'<div style="background:rgba('+(v>=0?"37,99,235":"205,54,85")+','+Math.min(.8,Math.abs(v)*.7)+');padding:7px;border-radius:4px;color:'+(Math.abs(v)>.55?"white":"#14243b")+'">'+Number(v).toFixed(2)+'</div>')]))+'</div>':"<p>No numeric feature correlations.</p>";
 return heading("Data profile","Explore structure, descriptive statistics and variable distributions.")+dataset()+
 '<div class="grid2">'+card("Column distribution","Select a feature",'<label>Feature<select id="profileSelect">'+options+'</select></label>'+chart(c.distribution))+
 card("Column summary",c.name,Object.entries({Type:c.type,Missing:fmt(c.missing),Unique:fmt(c.unique),Mean:fmt(c.mean),Median:fmt(c.median),"Std. deviation":fmt(c.std),Minimum:fmt(c.min),Maximum:fmt(c.max),Skewness:fmt(c.skew)}).map(([k,v])=>'<div class="metricline"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>').join(""))+'</div>'+
 tableCard("Column inventory","Types are inferred; confirm business rules manually.",["Column","Type","Missing %","Unique","Mean","Median","Std. dev."],cols.map(x=>[esc(x.name),badge(x.type),pct(x.missing_pct),fmt(x.unique),fmt(x.mean),fmt(x.median),fmt(x.std)]))+
 card("Pearson correlation","Pairwise numeric associations (non-ID columns; at most 20). Correlation is not causation.",corrHtml);
}
function qualityPage(){
 const q=S.quality;let f=q.issues.filter(x=>!qualityFilter||[x.column,x.code,x.message,x.severity].join(" ").toLowerCase().includes(qualityFilter.toLowerCase()));
 return heading("Quality checks","Inspect completeness, validity, duplicates and schema conformity.")+dataset()+
 '<div class="kpis">'+kpi("Missing cells",fmt(q.missing_cells),"Across all columns","∅")+kpi("Exact duplicate rows",fmt(q.duplicates),"After first occurrence","▤")+kpi("Failed validity checks",fmt(q.invalid_cells),"Checks may overlap","!")+kpi("Affected rows",fmt(q.affected_rows),"Excludes schema-only findings","✓")+'</div>'+
 '<div class="toolbar"><input type="search" aria-label="Filter findings" id="qualitySearch" placeholder="Filter findings…" value="'+esc(qualityFilter)+'"></div><div id="qualityResults">'+qualityTable(f)+'</div>'+
 tableCard("Schema comparison",S.reference?"Inferred semantic types compared with reference.":"No reference uploaded; schema conformity is not measured.",["Column","Expected","Current","Status"],q.schema.map(x=>[esc(x.column),esc(x.expected),esc(x.actual),badge(x.status,x.status==="unchanged"?"good":x.status==="unverifiable"?"neutral":"warn")]))+
 tableCard("Diagnostic hypotheses","Evidence suggests possible causes; human validation is required.",["Hypothesis","Evidence","Confidence"],S.diagnoses.map(x=>[esc(x.hypothesis),esc(x.evidence),badge(x.status,"warn")]));
}
function qualityTable(f){return tableCard("Detected findings","Row numbers are 1-based positions; first 12 examples.",["Column","Check","Severity","Count","Sample rows","Recommendation"],f.map(x=>[esc(x.column),esc(x.message),badge(x.severity,severity(x.severity)),fmt(x.count),esc(x.rows.join(", ")||"—"),esc(x.action)]))}
function driftPage(){
 const d=S.drift;if(!d.available)return heading("Drift monitoring","Compare current and reference distributions.")+dataset()+empty("A reference dataset is required","Run a scan with a baseline file or use the demo.",btn("New scan","emptyScan","primary")+btn("Run demo","emptyDemo"));
 if(!d.features.length)return heading("Drift monitoring","No eligible features in this scan.")+dataset()+empty("No comparisons available",d.note);
 if(!feature||!d.features.some(x=>x.column===feature))feature=d.features[0].column;const x=d.features.find(x=>x.column===feature);
 return heading("Drift monitoring","Statistical distribution comparison against the reference dataset.")+dataset()+
 card("Adjust alert thresholds","Re-run this scan with updated thresholds; the original scan stays in history.",'<form id="driftForm" class="threshold-form"><label>FDR alpha<input name="alpha" type="number" min=".001" max=".25" step=".001" value="'+esc(d.alpha)+'" required></label><label>KS effect (numeric)<input name="ks_threshold" type="number" min="0" max="1" step=".01" value="'+esc(d.ks_threshold??.1)+'" required></label><label>JS effect (categorical)<input name="js_threshold" type="number" min="0" max="1" step=".01" value="'+esc(d.js_threshold??.1)+'" required></label><button type="submit" class="primary">Re-evaluate</button></form>')+'<div style="height:16px"></div>'+
 '<div class="kpis">'+kpi("Flagged features",fmt(d.count),"Significance and effect size","⇄")+kpi("Tested features",fmt(d.tested),"Eligible columns","▥")+kpi("Stable / not flagged",fmt(d.tested-d.count),"Not proof of equivalence","✓")+kpi("FDR threshold",String(d.alpha),"Benjamini–Hochberg","◎")+'</div><div class="grid2">'+
 card("Distribution comparison","Feature: "+x.column+" · reference quantile bins for numeric data",'<label>Feature<select id="driftSelect">'+d.features.map(y=>'<option value="'+esc(y.column)+'" '+(y.column===feature?"selected":"")+'>'+esc(y.column)+'</option>').join("")+'</select></label>'+chart(x.bins,true))+
 card("Statistical evidence",x.test+" · "+x.effect_name+" · "+(x.drift?"Drift detected":"Not flagged"),Object.entries({"Effect size":perf(x.effect),"Effect threshold":perf(x.threshold),"Adjusted q":Number(x.q).toPrecision(3),"Reference observations":fmt(x.reference_n),"Current observations":fmt(x.current_n),"Missingness change":fmt(x.missing_shift_pp)+" pp","PSI":perf(x.psi),"Wasserstein":perf(x.wasserstein)}).map(([k,v])=>'<div class="metricline"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>').join(""))+'</div>'+
 tableCard("Feature-level drift","Sorted by drift status and effect size.",["Feature","Type","Test","Effect","Adjusted q","Missing shift","Status"],d.features.map(x=>[esc(x.column),esc(x.type),esc(x.test),perf(x.effect),Number(x.q).toPrecision(3),fmt(x.missing_shift_pp)+" pp",badge(x.drift?"Drift":"Not flagged",x.drift?"bad":"good")]))+'<div class="callout">'+esc(d.note)+'</div>';
}
function anomalyPage(){const a=S.anomalies;return heading("Anomaly detection","Compare statistical outliers and unsupervised ML flags.")+dataset()+'<div class="kpis">'+a.methods.map(x=>kpi(x.name,fmt(x.count),pct(x.pct)+" flagged","⌁")).join("")+'</div>'+
 '<div class="grid2">'+card("Detector comparison","Raw flagged fraction",a.methods.map(x=>bar(x.name,x.pct,pct(x.pct))).join("")||"<p>No eligible numeric features.</p>")+card("Consensus findings","At least two detectors",'<div class="value" style="font-size:36px;font-weight:750">'+fmt(a.count)+'</div><p>'+esc(a.note)+'</p>')+'</div>'+
 tableCard("Potential anomalies","Ranked sample (up to 100), row positions are 1-based.",["Row","Votes","Methods","Sample feature values"],a.rows.map(x=>[fmt(x.row),fmt(x.votes),esc(x.methods.join(", ")),esc(Object.entries(x.values).map(([k,v])=>k+": "+(v??"—")).join(" · "))]))+
 tableCard("Univariate thresholds","IQR bounds are fitted from reference where supplied.",["Column","IQR flags","Z-score flags","Lower IQR","Upper IQR"],a.features.map(x=>[esc(x.column),fmt(x.iqr_count),fmt(x.z_count),fmt(x.lower),fmt(x.upper)]))}
function repairPage(){return heading("Data repair","Review recommended changes, apply explicitly and export a separate copy.")+dataset()+
 '<div class="grid2">'+card("Recommended operations","No operation is selected by default.",S.suggestions.length?'<form id="repairForm">'+S.suggestions.map((a,i)=>'<label class="checkline"><input type="checkbox" name="repair" value="'+i+'"><span>'+esc(a.description)+'<br><small>'+esc(a.method||a.action)+'</small></span></label>').join("")+'<div class="actions" style="margin-top:14px"><button type="submit" class="primary">Apply selected to copy</button></div></form>':'<p>No automatic repair suggestions. Inspect findings manually.</p>')+
 card("Before / after assessment","Original dataset remains unchanged.",rep?'<div class="model-grid"><div class="card"><div class="small">Original health</div><div class="value">'+fmt(rep.before)+'</div></div><div class="card"><div class="small">Repaired health</div><div class="value">'+fmt(rep.after)+'</div></div></div>'+
 '<div class="metricline"><span>Rows before / after</span><b>'+fmt(rep.before_rows)+' / '+fmt(rep.after_rows)+'</b></div><div class="metricline"><span>Affected rows before / after</span><b>'+fmt(rep.before_affected)+' / '+fmt(rep.after_affected)+'</b></div><div style="margin-top:13px">'+link("↓ Repaired CSV","/api/scan/"+S.id+"/repair.csv","primary")+'</div>':'<div class="emptybox">Select operations to calculate their impact.</div>')+'</div>'+
 (rep?tableCard("Repair audit","Changes are counted per operation.",["Operation","Column","Changed cells or rows"],rep.audit.map(x=>[esc(x.action),esc(x.column),fmt(x.changed)])):"")+
 '<div class="callout">Imputation is not ground-truth recovery. Review missingness mechanisms, business rules and legitimate duplicated events before using repaired data.</div>'}
function modelPage(){
 let cols=S.profile.columns.map(x=>x.name);
 if(!modelParams)modelParams={target:cols.includes("churn")?"churn":cols[0],prediction:cols.includes("predicted_churn")?"predicted_churn":cols[1]||cols[0],task:"classification"};
 const opts=selected=>cols.map(x=>'<option value="'+esc(x)+'" '+(x===selected?"selected":"")+'>'+esc(x)+'</option>').join("");
 return heading("Model performance","Evaluate predictions against actual labels. Drift alone cannot measure accuracy.")+dataset()+card("Evaluation configuration","Use a dataset containing actual and predicted values. Reference metrics are calculated when both columns are present.",'<form id="modelForm" class="formcard"><div class="two-inputs"><label>Actual label column<select name="target">'+opts(modelParams.target)+'</select></label><label>Prediction column<select name="prediction">'+opts(modelParams.prediction)+'</select></label></div><label>Task<select name="task"><option value="classification" '+(modelParams.task==="classification"?"selected":"")+'>Classification</option><option value="regression" '+(modelParams.task==="regression"?"selected":"")+'>Regression</option></select></label><div class="actions"><button class="primary" type="submit">Evaluate performance</button>'+link("Download sample predictions","/api/samples/predictions")+'</div></form>')+
 (model?'<div style="height:16px"></div>'+tableCard("Model metrics","Computed on "+fmt(model.current.rows_used)+" complete current pairs; "+fmt(model.current.rows_excluded)+" excluded.",["Metric","Current","Reference","Change"],Object.entries(model.current.metrics).map(([k,v])=>[esc(k),perf(v),perf(model.reference?.metrics[k]),perf(model.changes[k])]))+modelEvidence(model.current)+'<div class="actions" style="margin:14px 0">'+btn("Download metrics JSON","exportModel")+'</div>'+(model.alerts?.length?'<div class="callout">'+model.alerts.map(esc).join(" · ")+'</div>':""):'<div class="callout">For a quick example, download sample predictions, upload that CSV as current data, then select churn and predicted_churn.</div>');
}
function labPage(){
 const source=labDataset==="wine"?"Public UCI Wine chemical measurements":"Seeded synthetic customer churn";
 return heading("Experiment lab","Test a frozen model against deliberately corrupted held-out data.",btn("Run experiment","runLab","primary"))+
 card("Benchmark configuration","Select a dataset. Both use a stratified fixed hold-out and training-only preprocessing.",'<div class="toolbar"><label>Dataset <select id="labDataset"><option value="synthetic" '+(labDataset==="synthetic"?"selected":"")+'>Synthetic customer churn (3,500 rows)</option><option value="wine" '+(labDataset==="wine"?"selected":"")+'>UCI Wine (178 real rows)</option></select></label></div><p class="small">'+esc(source)+'</p>')+'<div style="height:16px"></div>'+
 '<div class="three">'+card("Reference training","Fixed train / test split","<p>Preprocessing and model fit only on training data.</p>")+card("Controlled corruption","Three known planted error types","<p>Keep ground-truth row masks to evaluate detectors.</p>")+card("Model impact","Clean · corrupted · repaired","<p>Same trained model and untouched held-out labels.</p>")+'</div>'+
 (lab?'<div class="grid2">'+card("Accuracy across corruption levels","Actual results; fixed 0–100% axis",chart(lab.results.map(x=>({label:pct(x.rate*100),reference:x.raw_accuracy*100,current:x.repaired_accuracy*100})),true,["Corrupted","Repaired"],100))+
 card("Detection performance","At the highest configured corruption level",lab.results.slice(-1).map(x=>bar("Rule-based precision",x.quality_precision*100,pct(x.quality_precision*100),"good")+bar("Rule-based recall",x.quality_recall*100,pct(x.quality_recall*100),"good")+bar("Isolation Forest F1",x.isolation_f1*100,pct(x.isolation_f1*100))).join(""))+'</div>'+
 tableCard("Experiment results",lab.dataset+" · "+lab.model+" · "+fmt(lab.train_rows)+" training / "+fmt(lab.test_rows)+" test rows · Classification F1: "+lab.f1_average,["Rate per type","Affected rows","Quality F1","Isolation F1","Clean acc.","Corrupted acc.","Repaired acc.","Raw F1","Repaired F1"],lab.results.map(x=>[pct(x.rate*100),fmt(x.corrupted_rows),perf(x.quality_f1),perf(x.isolation_f1),pct(x.clean_accuracy*100),pct(x.raw_accuracy*100),pct(x.repaired_accuracy*100),perf(x.raw_f1),perf(x.repaired_f1)]),btn("Download results","exportLab"))+'<div class="callout">'+esc(lab.note)+'</div><p class="small">Source: '+esc(lab.source)+'</p>':empty("Ready to run","The experiment typically takes several seconds and runs locally.",btn("Start experiment","emptyLab","primary")));
}
function historyPage(){
 if(hist===null)return heading("Scan history","Persistent scan summaries stored locally.")+'<div class="loading"><div class="spinner"></div> Loading history…</div>';
 return heading("Scan history","Aggregate scan summaries persist across app restarts.",btn("Refresh","refreshHistory"))+
 tableCard("Recent scans","Raw uploaded records are not persisted. Up to 100 latest summaries. N/A = no reference; v1 zero could mean unmeasured.",["Time","Dataset","Rows","Health","Coverage","Affected","Drift","Anomalies"],hist.map(x=>[esc(new Date(x.created_at).toLocaleString()),esc(x.dataset),fmt(x.rows),fmt(x.health),pct(x.coverage),fmt(x.affected),(x.drift_available===0?"N/A":x.drift_available==null&&x.drift===0?"Unknown (v1)":fmt(x.drift)),fmt(x.anomaly)]))+
 card("History management","Clear the local aggregate history and cached scans.",btn("Clear local history","clearHistory","danger-button"));
}
function settingsPage(){return heading("Help & settings","Local project controls and technical documentation.")+
 '<div class="grid2">'+card("Sample files","Synthetic customer data and public UCI Wine benchmark.",'<div class="actions">'+link("Reference CSV","/api/samples/reference")+link("Current CSV","/api/samples/current")+link("Rules JSON","/api/samples/rules")+link("Predictions CSV","/api/samples/predictions")+link("Wine current","/api/samples/wine_current")+link("Wine baseline","/api/samples/wine_reference")+link("Wine rules","/api/samples/wine_rules")+'</div>')+
 card("Developer API","FastAPI exposes an interactive OpenAPI specification.",'<a class="primary" href="/docs" target="_blank" rel="noopener">Open API documentation ↗</a><p class="subtle">For local use only. Do not expose to a public network without authentication and resource controls.</p>')+'</div>'+
 card("Limits and assumptions","Scientific interpretation and privacy.",'<ul><li>CSV / XLSX / JSON objects / SQLite tables: 25 MB, 150,000 rows, 100 columns maximum.</li><li>Up to six current scans in memory; aggregate history only on disk. Dataset names, column names and alert messages may be stored.</li><li>Health weights are project-defined. Timeliness requires a timeliness_hours rule; validity depends on inferred/configured rules.</li><li>Drift testing assumes representative independent batches; q-value and effect thresholds are defaults.</li><li>Anomalies and root-cause hypotheses require validation. Repair can reduce score or distort distributions.</li><li>Model evaluation needs actual labels and predictions; no automatic retraining or data deletion.</li></ul>')}
function modelEvidence(m){
 let out="";
 if(m.task==="classification"){
  out+='<div class="kpis" style="margin-top:16px">'+kpi("Correct predictions",fmt(m.correct_predictions),fmt(m.rows_used)+" evaluated pairs","✓")+kpi("Majority baseline",pct(m.majority_baseline*100),"Predict the most frequent actual class","▥")+kpi("Actual classes",fmt(m.actual_classes),"Ground-truth classes","◎")+kpi("Predicted classes",fmt(m.predicted_classes),"Prediction classes","⇄")+'</div>';
  if(m.warnings?.length)out+='<div class="callout">'+m.warnings.map(esc).join(" · ")+'</div>';
  if(m.confusion){
   const {labels,matrix}=m.confusion;const mx=Math.max(1,...matrix.flat());
   out+=card("Confusion matrix","Rows = actual class · columns = predicted class · counts",'<div class="matrix-scroll">'+table(["Actual / Predicted",...labels],matrix.map((r,i)=>[esc(labels[i]),...r.map((n,j)=>'<div class="matrix-cell" style="background:rgba('+(i===j?"20,157,132":"207,76,96")+','+(.10+.7*n/mx)+');color:'+(n/mx>.65?"white":"#14243b")+'">'+fmt(n)+'</div>')]))+'</div>')+
   '<div style="height:16px"></div>'+tableCard("Class-level metrics","Unweighted macro average is computed over classes.",["Class","Precision","Recall","F1","Support"],m.per_class.map(x=>[esc(x.label),perf(x.precision),perf(x.recall),perf(x.f1),fmt(x.support)]));
  }
 }else if(m.residual_summary){
  out+='<div class="grid2">'+card("Residual summary","Actual minus predicted values",Object.entries(m.residual_summary).map(([k,v])=>'<div class="metricline"><span>'+esc(k)+'</span><b>'+fmt(v)+'</b></div>').join(""))+card("Prediction sample","Up to 120 complete pairs, sampled with a fixed seed.",table(["Actual","Predicted"],m.sample_pairs.slice(0,12).map(x=>[fmt(x.actual),fmt(x.predicted)])))+'</div>';
 }
 return out;
}
function ruleStatus(message,error=false){const el=$("ruleStatus");el.textContent=message;el.classList.toggle("rule-error",error)}
function addRuleRow(col="",rule={}){
 const option=(n)=>'<option value="'+n+'" '+((rule.type||"")==n?"selected":"")+'>'+({numeric:"Numeric",categorical:"Categorical",datetime:"Datetime","":"Infer type"}[n])+'</option>';
 $("ruleRows").insertAdjacentHTML("beforeend",'<div class="rule-row"><div class="rule-top"><label>Column name<input data-rule="column" value="'+esc(col)+'" placeholder="e.g. age"></label><button type="button" data-remove-rule class="danger-button" aria-label="Remove column rule">Remove</button></div><div class="three-inputs"><label>Type<select data-rule="type">'+["","numeric","categorical","datetime"].map(option).join("")+'</select></label><label>Minimum<input data-rule="min" type="number" step="any" value="'+esc(rule.min??"")+'"></label><label>Maximum<input data-rule="max" type="number" step="any" value="'+esc(rule.max??"")+'"></label></div><label>Allowed values (JSON array)<input data-rule="allowed" value="'+esc(rule.allowed===undefined?"":JSON.stringify(rule.allowed))+'" placeholder="[0,1] or [&quot;Basic&quot;,&quot;Plus&quot;]"></label><label>Freshness limit in hours<input data-rule="timeliness_hours" type="number" min="0.001" step="any" value="'+esc(rule.timeliness_hours??"")+'" placeholder="Optional for timestamps"></label><div class="rule-checks">'+["required","unique","trim"].map(k=>'<label><input type="checkbox" data-rule="'+k+'" '+(rule[k]?"checked":"")+'> '+({required:"Required",unique:"Unique key",trim:"Trim whitespace"}[k])+'</label>').join("")+'</div></div>');
}
function loadRuleBuilder(){
 try{
  const rules=JSON.parse($("rulesJSON").value||"{}");
  if(!rules||typeof rules!=="object"||Array.isArray(rules))throw Error("Rules must be a JSON object.");
  for(const [k,v] of Object.entries(rules))if(!v||typeof v!=="object"||Array.isArray(v))throw Error("Each column needs a rule object.");
  $("ruleRows").innerHTML="";Object.entries(rules).forEach(([k,v])=>addRuleRow(k,v));
  ruleStatus("Loaded "+Object.keys(rules).length+" column rules. Edit and apply builder to JSON.");
 }catch(e){ruleStatus(e.message,true)}
}
function writeRuleJSON(){
 try{
  const rules=Object.create(null);
  for(const row of $("ruleRows").querySelectorAll(".rule-row")){
   const field=k=>row.querySelector('[data-rule="'+k+'"]');
   const key=field("column").value.trim();if(!key)throw Error("Enter each column name.");
   if(Object.hasOwn(rules,key))throw Error("Duplicate rule for "+key);
   const rule={};
   if(field("type").value)rule.type=field("type").value;
   for(const k of ["min","max","timeliness_hours"])if(field(k).value!==""){
    const n=Number(field(k).value);if(!Number.isFinite(n)||(k==="timeliness_hours"&&n<=0))throw Error("Invalid "+k+" for "+key);rule[k]=n;
   }
   if(rule.min!==undefined&&rule.max!==undefined&&rule.min>rule.max)throw Error("Minimum exceeds maximum for "+key);
   const allowed=field("allowed").value.trim();if(allowed){const a=JSON.parse(allowed);if(!Array.isArray(a)||a.some(v=>v!==null&&typeof v==="object"))throw Error("Allowed values must be a flat JSON array.");rule.allowed=a}
   for(const k of ["required","unique","trim"])if(field(k).checked)rule[k]=true;
   rules[key]=rule;
  }
  $("rulesJSON").value=JSON.stringify(rules,null,2);ruleStatus("Applied "+Object.keys(rules).length+" rules to the JSON used by the scan.");
 }catch(e){ruleStatus(e.message,true)}
}
const pages={overview:home,profile,quality:qualityPage,drift:driftPage,anomaly:anomalyPage,repair:repairPage,models:modelPage,lab:labPage,history:historyPage,settings:settingsPage};
function render(){
 $("crumb").textContent=names[page];document.querySelectorAll("#nav button").forEach(b=>b.classList.toggle("active",b.dataset.page===page));$("alertCount").textContent=S?.alerts.length||0;
 const needs=["profile","quality","drift","anomaly","repair","models"].includes(page);
 $("page").innerHTML=busy?'<div class="loading"><div class="spinner"></div> '+esc(busy)+'</div>':needs&&!S?heading(names[page],"Run a dataset scan to begin.")+requireScan():pages[page]();
}
function go(p){page=p;showNotice("");document.querySelector(".sidebar").classList.remove("open");render();window.scrollTo({top:0,behavior:"instant"});if(p==="history")fetchHistory()}
async function fetchHistory(){try{hist=await api("/api/history");if(page==="history")render()}catch(e){showNotice(e.message,"error")}}
function setScan(s){S=s;rep=null;model=null;modelParams=null;feature=null;profileCol=null;qualityFilter="";page="overview";hist=null;showNotice("Analysis complete. Review findings and export your report.","success")}
async function runDemo(){if(busy)return;busy="Analyzing the seeded sample datasets…";render();try{setScan(await api("/api/demo",{method:"POST"}))}catch(e){showNotice(e.message,"error")}finally{busy=false;render()}}
function openScan(){$("scanDialog").showModal()}
function openAlerts(){$("alertBody").innerHTML=S?alerts(S.alerts):'<p class="small">Run a scan to view alerts.</p>';$("alertDialog").showModal()}
async function runLab(){if(busy)return;busy="Training the model and evaluating each corruption level…";render();try{lab=await api("/api/experiment?dataset="+encodeURIComponent(labDataset),{method:"POST"});showNotice("Controlled experiment completed.","success")}catch(e){showNotice(e.message,"error")}finally{busy=false;render()}}
function downloadJSON(obj,name){const blob=new Blob([JSON.stringify(obj,null,2)],{type:"application/json"}),u=URL.createObjectURL(blob),a=document.createElement("a");a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),300)}
document.addEventListener("click",e=>{
 const b=e.target.closest("button");if(!b)return;
 if(b.id==="addRule"){addRuleRow();return}
 if(b.id==="loadRules"){loadRuleBuilder();return}
 if(b.id==="generateRules"){writeRuleJSON();return}
 if(b.id==="demoRules"){api("/api/samples/rules").then(r=>{$("rulesJSON").value=JSON.stringify(r,null,2);loadRuleBuilder()}).catch(err=>ruleStatus(err.message,true));return}
 if(b.dataset.removeRule!==undefined){b.closest(".rule-row").remove();return}
 if(b.dataset.page){go(b.dataset.page);return}
 if(b.hasAttribute("data-close")){b.closest("dialog").close();return}
 const id=b.id;
 if(["newScanBtn","heroUpload","emptyScan"].includes(id))openScan();
 else if(["heroDemo","emptyDemo"].includes(id))runDemo();
 else if(["alertsBtn","showAlerts"].includes(id))openAlerts();
 else if(["runLab","emptyLab"].includes(id))runLab();
 else if(id==="exportLab"&&lab)downloadJSON(lab,"datadoctor_"+labDataset+"_experiment.json");
 else if(id==="exportModel"&&model)downloadJSON(model,"datadoctor_model_metrics.json");
 else if(id==="refreshHistory")fetchHistory();
 else if(id==="mobileMenu")document.querySelector(".sidebar").classList.toggle("open");
 else if(id==="clearHistory"&&confirm("Delete all DataDoctor aggregate scan history and cached scans?")){api("/api/history",{method:"DELETE"}).then(()=>{S=null;hist=[];rep=null;model=null;render();showNotice("Local scan history cleared.","success")}).catch(e=>showNotice(e.message,"error"))}
});
document.addEventListener("input",e=>{if(e.target.id==="qualitySearch"){qualityFilter=e.target.value;const q=S.quality.issues.filter(x=>[x.column,x.code,x.message,x.severity].join(" ").toLowerCase().includes(qualityFilter.toLowerCase()));$("qualityResults").innerHTML=qualityTable(q)}});
document.addEventListener("change",e=>{if(e.target.id==="labDataset"){labDataset=e.target.value;lab=null;render()}if(e.target.id==="profileSelect"){profileCol=e.target.value;render()}if(e.target.id==="driftSelect"){feature=e.target.value;render()}});
document.addEventListener("submit",async e=>{
 const f=e.target;if(!["scanForm","repairForm","modelForm","driftForm"].includes(f.id))return;e.preventDefault();if(busy)return;
 let data=new FormData(f),btn=f.querySelector('button[type="submit"]');if(btn)btn.disabled=true;
 try{
  if(f.id==="scanForm"){
    $("scanDialog").close();busy="Scanning file and fitting anomaly detectors…";render();const s=await api("/api/scan",{method:"POST",body:data});setScan(s);f.reset();$("ruleRows").innerHTML="";$("ruleStatus").textContent="";
  }else if(f.id==="driftForm"){
    const cfg=Object.fromEntries([...data].map(([k,v])=>[k,Number(v)]));
    busy="Re-evaluating drift thresholds…";render();
    setScan(await api("/api/scan/"+S.id+"/rescan",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(cfg)}));page="drift";
  }else if(f.id==="repairForm"){
    const selected=data.getAll("repair").map(i=>S.suggestions[Number(i)]);if(!selected.length)throw Error("Select at least one operation.");
    rep=await api("/api/scan/"+S.id+"/repair",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(selected)});showNotice("Repair applied to a separate copy.","success");
  }else{
    const payload=Object.fromEntries(data);modelParams=payload;model=await api("/api/scan/"+S.id+"/monitor",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});showNotice("Model evaluation completed.","success")
  }
 }catch(err){showNotice(err.message,"error")}finally{busy=false;render();if(btn)btn.disabled=false}
});
api("/api/health").then(r=>$("engineStatus").textContent="Online").catch(()=>$("engineStatus").textContent="Offline");render();
