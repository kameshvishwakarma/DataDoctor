// Render the actual v3 frontend with backend-shaped fixtures and a minimal DOM.
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const nodes=new Map();
function el(id){if(!nodes.has(id))nodes.set(id,{innerHTML:"",textContent:"",value:"",classList:{toggle(){},remove(){}},querySelectorAll(){return []}});return nodes.get(id);}
const ctx=vm.createContext({assert,console,document:{getElementById:el,querySelectorAll(){return []},querySelector(){return el("sidebar")},addEventListener(){}},window:{scrollTo(){}},fetch:async()=>({ok:true,json:async()=>({status:"ok"})})});
vm.runInContext(fs.readFileSync("web/app.js","utf8"),ctx);
vm.runInContext(fs.readFileSync("cloud_demo/advanced.js","utf8"),ctx);
vm.runInContext(fs.readFileSync("cloud_demo/pro.js","utf8"),ctx);
vm.runInContext(`
S={id:"test",dataset:"file.csv",rows:4,cols:2,elapsed:1,alerts:[],profile:{columns:[{name:"age"},{name:"name"}]}};proScan=S.id;
proPipeline={recipe:{version:1,steps:[]},candidates:[{title:"<script>test</script>",evidence:"2 duplicates",step:{op:"drop_duplicates"}}]};proRecipeText=JSON.stringify(proPipeline.recipe);
page="pipelines";render();assert($("page").innerHTML.includes("Preview pipeline"));assert($("page").innerHTML.includes("&lt;script&gt;test"));
page="assistant";proChat=[{question:"<script>question</script>",answer:"45 missing values",facts:[{label:"age",value:"45"}],suggestion:"Review"}];render();assert($("page").innerHTML.includes("45 missing values"));assert(!$("page").innerHTML.includes("<script>question"));
proEda={metrics:{rows:4,missing:1,duplicates:1},columns:["age","amount"],numeric:["age","amount"],correlation:{columns:["age","amount"],values:[[1,-.8],[-.8,1]],counts:[[4,3],[3,4]]},summaries:[]};proDist={column:"age",type:"numeric",min:1,max:8,q1:2,q3:6,median:4,histogram:[{label:"1-4",count:3}]};proScatter={x:"age",y:"amount",pairs:3,pearson:-.8,points:[[1,8],[4,5],[8,1]]};page="eda";render();assert($("page").innerHTML.includes("Correlation heatmap"));assert($("page").innerHTML.includes("pro-dot"));assert($("page").innerHTML.includes("pro-boxplot"));
page="monitor";proMonitor={account:false,policy:{min_health:95,max_affected_pct:10,max_drift:0,max_anomaly_pct:10},records:[{dataset:"file.csv",created_at:"2026-01-01",health:90,rows:4,affected_pct:25,drift:null,anomaly_pct:0,alerts:[{name:"Health below minimum",value:90,threshold:95,operator:"<"}]}]};render();assert($("page").innerHTML.includes("Health below minimum"));assert($("page").innerHTML.includes("Monitoring history")||$("page").innerHTML.includes("monitoring history"));
page="workspace";advAccount={username:null,storage:"SQLite",ephemeral:true};render();assert($("page").innerHTML.includes("Reset password"));advAccount.username="tester";proRecovery="synthetic-code";render();assert($("page").innerHTML.includes("Generate recovery code"));assert($("page").innerHTML.includes("synthetic-code"));
page="large";render();assert($("page").innerHTML.includes("Local big-data mode"));
`,ctx);
console.log("PASS: v4 pipeline, NLP, EDA, monitor, recovery, local mode frontend rendering and escaping");
