// Minimal Streamlit v1 component transport: all requests are JSON and sample-only.
const ddPending = new Map();
let ddReady = false, ddQueue = Promise.resolve();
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
function ddRequest(url, options={}) {
  const task = () => new Promise((resolve,reject) => {
    let body = options.body ?? null;
    if (body instanceof FormData) {
      if ([...body.values()].some(v=>typeof v !== "string")) {
        reject(Error("The public demo accepts only included samples.")); return;
      }
      body = Object.fromEntries(body);
    } else if (typeof body === "string") {
      try { body=JSON.parse(body); } catch { reject(Error("Invalid request.")); return; }
    }
    // The rule builder follows the selected bundled dataset.
    if (url==="/api/samples/rules" && document.getElementById("sampleChoice")?.value==="wine") url="/api/samples/wine_rules";
    if (url==="/api/samples/rules" && document.getElementById("sampleChoice")?.value==="predictions") { resolve({}); return; }
    const id = crypto.randomUUID();
    const timeout = setTimeout(()=>{ddPending.delete(id); reject(Error("The analysis timed out. Please retry."));},120000);
    ddPending.set(id,{resolve,reject,timeout});
    ddMessage("streamlit:setComponentValue",{value:{id,method:options.method||"GET",url,body},dataType:"json"});
  });
  const result = ddQueue.then(task);
  ddQueue = result.catch(()=>{});
  return result;
}
document.addEventListener("click", async event => {
  const link = event.target.closest("a[href^='/api/']");
  if (!link) return;
  event.preventDefault();
  if (link.dataset.downloading) return;
  link.dataset.downloading="true";
  try {
    let url=link.getAttribute("href");
    if (url.endsWith("/rules")||url.endsWith("/wine_rules")) url+="?download=1";
    const response=await ddRequest(url);
    const bytes=Uint8Array.from(atob(response.download), c=>c.charCodeAt(0));
    const blob=new Blob([bytes],{type:response.mime});
    const objectUrl=URL.createObjectURL(blob), anchor=document.createElement("a");
    anchor.href=objectUrl; anchor.download=response.filename;
    document.body.appendChild(anchor); anchor.click(); anchor.remove();
    setTimeout(()=>URL.revokeObjectURL(objectUrl),1000);
  } catch(error) { showNotice(error.message,"error"); }
  finally { delete link.dataset.downloading; }
});
document.addEventListener("change", event => {
  if (event.target.id==="sampleChoice") {
    document.getElementById("rulesJSON").value="{}";
    document.getElementById("ruleRows").innerHTML="";
    document.getElementById("ruleStatus").textContent="Default sample rules will be used.";
  }
});
window.addEventListener("DOMContentLoaded",()=>{
  ddMessage("streamlit:componentReady",{apiVersion:1});
});
