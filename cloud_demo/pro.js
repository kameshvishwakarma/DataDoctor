// DataDoctor v4 modules. All dataset operations use the bounded session RPC.
Object.assign(names,{pipelines:"Cleaning pipelines",assistant:"Data assistant",eda:"Exploratory analysis",monitor:"Monitoring center"});
let proScan=null,proRecipeText="",proPipeline=null,proPreview=null,proPreviewText="",proEda=null,proDist=null,proScatter=null,proTarget=null,proChat=[],proMonitor=null,proRecovery=null;
function proReset(){
 proScan=null;proRecipeText="";proPipeline=null;proPreview=null;proPreviewText="";proEda=null;proDist=null;proScatter=null;proTarget=null;proChat=[];proMonitor=null;proRecovery=null;
}
const oldAdvReset=advReset;advReset=function(){oldAdvReset();proReset();};
const oldSetScan=setScan;setScan=function(s){proReset();oldSetScan(s);if(s.monitoring?.alerts?.length)showNotice("Analysis complete. "+s.monitoring.alerts.length+" monitoring thresholds exceeded; review Monitoring center.","success");};
const proJsonText=r=>JSON.stringify(r,null,2);
const proHeading=(t,d)=>heading(t,d)+(!S?requireScan():dataset());
function proSelect(options,selected){return options.map(c=>'<option value="'+esc(c)+'" '+(c===selected?"selected":"")+'>'+esc(c)+'</option>').join("");}
function pipePage(){
 if(!S)return proHeading("Cleaning pipelines","Review, reuse and export named-by-file cleaning recipes.");
 if(!proPipeline||proScan!==S.id)return proHeading("Cleaning pipelines","Preparing recipe controls…")+empty("Load pipeline","Use the current Cleaning studio recipe.",advButton("Load pipeline","proPipeRefresh"));
 const v=proPipeline;
 return heading("Cleaning pipelines","Run a reusable data-preparation workflow against the original dataset.",link("↓ Current studio recipe","/api/v4/pipeline/export"))+dataset()+
 '<div class="grid2">'+card("Build your pipeline","Use the current studio recipe, import a recipe JSON, or select suggested operations.",
 '<div class="actions">'+advButton("Use studio recipe","proUseStudio")+advButton("Clear editor","proClearRecipe")+'</div><label>Import recipe JSON<input type="file" accept=".json" id="proImportRecipe"></label>'+
 '<form id="proCandidates"><div class="pro-candidates">'+(v.candidates.length?v.candidates.map((c,i)=>'<label class="checkline"><input type="checkbox" name="candidate" value="'+i+'"><span><b>'+esc(c.title)+'</b><br><span class="small">'+esc(c.evidence)+'</span></span></label>').join(""):'<p class="small">No suggested operations; use Cleaning studio to create your own.</p>')+'</div><button type="submit" class="secondary">Add selected operations</button></form>')+
 card("Recipe editor","Version 1 JSON. Execute operations in order; up to 16. Nothing changes until you apply.",
 '<form id="proPreviewForm"><label>Pipeline recipe<textarea rows="14" maxlength="20000" id="proRecipe" name="recipe" spellcheck="false">'+esc(proRecipeText)+'</textarea></label><div class="actions"><button class="primary" type="submit">Preview pipeline</button>'+advButton("Apply reviewed pipeline","proApplyPipeline",!!proPreview&&proPreviewText===proRecipeText)+advButton("Download recipe JSON","proDownloadRecipe",!!proPreview&&proPreviewText===proRecipeText)+'</div></form>')+'</div>'+
 (proPreview?'<div class="kpis">'+advMetric("Rows",proPreview.original.rows,proPreview.working.rows)+advMetric("Missing cells",proPreview.original.missing,proPreview.working.missing)+advMetric("Duplicates",proPreview.original.duplicates,proPreview.working.duplicates)+advMetric("Columns",proPreview.original.columns,proPreview.working.columns)+'</div>'+
 tableCard("Execution preview","Validated against the current source; apply only after reviewing changes.",["Step","Operation","Column","Changes","Detail"],proPreview.audit.map((a,i)=>[fmt(i+1),esc(advOps[a.operation]||a.operation),esc(a.column),fmt(a.count),esc(a.detail)]))+
 '<div class="grid2">'+card("Original preview","First 12 source positions",advPreview(proPreview,false))+card("Candidate output","Changed cells highlighted",advPreview(proPreview,true))+'</div>':empty("No preview yet","Build a recipe and preview to validate the complete sequence before applying it."))+
 '<div class="callout">Save the applied recipe to My workspace if signed in, or download its JSON for reuse on a compatible dataset. Pipeline execution never modifies the uploaded source.</div>';
}
function assistantPage(){
 if(!S)return proHeading("Data assistant","Ask questions about a scanned dataset.");
 return heading("Data assistant","Ask plain-language questions; local NLP routes them to measured dataset facts.")+dataset()+
 '<div class="callout">Uses TF-IDF and cosine similarity, not a generative LLM. Supports quality, missingness, duplicates, drift, anomalies, cleaning, summaries, correlations and class imbalance. No external API.</div>'+
 card("Ask a question","Select a column for specific statistics or class balance.",
 '<form id="proAskForm"><div class="two-inputs"><label>Column (optional)<select name="column"><option value="">Whole dataset</option>'+proSelect(S.profile?.columns?.map(p=>p.name)||proEda?.columns||Object.keys(S.rules||{}))+'</select></label><label>Question<input name="question" required maxlength="400" placeholder="Which columns have missing values?"></label></div><div class="actions"><button class="primary" type="submit">Ask assistant</button>'+advButton("Clear conversation","proClearChat")+'</div></form><div class="pro-prompts">'+["How many missing values?","Why is data quality low?","Which features drifted?","How should I clean the data?","Which columns are correlated?"].map(q=>'<button class="secondary" data-pro-question="'+esc(q)+'">'+esc(q)+'</button>').join("")+'</div>')+
 (proChat.length?'<div class="pro-chat">'+proChat.map(a=>'<section class="card"><div class="pro-question">'+esc(a.question)+'</div><h3>DataDoctor assistant</h3><p>'+esc(a.answer)+'</p>'+(a.facts.length?table(["Evidence","Result"],a.facts.map(f=>[esc(f.label),esc(f.value)])):"")+(a.suggestion?'<p class="callout">'+esc(a.suggestion)+'</p>':"")+'</section>').join("")+'</div>':empty("Ask about your data","Choose a suggested question or type your own. Answers are grounded in the current scan."));
}
function proBox(v){
 if(v.min==null)return '<p class="small">No valid numeric observations.</p>';
 const width=v.max-v.min,p=x=>width?clamp((x-v.min)/width*100):50;
 return '<div class="pro-boxplot" role="img" aria-label="Box plot: minimum '+esc(v.min)+', Q1 '+esc(v.q1)+', median '+esc(v.median)+', Q3 '+esc(v.q3)+', maximum '+esc(v.max)+'"><div class="pro-whisker" style="left:'+p(v.min)+'%;width:'+Math.max(.4,p(v.max)-p(v.min))+'%"></div><div class="pro-box" style="left:'+p(v.q1)+'%;width:'+Math.max(.6,p(v.q3)-p(v.q1))+'%"></div><div class="pro-median" style="left:'+p(v.median)+'%"></div></div><div class="pro-axis"><span>'+fmt(v.min)+'</span><span>Median '+fmt(v.median)+'</span><span>'+fmt(v.max)+'</span></div>';
}
function proScatterChart(v){
 if(!v.points.length)return '<p class="small">No complete numeric pairs.</p>';
 const xs=v.points.map(p=>p[0]),ys=v.points.map(p=>p[1]),xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys),pos=(a,min,max)=>min===max?50:clamp((a-min)/(max-min)*100);
 return '<div class="pro-scatter"><div class="pro-ylabel">'+esc(v.y)+'</div><div><div class="pro-yends"><span>'+fmt(ymax)+'</span><span>'+fmt(ymin)+'</span></div><div class="pro-plot" role="img" aria-label="Scatter plot of '+esc(v.x)+' and '+esc(v.y)+'">'+v.points.map(p=>'<i class="pro-dot" title="'+esc(v.x)+': '+fmt(p[0])+'; '+esc(v.y)+': '+fmt(p[1])+'" style="left:'+pos(p[0],xmin,xmax)+'%;bottom:'+pos(p[1],ymin,ymax)+'%"></i>').join("")+'</div><div class="pro-axis"><span>'+fmt(xmin)+'</span><span>'+esc(v.x)+'</span><span>'+fmt(xmax)+'</span></div></div></div>';
}
function edaPage(){
 if(!S)return proHeading("Exploratory analysis","Explore distributions, relationships and target imbalance.");
 const e=proEda;
 if(!e||proScan!==S.id)return proHeading("Exploratory analysis","Computing statistics…")+empty("Loading EDA","Analyze the current dataset.",advButton("Refresh","proEdaRefresh"));
 const c=e.correlation;
 const heat=c.columns.length?'<div class="matrix-scroll"><table class="pro-heat"><thead><tr><th>Feature</th>'+c.columns.map(x=>'<th>'+esc(x)+'</th>').join("")+'</tr></thead><tbody>'+c.columns.map((x,i)=>'<tr><th>'+esc(x)+'</th>'+c.values[i].map((r,j)=>'<td title="Complete pairs: '+fmt(c.counts[i][j])+'" style="'+(r==null?"":'background:hsla('+(r<0?7:205)+',80%,50%,'+(Math.min(1,Math.abs(r)*.63+.05))+');color:var(--ink)')+'">'+(r==null?"—":Number(r).toFixed(2))+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>':'<p class="small">No eligible numeric columns.</p>';
 const d=proDist;
 return heading("Exploratory analysis","Profile the original dataset before modeling.",link("↓ EDA JSON","/api/v4/eda/report"))+dataset()+
 '<div class="kpis">'+kpi("Rows",fmt(e.metrics.rows),"Original data","▤")+kpi("Numeric columns",fmt(e.numeric.length),"Inferred numeric","▥")+kpi("Missing cells",fmt(e.metrics.missing),"Across all columns","!")+kpi("Exact duplicates",fmt(e.metrics.duplicates),"After first occurrence","⇄")+'</div>'+
 '<div class="grid2">'+card("Feature distribution","Choose a column to view its descriptive statistics and histogram or frequency chart.",
 '<form id="proDistributionForm"><label>Feature<select name="column">'+proSelect(e.columns,d?.column)+'</select></label><button class="secondary" type="submit">Analyze feature</button></form>'+
 (d?'<div class="pro-statgrid">'+Object.entries(d).filter(([k,v])=>!["column","type","histogram","categories","other"].includes(k)&&typeof v!=="object").map(([k,v])=>'<div><span>'+esc(k.replaceAll("_"," "))+'</span><b>'+fmt(v)+'</b></div>').join("")+'</div>'+
 (d.type==="numeric"?chart(d.histogram)+proBox(d):chart([...(d.categories||[]),...(d.other?[{label:"Other",count:d.other}]:[])])):'<p class="small">Choose a feature above.</p>'))+
 card("Scatter plot","Pearson r from all complete pairs; reproducible display sample of up to 600 points.",
 e.numeric.length>=2?'<form id="proScatterForm"><div class="two-inputs"><label>X axis<select name="x">'+proSelect(e.numeric,proScatter?.x||e.numeric[0])+'</select></label><label>Y axis<select name="y">'+proSelect(e.numeric,proScatter?.y||e.numeric[1])+'</select></label></div><button type="submit" class="secondary">Plot relationship</button></form>'+
 (proScatter?'<p class="small">Pearson r: <b>'+fmt(proScatter.pearson)+'</b> · '+fmt(proScatter.pairs)+' complete pairs</p>'+proScatterChart(proScatter):'<p class="small">Choose two numeric columns.</p>'):'<p class="small">At least two numeric columns are needed.</p>')+'</div>'+
 card("Correlation heatmap","Pearson r, pairwise-complete values. First 12 non-ID numeric features. Hover to see sample size. Correlation does not establish causation.",heat)+
 card("Target and feature associations","Univariate screening only, not predictive performance or causal importance. Do feature selection on training data.",
 '<form id="proTargetForm"><div class="two-inputs"><label>Target<select name="target">'+proSelect(e.columns,proTarget?.target)+'</select></label><label>Task<select name="task"><option value="auto">Infer</option><option value="categorical" '+(proTarget?.task==="classification"?"selected":"")+'>Classification</option><option value="numeric" '+(proTarget?.task==="regression"?"selected":"")+'>Regression</option></select></label></div><button class="secondary" type="submit">Analyze target</button></form>'+
 (proTarget?'<p class="small">Missing target values: '+fmt(proTarget.missing)+' · '+esc(proTarget.task)+'</p>'+
 (proTarget.classes.length?chart(proTarget.classes):"")+table(["Feature","Method","Effect","Pairs"],proTarget.associations.map(a=>[esc(a.column),esc(a.method),fmt(a.effect),fmt(a.pairs)])):""))+
 tableCard("Column statistics","Computed over all accepted rows; missingness and distinct values are observed counts.",["Column","Type","Missing","Distinct","Mean","Median","Std","Min","Max"],e.summaries.map(d=>[esc(d.column),esc(d.type),fmt(d.missing),fmt(d.unique),fmt(d.mean),fmt(d.median),fmt(d.std),fmt(d.min),fmt(d.max)]));
}
function monitorPage(){
 const v=proMonitor;
 if(!v)return heading("Monitoring center","Threshold-based quality and drift monitoring")+empty("Load monitoring","Review the current session history.",advButton("Refresh","proMonitorRefresh"));
 const p=v.policy,records=v.records,latest=records[0];
 return heading("Monitoring center","Threshold policy is evaluated against aggregate scan history.",link("↓ Monitoring JSON","/api/v4/monitor/report"))+
 '<div class="kpis">'+kpi("Scans",fmt(records.length),v.account?"Account history":"Session history","▤")+kpi("Latest alerts",fmt(latest?.alerts.length||0),"Current policy","!")+kpi("Latest health",fmt(latest?.health),"Score out of 100","✓")+kpi("Latest drift",fmt(latest?.drift),"Reference dependent","⇄")+'</div>'+
 '<div class="grid2">'+card("Alert thresholds",v.account?"Saved to your configured account database.":"Guest thresholds reset with the browser session.",
 '<form id="proMonitorForm"><div class="two-inputs">'+Object.entries({"min_health":"Minimum health (0–100)","max_affected_pct":"Maximum affected rows (%)","max_drift":"Maximum drifted features","max_anomaly_pct":"Maximum anomaly rows (%)"}).map(([k,label])=>'<label>'+esc(label)+'<input name="'+k+'" type="number" min="0" max="100" step="'+(k==="max_drift"?"1":".1")+'" required value="'+esc(p[k])+'"></label>').join("")+'</div><button type="submit" class="primary">Save and evaluate policy</button></form>')+
 card("Latest scan alerts",latest?latest.dataset:"No completed normal scans",latest?(latest.alerts.length?latest.alerts.map(a=>'<div class="alertline"><i class="severity-dot high"></i><div><b>'+esc(a.name)+'</b><p>Observed '+fmt(a.value)+' · threshold '+esc(a.operator)+' '+fmt(a.threshold)+'</p></div></div>').join(""):empty("No thresholds exceeded","Review individual quality findings as well.")):empty("No scans","Run a normal dataset scan."))+'</div>'+
 (records.length?'<div class="grid2">'+card("Recent health scores","Latest 12 scans · fixed 0–100 scale; datasets and validation coverage may differ.",chart(records.slice(0,12).reverse().map((r,i)=>({label:new Date(r.created_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}),count:r.health})),false,["Health"],100))+card("Affected-row rates","Same scans · percent of rows with quality findings.",chart(records.slice(0,12).reverse().map(r=>({label:new Date(r.created_at).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}),count:r.affected_pct})),false,["Affected"],100))+'</div>':"")+
 tableCard("Quality monitoring history","Recomputed against today's selected policy, not a historical event log.",["Dataset","Time","Rows","Health","Affected %","Drift","Anomaly %","Alerts"],records.map(r=>[esc(r.dataset),esc(new Date(r.created_at).toLocaleString()),fmt(r.rows),fmt(r.health),fmt(r.affected_pct),fmt(r.drift),fmt(r.anomaly_pct),badge(String(r.alerts.length),r.alerts.length?"warn":"good")]))+
 card("Scheduled monitoring","Cloud demo evaluates on each new scan. It does not retain raw data or run background jobs while asleep.",
 '<p>Run the local watcher against a file and optional reference, with a configurable interval and optional SMTP alert delivery.</p><pre class="pro-command">python monitor_cli.py current.csv --reference reference.csv --watch-seconds 300</pre>'+link("Scheduling & email setup","https://github.com/kameshvishwakarma/DataDoctor/blob/main/docs/V4_OPERATIONS.md"));
}
const originalAccountPage=accountPage;
function proAccountPage(){
 const base=originalAccountPage();
 if(!advAccount)return base;
 if(!advAccount.username)return base+card("Recover account","Use the one-time recovery code created earlier in your workspace. Email recovery is not configured.",
 '<form id="proResetPassword"><label>Username<input name="username" required maxlength="32"></label><label>Recovery code<input name="code" type="password" required autocomplete="off" maxlength="64"></label><label>New password<input name="new_password" type="password" autocomplete="new-password" minlength="12" maxlength="128" required></label><button type="submit" class="secondary">Reset password</button></form>');
 return base+'<div class="grid2">'+card("Password and recovery","Create a one-time recovery code and store it privately. Generating a new code invalidates the previous one.",
 '<form id="proRecoveryForm"><label>Current password<input type="password" name="password" autocomplete="off" minlength="12" maxlength="128" required></label><button class="secondary" type="submit">Generate recovery code</button></form>'+
 (proRecovery?'<div class="notice success" role="status"><b>Copy this code now. It will not be shown again after you leave this page.</b><pre class="pro-recovery">'+esc(proRecovery)+'</pre>'+advButton("Hide code","proHideRecovery")+'</div>':""))+
 card("Change password","Changing the password invalidates previously issued recovery codes and other authenticated sessions.",
 '<form id="proChangePassword"><label>Current password<input type="password" name="password" minlength="12" maxlength="128" autocomplete="off" required></label><label>New password<input type="password" name="new_password" minlength="12" maxlength="128" autocomplete="new-password" required></label><button class="secondary" type="submit">Change password</button></form>')+'</div>';
}
const originalLargePage=largePage;
function proLargePage(){return originalLargePage()+card("Local big-data mode","Process larger CSV files on your machine with a disk-backed exact-row index. Local cap: 10 million rows / 100 million cells; no full ML inference.",
 '<p>CSV → CSV or Parquet; output is a new file. Disk capacity and processing time determine practical limits.</p><pre class="pro-command">python cloud_demo/bigdata.py input.csv cleaned.parquet --trim --deduplicate --fill Unknown</pre>'+link("Local big-data instructions","https://github.com/kameshvishwakarma/DataDoctor/blob/main/docs/V4_OPERATIONS.md"));}
