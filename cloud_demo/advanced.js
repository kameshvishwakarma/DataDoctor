// DataDoctor v3 workspace extensions; the original analysis pages remain intact.
names.studio="Cleaning studio";
names.large="Large CSV";
names.recommendations="Recommendations";
names.workspace="My workspace";
let advStudio=null,advScan=null,advRecommendations=null,advRecScan=null,
    advLarge=null,advAccount=null,advProjects=[],advHistory=[];
const advOps={
  drop_duplicates:"Remove exact duplicates",trim:"Trim whitespace",fill_mean:"Fill missing · mean",
  fill_median:"Fill missing · median",fill_mode:"Fill missing · mode",fill_value:"Fill missing · custom value",
  drop_missing:"Drop rows missing selected column",replace:"Replace exact value",numeric:"Convert to numeric",
  text:"Convert to text",datetime:"Convert to datetime (UTC)",rename:"Rename column",drop_column:"Drop column"
};
const advPost=(url,body={})=>api(url,{method:"POST",body:JSON.stringify(body)});
const advDelete=(url,body={})=>api(url,{method:"DELETE",body:JSON.stringify(body)});
function advReset(){
  S=null;rep=null;model=null;modelParams=null;hist=null;advStudio=null;advScan=null;
  advRecommendations=null;advRecScan=null;advLarge=null;
  if(ddDownloadUrl){URL.revokeObjectURL(ddDownloadUrl);ddDownloadUrl=null;}
}
function advButton(t,id,enabled=true,cls="secondary"){return '<button type="button" class="'+cls+'" id="'+id+'" '+(enabled?"":"disabled")+'>'+esc(t)+'</button>';}
function advMetric(label,before,after){return '<div class="card kpi"><div class="label">'+esc(label)+'</div><div class="value">'+fmt(after)+'</div><div class="meta">Original: '+fmt(before)+'</div></div>';}
function advPreview(v,working){
  const cols=working?v.after_cols:v.before_cols,rows=working?v.after:v.before;
  return table(["Row",...cols],rows.map(r=>[fmt(r.row),...(r.removed?
      cols.map((_,i)=>i===0?'<span class="pill bad">Removed</span>':'—'):
      r.values.map((x,i)=>'<span class="'+(working&&r.changed[i]?"dd-changed":"")+'">'+esc(x===null?"—":x)+'</span>'))]));
}
function studioPage(){
 if(!S)return heading("Cleaning studio","Create and review a reproducible, non-destructive data cleaning recipe.")+requireScan();
 if(!advStudio||advScan!==S.id)return heading("Cleaning studio","Loading current dataset preview…")+dataset()+empty("Preparing preview","Fetch the current dataset.",advButton("Load preview","studioRefresh"));
 const v=advStudio;
 const choices=Object.entries(advOps).map(([k,label])=>'<option value="'+esc(k)+'">'+esc(label)+'</option>').join("");
 return heading("Cleaning studio","Build a cleaning recipe, preview changes and export a new copy.",link("↓ Cleaned CSV","/api/studio/csv","primary")+link("↓ Recipe / audit","/api/studio/audit"))+dataset()+
 '<div class="kpis">'+advMetric("Rows",v.original.rows,v.working.rows)+advMetric("Columns",v.original.columns,v.working.columns)+advMetric("Missing cells",v.original.missing,v.working.missing)+advMetric("Exact duplicates",v.original.duplicates,v.working.duplicates)+'</div>'+
 card("Custom operation","Choose an operation explicitly. Conversion errors can become missing; source data never changes.",
 '<form id="studioForm"><div class="two-inputs"><label>Operation<select id="studioOp" name="op">'+choices+'</select></label><label id="studioColumnLabel">Column<select name="column" id="studioColumn">'+v.columns.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join("")+'</select></label></div><div class="two-inputs"><label id="studioValueLabel" hidden>Value<input name="value" id="studioValue" placeholder="JSON scalar, e.g. 25 or &quot;Unknown&quot;"></label><label id="studioReplacementLabel" hidden>Replacement (JSON scalar)<input name="replacement" id="studioReplacement" placeholder="e.g. &quot;New value&quot;"></label></div><div class="actions"><button type="submit" class="primary">Apply operation</button>'+advButton("Undo","studioUndo",v.steps.length>0)+advButton("Redo","studioRedo",v.can_redo)+advButton("Reset recipe","studioReset",v.steps.length>0||v.can_redo,"danger-button")+'</div></form>')+
 '<div class="grid2">'+card("Original preview","Row IDs are stable source positions.",advPreview(v,false))+card("Working preview","Green cells changed; removed rows are explicitly marked.",advPreview(v,true))+'</div>'+
 '<div class="card" style="padding:14px;margin-bottom:16px"><div class="actions">'+advButton("← Rows","studioRowPrev",v.row>0)+advButton("Rows →","studioRowNext",v.row+12<v.original.rows)+'<span class="small">Rows '+fmt(v.row+1)+'–'+fmt(Math.min(v.row+12,v.original.rows))+' of '+fmt(v.original.rows)+'</span>'+advButton("← Columns","studioColPrev",v.col>0)+advButton("Columns →","studioColNext",v.col+8<Math.max(v.original.columns,v.working.columns))+'<span class="small">Columns '+fmt(v.col+1)+'–'+fmt(Math.min(v.col+8,Math.max(v.original.columns,v.working.columns)))+'</span></div></div>'+
 tableCard("Recipe history",v.steps.length+" / 16 applied operations · undo/redo replays the recipe from the original.",["Step","Operation","Column","Changes","Detail"],v.audit.map((a,i)=>[fmt(i+1),esc(advOps[a.operation]||a.operation),esc(a.column),fmt(a.count),esc(a.detail)]))+
 '<div class="callout">Preview values are truncated to 120 characters; CSV exports contain full values. Review formula-like text before importing into spreadsheets. Data repair and Cleaning studio are separate working copies.</div>';
}
function studioFields(){
 const op=$("studioOp");if(!op)return;const k=op.value;
 $("studioColumnLabel").hidden=k==="drop_duplicates";$("studioColumn").disabled=k==="drop_duplicates";
 const needs=["fill_value","replace","rename"].includes(k);
 $("studioValueLabel").hidden=!needs;$("studioValue").disabled=!needs;
 $("studioValue").placeholder=k==="rename"?"Enter a new column name":'JSON scalar, e.g. 25 or "Unknown"';$("studioValue").required=needs;
 $("studioReplacementLabel").hidden=k!=="replace";$("studioReplacement").disabled=k!=="replace";$("studioReplacement").required=k==="replace";
}
function recommendationsPage(){
 if(!S)return heading("Recommendations","Evidence-based cleaning candidates and review prompts.")+requireScan();
 if(!advRecommendations||advRecScan!==S.id)return heading("Recommendations","Evidence-based cleaning candidates and review prompts.")+dataset()+empty("Preparing recommendations","Analyze the original columns and validation findings.",advButton("Refresh","recRefresh"));
 return heading("Recommendations","Explainable statistical heuristics — not generative AI and not proof of an error.",advButton("Refresh","recRefresh"))+dataset()+
 (advRecommendations.items.length?advRecommendations.items.map((item,i)=>card(item.title,item.evidence,'<p>'+esc(item.reason)+'</p><div class="actions">'+badge(item.risk==="review"?"Review required":"Candidate",item.risk==="review"?"warn":"good")+(item.step?'<button type="button" class="secondary" data-rec-index="'+i+'">Apply to studio</button>':'')+'</div>')).join(""):empty("No recommendations","No matching heuristics triggered. Review the dataset and your domain rules."));
}
function largePage(){
 const v=advLarge;
 return heading("Large CSV processing","Streaming CSV cleanup for larger files without a full dataframe.",v?link("↓ Cleaned CSV","/api/large/csv","primary"):"")+
 '<div class="callout">Up to 1,000,000 rows · 25 MiB input and output · 10 million cells · 100 columns. This is a streaming cleanup mode, not full ML anomaly/drift analysis. Free cloud resources may be lower in practice.</div>'+
 '<div class="grid2">'+card("Streaming configuration","UTF-8 CSV. The source is not modified. Starting a large upload replaces the normal active dataset.",
 '<form id="largeForm"><label>CSV file<input name="current" type="file" accept=".csv" required></label><label class="checkline"><input name="trim" type="checkbox"><span>Trim surrounding whitespace</span></label><label class="checkline"><input name="deduplicate" type="checkbox"><span>Remove duplicate rows after cleaning (SHA-256 row digests)</span></label><label class="checkline"><input name="drop_missing" type="checkbox"><span>Drop rows containing any missing value</span></label><label class="checkline"><input name="fill_missing" type="checkbox"><span>Fill missing cells with one text value</span></label><label>Fill value<input name="fill_value" placeholder="Unknown" maxlength="128"></label><label class="checkline"><input name="consent" type="checkbox" required><span>I confirm this file is non-confidential and may be processed on the hosted server.</span></label><div class="actions"><button type="submit" class="primary">Process large CSV</button>'+(v?advButton("Clear result","largeClear",true,"danger-button"):"")+'</div></form>')+
 card("Processing summary",v?String(v.dataset):"No file processed",v?
 '<div class="model-grid">'+advMetric("Rows",v.rows_in,v.rows_out)+advMetric("Missing cells",v.missing_before,v.missing_after)+'</div>'+
 Object.entries({"Columns":v.columns,"Trimmed cells":v.trimmed,"Filled cells":v.filled,"Rows dropped (missing)":v.dropped_missing,"Duplicate rows removed":v.duplicates_removed,"Output MiB":(v.csv_bytes/1048576).toFixed(2),"Processing seconds":v.seconds}).map(([k,n])=>'<div class="metricline"><span>'+esc(k)+'</span><b>'+fmt(n)+'</b></div>').join("")+
 '<div class="actions" style="margin-top:12px">'+link("↓ Cleaned CSV","/api/large/csv","primary")+'</div>':'<div class="emptybox">Select a CSV and cleaning operations to run a streaming job.</div>')+'</div>'+
 (v?tableCard("Column missingness","Counts before and after the selected operations.",["Column","Before","After"],v.column_stats.map(c=>[esc(c.column),fmt(c.missing_before),fmt(c.missing_after)])):"")+
 '<div class="callout">For larger byte sizes, run the local streaming CLI. CSV preserves text; review formula-like values before opening in spreadsheet applications.</div>';
}
function accountPage(){
 const a=advAccount;
 if(!a)return heading("My workspace","Sign in to save recipes and aggregate scan history.")+empty("Loading workspace","Check the account service.",advButton("Refresh","workspaceRefresh"));
 const storage='<div class="callout"><strong>Storage:</strong> '+esc(a.storage)+'. '+(a.ephemeral?'Free-host accounts, saved recipes and summaries may disappear after a deployment restart.':'Retention depends on the configured database.')+' Raw datasets are not stored in accounts. Use only non-confidential files.</div>';
 if(!a.username)return heading("My workspace","Optional account; guest scans and cleaning remain available.")+storage+
 '<div class="grid2">'+card("Account","Use a unique username and password; do not reuse an important password.",'<form id="accountForm"><label>Action<select name="action"><option value="login">Sign in</option><option value="register">Create account</option></select></label><label>Username<input name="username" autocomplete="username" pattern="[A-Za-z0-9_.-]{4,32}" required maxlength="32"></label><label>Password<input type="password" name="password" autocomplete="off" minlength="12" maxlength="128" required></label><label class="checkline"><input type="checkbox" name="consent" required><span>I understand the database stores my username, password hash, aggregate scan summaries and explicitly saved recipes. Signing in replaces this guest session data.</span></label><button type="submit" class="primary">Continue</button></form>')+
 card("Personal projects","Your recipes belong to your account.",'<p>After signing in, scan a dataset and use Cleaning studio. Save the recipe with its scan summary, then upload a compatible dataset to restore the recipe.</p><p>Raw rows are never saved in account storage.</p>')+'</div>';
 const projects=advProjects.map(p=>[esc(p.name),esc(p.summary.dataset),fmt(p.summary.rows),fmt(p.steps),esc(new Date(p.created).toLocaleString()),'<button class="secondary" data-project-restore="'+esc(p.id)+'" '+(!S?"disabled":"")+'>Restore recipe</button> <button class="danger-button" data-project-delete="'+esc(p.id)+'">Delete</button>']);
 return heading("My workspace","Signed in as "+a.username,advButton("Sign out","workspaceLogout",true,"secondary"))+storage+
 (a.history_warning?'<div class="notice error">A summary could not be persisted. Your scan still completed.</div>':'')+
 card("Save current project","Stores the recipe and aggregate summary only; re-upload a compatible dataset to restore it.",S?
 '<form id="saveProjectForm"><label>Project name<input name="name" maxlength="80" required placeholder="e.g. Customer data preparation"></label><label class="checkline"><input type="checkbox" name="consent" required><span>Save non-confidential recipe values and summary to my account.</span></label><button class="primary" type="submit">Save project</button></form>':'<p>Run a normal scan first, then build a recipe in Cleaning studio.</p>')+
 tableCard("Saved projects","Up to 30 saved projects per account.",["Project","Dataset","Rows","Steps","Created","Actions"],projects)+
 tableCard("Account scan history","Last 100 aggregate normal scan summaries for your account.",["Dataset","Time","Rows","Health","Affected","Drift"],advHistory.map(x=>[esc(x.dataset),esc(new Date(x.created_at).toLocaleString()),fmt(x.rows),fmt(x.health),fmt(x.affected),fmt(x.drift)]),advButton("Clear account history","workspaceClearHistory",true,"danger-button"))+
 card("Account management","Signing out clears the session's raw working data. Permanently deleting your account also deletes stored recipes and history.",'<form id="deleteAccountForm"><label>Current password<input name="password" type="password" minlength="12" maxlength="128" required autocomplete="off"></label><button class="danger-button" type="submit">Delete my account</button></form>');
}
Object.assign(pages,{studio:studioPage,large:largePage,recommendations:recommendationsPage,workspace:accountPage});
async function advLoad(which,params=""){
 try{
  if(which==="studio"&&S){const id=S.id;const v=await api("/api/studio"+params);if(S?.id===id){advStudio=v;advScan=id;}}
  if(which==="recommendations"&&S){const id=S.id;const v=await api("/api/recommendations");if(S?.id===id){advRecommendations=v;advRecScan=id;}}
  if(which==="large")advLarge=await api("/api/large");
  if(which==="workspace"){
   advAccount=await api("/api/workspace/status");
   if(advAccount.username){advProjects=await api("/api/workspace/projects");advHistory=await api("/api/workspace/history");}
   else{advProjects=[];advHistory=[];}
  }
  if(page===which){render();studioFields();}
 }catch(e){showNotice(e.message,"error");}
}
async function advTask(message,task){
 if(busy)return;
 busy=message;render();
 try{await task();}catch(e){showNotice(e.message,"error");}
 finally{busy=false;render();studioFields();}
}
document.addEventListener("change",e=>{
 if(e.target.id==="studioOp")studioFields();
 if(e.target.closest("#largeForm")){
  if(e.target.name==="drop_missing"&&e.target.checked)e.target.form.elements.fill_missing.checked=false;
  if(e.target.name==="fill_missing"&&e.target.checked)e.target.form.elements.drop_missing.checked=false;
 }
});
document.addEventListener("click",e=>{
 const b=e.target.closest("button");if(!b)return;
 if(["studio","large","recommendations","workspace"].includes(b.dataset.page)){advLoad(b.dataset.page);return;}
 if(b.id==="studioRefresh")advLoad("studio");
 if(b.id==="recRefresh")advLoad("recommendations");
 if(b.id==="workspaceRefresh")advLoad("workspace");
 if(b.id==="studioUndo"||b.id==="studioRedo"||b.id==="studioReset"){
  const action={studioUndo:"undo",studioRedo:"redo",studioReset:"reset"}[b.id];
  if(action==="reset"&&!confirm("Reset all operations in this cleaning recipe?"))return;
  advTask("Updating recipe…",async()=>{advStudio=await advPost("/api/studio/move",{action});advScan=S.id;showNotice("Recipe updated.","success");});
 }
 if(["studioRowPrev","studioRowNext","studioColPrev","studioColNext"].includes(b.id)&&advStudio){
  let r=advStudio.row,c=advStudio.col;
  if(b.id==="studioRowPrev")r=Math.max(0,r-12);if(b.id==="studioRowNext")r+=12;
  if(b.id==="studioColPrev")c=Math.max(0,c-8);if(b.id==="studioColNext")c+=8;
  advLoad("studio","?row="+r+"&col="+c);
 }
 if(b.dataset.recIndex!==undefined&&advRecommendations){
  const item=advRecommendations.items[Number(b.dataset.recIndex)];
  if(!item?.step)return;
  if(item.risk==="review"&&!confirm("Apply this suggested operation to the working copy? Review the evidence first."))return;
  advTask("Applying recommendation to studio…",async()=>{advStudio=await advPost("/api/studio/apply",item.step);advScan=S.id;page="studio";showNotice("Recommendation applied to working copy.","success");});
 }
 if(b.id==="largeClear")advTask("Clearing result…",async()=>{await advDelete("/api/large");advLarge=null;showNotice("Large CSV result cleared.","success");});
 if(b.id==="workspaceLogout"&&confirm("Sign out and clear this session's working datasets?"))advTask("Signing out…",async()=>{advAccount=await advPost("/api/workspace/logout");advReset();advProjects=[];advHistory=[];showNotice("Signed out.","success");});
 if(b.dataset.projectRestore&&S&&confirm("Replace the current studio recipe with this saved recipe?")){
  advTask("Restoring recipe…",async()=>{advStudio=await advPost("/api/workspace/project/restore",{id:b.dataset.projectRestore});advScan=S.id;page="studio";showNotice("Recipe restored to current dataset.","success");});
 }
 if(b.dataset.projectDelete&&confirm("Permanently delete this saved project?")){
  advTask("Deleting project…",async()=>{advProjects=await advDelete("/api/workspace/project",{id:b.dataset.projectDelete});showNotice("Project deleted.","success");});
 }
 if(b.id==="workspaceClearHistory"&&confirm("Permanently delete your account scan history?")){
  advTask("Clearing history…",async()=>{advHistory=await advDelete("/api/workspace/history");showNotice("Account history cleared.","success");});
 }
});
async function largeUpload(form){
 const file=form.get("current");
 if(!file?.name||!file.size||file.size>25*1024*1024||!file.name.toLowerCase().endsWith(".csv"))throw Error("Select one non-empty CSV up to 25 MiB.");
 if(form.get("consent")!=="on")throw Error("Confirm non-confidential processing.");
 const cfg={};for(const k of ["trim","deduplicate","drop_missing","fill_missing"])cfg[k]=form.get(k)==="on";
 cfg.fill_value=String(form.get("fill_value")||"");
 const task=async()=>{
  await ddRpc("/api/large/start","POST",{consent:true,files:{current:{name:file.name,size:file.size}}});
  advReset();
  try{
   for(let offset=0;offset<file.size;offset+=ddChunk){
    const data=await file.slice(offset,offset+ddChunk).arrayBuffer();
    await ddRpc("/api/upload/chunk","POST",{role:"current",offset,data:ddBase64(data)});
    showNotice("Uploading large CSV… "+Math.round((offset+data.byteLength)/file.size*100)+"%");
   }
   showNotice("Streaming CSV rows…");return await ddRpc("/api/large/run","POST",cfg);
  }catch(e){try{await ddRpc("/api/upload","DELETE");}catch{}throw e;}
 };
 const result=ddQueue.then(task);ddQueue=result.catch(()=>{});return result;
}
document.addEventListener("submit",e=>{
 const f=e.target;if(!["studioForm","largeForm","accountForm","saveProjectForm","deleteAccountForm"].includes(f.id))return;
 e.preventDefault();if(busy)return;const form=new FormData(f);
 if(f.id==="studioForm"){
  const op=Object.fromEntries(form);advTask("Applying cleaning operation…",async()=>{advStudio=await advPost("/api/studio/apply",op);advScan=S.id;showNotice("Operation applied to working copy.","success");});
 }
 if(f.id==="largeForm")advTask("Processing large CSV…",async()=>{advLarge=await largeUpload(form);showNotice("Large CSV processing complete.","success");});
 if(f.id==="accountForm"){
  const action=form.get("action"),payload={username:form.get("username"),password:form.get("password"),consent:form.get("consent")==="on"};
  f.elements.password.value="";
  advTask("Opening workspace…",async()=>{
   try{advAccount=await advPost("/api/workspace/"+(action==="register"?"register":"login"),payload);advReset();advProjects=await api("/api/workspace/projects");advHistory=await api("/api/workspace/history");showNotice("Signed in.","success");}
   finally{delete payload.password;form.delete("password");ddMessage("streamlit:setComponentValue",{value:null,dataType:"json"});}
  });
 }
 if(f.id==="saveProjectForm")advTask("Saving project…",async()=>{advProjects=await advPost("/api/workspace/project/save",{name:form.get("name"),consent:form.get("consent")==="on"});showNotice("Project saved without raw rows.","success");});
 if(f.id==="deleteAccountForm"&&confirm("Permanently delete your account, all saved recipes and scan history?")){
  const password=form.get("password");f.elements.password.value="";
  advTask("Deleting account…",async()=>{try{advAccount=await advDelete("/api/workspace/account",{password});advReset();advProjects=[];advHistory=[];showNotice("Account deleted.","success");}finally{form.delete("password");ddMessage("streamlit:setComponentValue",{value:null,dataType:"json"});}});
 }
});
