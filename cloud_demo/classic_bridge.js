// Streamlit v1 component transport: bounded, sequential upload chunks, then scan.
const ddPending = new Map();
let ddDownloadUrl=null;
let ddReady = false, ddQueue = Promise.resolve();
const ddMaxBytes=10*1024*1024, ddChunk=512*1024;
function ddMessage(type, fields) {
  window.parent.postMessage({isStreamlitMessage:true,type,...fields}, "*");
}
window.addEventListener("message", event => {
  if (event.source !== window.parent || event.data?.type !== "streamlit:render") return;
  const response = event.data.args?.response;
  if (response && ddPending.has(response.id)) {
    const handle = ddPending.get(response.id);
    ddPending.delete(response.id);
    clearTimeout(handle.timeout);
    response.error ? handle.reject(Error(response.error)) : handle.resolve(response.result);
  }
  if (!ddReady) {
    ddReady = true;
    ddMessage("streamlit:setFrameHeight",{height:800});
    window.dispatchEvent(new Event("dd-ready"));
  }
});
function ddRpc(url,method="GET",body=null) {
  return new Promise((resolve,reject)=>{
    const id = crypto.randomUUID();
    const timeout = setTimeout(()=>{ddPending.delete(id);reject(Error("The cloud request timed out. Please retry."));},180000);
    ddPending.set(id,{resolve,reject,timeout});
    ddMessage("streamlit:setComponentValue",{value:{id,method,url,body},dataType:"json"});
  });
}
function ddBase64(buffer) {
  const bytes=new Uint8Array(buffer); let str="";
  for(let i=0;i<bytes.length;i+=32768)str+=String.fromCharCode(...bytes.subarray(i,i+32768));
  return btoa(str);
}
async function ddUpload(form) {
  const files={}, payload={};
  for(const [key,value] of form.entries()) {
    if(value instanceof File) { if(value.name)files[key]=value; }
    else payload[key]=value;
  }
  if(!files.current || !files.current.size)throw Error("Choose a non-empty current dataset.");
  if(payload.consent!=="on")throw Error("Confirm cloud processing of non-confidential files.");
  const meta={};
  for(const [role,file] of Object.entries(files)) {
    if(!file.size || file.size>ddMaxBytes)throw Error("Each file must be non-empty and at most 10 MiB.");
    if(!/\.(csv|xlsx|json|sqlite|sqlite3|db|parquet)$/i.test(file.name))throw Error("Unsupported file format.");
    meta[role]={name:file.name,size:file.size};
  }
  await ddRpc("/api/upload/start","POST",{files:meta,consent:true});
  S=null; rep=null; model=null; hist=null;
  try {
    const total=Object.values(files).reduce((n,f)=>n+f.size,0); let sent=0;
    for(const [role,file] of Object.entries(files)) {
      for(let offset=0;offset<file.size;offset+=ddChunk) {
        let data=await file.slice(offset,offset+ddChunk).arrayBuffer();
        await ddRpc("/api/upload/chunk","POST",{role,offset,data:ddBase64(data)});
        sent+=data.byteLength;
        showNotice("Uploading dataset… "+Math.round(sent/total*100)+"%");
      }
    }
    showNotice("Upload complete. Analyzing all accepted rows…");
    delete payload.consent;
    return await ddRpc("/api/scan","POST",payload);
  } catch(error) {
    try{await ddRpc("/api/upload","DELETE");}catch{}
    throw error;
  }
}
function ddRequest(url, options={}) {
  const task = async () => {
    if(ddDownloadUrl && ((url==="/api/scan"||url==="/api/demo") && options.method==="POST" || url==="/api/history" && options.method==="DELETE")){URL.revokeObjectURL(ddDownloadUrl);ddDownloadUrl=null;}
    let body=options.body??null;
    if(body instanceof FormData) {
      if(url==="/api/scan" && body.get("source")==="upload")return ddUpload(body);
      body=Object.fromEntries([...body].filter(([,v])=>typeof v==="string"));
    }else if(typeof body==="string") {
      try{body=JSON.parse(body);}catch{throw Error("Invalid request.");}
    }
    if(url==="/api/samples/rules" && document.getElementById("sourceChoice")?.value==="sample") {
      if(document.getElementById("sampleChoice")?.value==="wine")url="/api/samples/wine_rules";
      if(document.getElementById("sampleChoice")?.value==="predictions")return {};
    }
    return ddRpc(url,options.method||"GET",body);
  };
  const result=ddQueue.then(task);ddQueue=result.catch(()=>{});
  return result;
}
document.addEventListener("click", async event => {
  const link=event.target.closest("a[href^='/api/']");
  if(!link)return;event.preventDefault();
  if(link.dataset.downloading)return;
  link.dataset.downloading="true";
  try{
    let url=link.getAttribute("href");
    if(url.endsWith("/rules")||url.endsWith("/wine_rules"))url+="?download=1";
    const response=await ddRequest(url);
    const bytes=Uint8Array.from(atob(response.download),c=>c.charCodeAt(0));
    const blob=new Blob([bytes],{type:response.mime});
    if(ddDownloadUrl)URL.revokeObjectURL(ddDownloadUrl);
    ddDownloadUrl=URL.createObjectURL(blob);
    // A persistent, user-clickable blob link also works when automatic downloads
    // after a server round trip are blocked by the browser.
    const notice=document.getElementById("notice");
    showNotice("File ready. If the download did not start, select the link below.","success");
    const fallback=document.createElement("a");
    fallback.href=ddDownloadUrl;fallback.download=response.filename;
    fallback.textContent="Download "+response.filename;
    fallback.className="secondary";fallback.style.marginTop="8px";
    notice.firstElementChild.append(document.createElement("br"),fallback);
    fallback.click();
  }catch(error){showNotice(error.message,"error");}
  finally{delete link.dataset.downloading;}
});
function ddSource() {
  const upload=document.getElementById("sourceChoice").value==="upload";
  for (const [id,on] of [["uploadFields",upload],["sampleFields",!upload]]) {
    const el=document.getElementById(id);el.hidden=!on;
    el.querySelectorAll("input,select").forEach(field=>field.disabled=!on);
  }
  for(const field of document.querySelectorAll('[name="current_table"],[name="reference_table"],[name="target"]')){
    field.disabled=!upload;field.closest("label").hidden=!upload;
  }
}
document.addEventListener("change",event=>{
  if(event.target.id==="sourceChoice")ddSource();
  if(["sampleChoice","sourceChoice"].includes(event.target.id)){
    document.getElementById("rulesJSON").value="{}";
    document.getElementById("ruleRows").innerHTML="";
    document.getElementById("ruleStatus").textContent= document.getElementById("sourceChoice").value==="sample"?"Default sample rules will be used.":"Add your own rules if needed.";
  }
});
window.addEventListener("DOMContentLoaded",()=>{
  ddSource();
  document.getElementById("scanForm").addEventListener("reset",()=>queueMicrotask(ddSource));
  ddMessage("streamlit:componentReady",{apiVersion:1});
});