Object.assign(pages,{pipelines:pipePage,assistant:assistantPage,eda:edaPage,monitor:monitorPage,workspace:proAccountPage,large:proLargePage});
async function proLoad(which){
 try{
  const id=S?.id;
  if(which==="pipelines"&&S){
   const v=await api("/api/v4/pipeline");
   if(S?.id!==id)return;
   if(proScan!==id||!proPipeline)proRecipeText=proJsonText(v.recipe);
   proScan=id;proPipeline=v;
  }
  if(which==="eda"&&S){
   const v=await api("/api/v4/eda");if(S?.id!==id)return;
   proScan=id;proEda=v;
   if(which==="eda"&&!proDist&&v.columns.length)proDist=await advPost("/api/v4/eda/distribution",{column:v.columns[0]});
  }
  if(which==="monitor")proMonitor=await api("/api/v4/monitor");
  if(page===which)render();
 }catch(err){showNotice(err.message,"error");}
}
function proEdit(text){proRecipeText=text;proPreview=null;proPreviewText="";}
async function proAsk(question,column){
 await advTask("Computing answer…",async()=>{const a=await advPost("/api/v4/assistant",{question,column:column||""});proChat=[a,...proChat].slice(0,12);});
}
document.addEventListener("click",e=>{
 const b=e.target.closest("button");if(!b)return;
 if(b.dataset.page){
   if(b.dataset.page!=="workspace")proRecovery=null;
   if(["pipelines","eda","assistant","monitor"].includes(b.dataset.page))proLoad(b.dataset.page);
 }
 if(b.id==="proPipeRefresh")proLoad("pipelines");
 if(b.id==="proEdaRefresh")proLoad("eda");
 if(b.id==="proMonitorRefresh")proLoad("monitor");
 if(b.id==="proUseStudio") {proEdit(proJsonText(proPipeline.recipe));render();}
 if(b.id==="proClearRecipe"){proEdit(proJsonText({version:1,steps:[]}));render();}
 if(b.id==="proApplyPipeline" && proPreview && proPreviewText===proRecipeText && confirm("Apply this reviewed pipeline to a new working copy? The original remains unchanged.")){
  advTask("Applying pipeline…",async()=>{advStudio=await advPost("/api/v4/pipeline/apply",{recipe:JSON.parse(proRecipeText),confirm:true});advScan=S.id;proPipeline.recipe=JSON.parse(proRecipeText);page="studio";showNotice("Pipeline applied. Review and download the working copy.","success");});
 }
 if(b.id==="proDownloadRecipe"&&proPreview&&proPreviewText===proRecipeText)downloadJSON(JSON.parse(proRecipeText),"datadoctor_pipeline.json");
 if(b.dataset.proQuestion)proAsk(b.dataset.proQuestion,$("proAskForm")?.elements.column.value);
 if(b.id==="proClearChat"){proChat=[];render();}
 if(b.id==="proHideRecovery"){proRecovery=null;render();}
 if(b.id==="proDark"){proTheme(!document.documentElement.classList.contains("pro-dark"));}
});
document.addEventListener("input",e=>{
 if(e.target.id==="proRecipe"){proEdit(e.target.value);const b=$("proApplyPipeline"),d=$("proDownloadRecipe");if(b)b.disabled=true;if(d)d.disabled=true;}
});
document.addEventListener("change",async e=>{
 if(e.target.id==="proImportRecipe"){
  const f=e.target.files[0];if(!f)return;
  if(f.size>20000){showNotice("Recipe file exceeds 20 KB.","error");return;}
  try{const parsed=JSON.parse(await f.text());proEdit(proJsonText(parsed));render();showNotice("Recipe loaded. Preview to validate.","success");}
  catch{showNotice("Invalid recipe JSON.","error");}
 }
});
document.addEventListener("submit",e=>{
 const f=e.target;if(!["proCandidates","proPreviewForm","proAskForm","proDistributionForm","proScatterForm","proTargetForm","proMonitorForm","proRecoveryForm","proChangePassword","proResetPassword"].includes(f.id))return;
 e.preventDefault();if(busy)return;
 const form=new FormData(f),data=Object.fromEntries(form);
 if(f.id==="proCandidates"){
  try{const r=JSON.parse(proRecipeText);if(r.version!==1||!Array.isArray(r.steps))throw Error("Invalid recipe JSON.");
   r.steps.push(...form.getAll("candidate").map(i=>proPipeline.candidates[Number(i)].step));
   if(r.steps.length>16)throw Error("At most 16 operations.");
   proEdit(proJsonText(r));render();
  }catch(err){showNotice(err.message,"error");}
 }
 if(f.id==="proPreviewForm"){
  proRecipeText=data.recipe;proPreview=null;proPreviewText="";
  advTask("Validating complete pipeline…",async()=>{let recipe;try{recipe=JSON.parse(proRecipeText);}catch{throw Error("Invalid recipe JSON.");}
    proPreview=await advPost("/api/v4/pipeline/preview",{recipe});proPreviewText=proRecipeText;showNotice("Preview ready. Review before applying.","success");});
 }
 if(f.id==="proAskForm")proAsk(data.question,data.column);
 if(f.id==="proDistributionForm")advTask("Calculating feature statistics…",async()=>{proDist=await advPost("/api/v4/eda/distribution",data);});
 if(f.id==="proScatterForm")advTask("Calculating numeric relationship…",async()=>{proScatter=await advPost("/api/v4/eda/scatter",data);});
 if(f.id==="proTargetForm")advTask("Analyzing target associations…",async()=>{proTarget=await advPost("/api/v4/eda/target",data);});
 if(f.id==="proMonitorForm")advTask("Evaluating thresholds…",async()=>{proMonitor=await advPost("/api/v4/monitor",data);showNotice("Policy updated.","success");});
 if(["proRecoveryForm","proChangePassword","proResetPassword"].includes(f.id)){
  const action={proRecoveryForm:"recovery",proChangePassword:"password",proResetPassword:"reset"}[f.id];
  proRecovery=null;for(const el of f.querySelectorAll('input[type=password]'))el.value="";
  advTask("Updating account security…",async()=>{
   try{const r=await advPost("/api/v4/account/"+action,data);
    if(action==="recovery"){proRecovery=r.code;showNotice("Recovery code created. Save it privately.","success");}
    else showNotice("Password updated. Use your new password.","success");
   }finally{for(const k of ["password","new_password","code"]){delete data[k];form.delete(k);}ddMessage("streamlit:setComponentValue",{value:null,dataType:"json"});}
  });
 }
});
function proTheme(dark){
 document.documentElement.classList.toggle("pro-dark",dark);
 const b=$("proDark");if(b){b.textContent=dark?"☀ Light":"☾ Dark";b.setAttribute("aria-pressed",String(dark));}
 try{localStorage.setItem("dd-theme",dark?"dark":"light");}catch{}
}
try{proTheme(localStorage.getItem("dd-theme")==="dark");}catch{}
