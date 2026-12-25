// Render the actual v3 frontend with backend-shaped fixtures and a minimal DOM.
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const nodes=new Map();
function el(id){if(!nodes.has(id))nodes.set(id,{innerHTML:"",textContent:"",value:"",classList:{toggle(){},remove(){}},querySelectorAll(){return []}});return nodes.get(id);}
const ctx=vm.createContext({assert,console,document:{getElementById:el,querySelectorAll(){return []},querySelector(){return el("sidebar")},addEventListener(){}},window:{scrollTo(){}},fetch:async()=>({ok:true,json:async()=>({status:"ok"})})});
vm.runInContext(fs.readFileSync("web/app.js","utf8"),ctx);
vm.runInContext(fs.readFileSync("cloud_demo/advanced.js","utf8"),ctx);
vm.runInContext(`
S={id:"test",dataset:"file.csv",rows:4,cols:2,elapsed:1,alerts:[]};advScan=S.id;
advStudio={original:{rows:4,columns:2,missing:1,duplicates:1},working:{rows:3,columns:2,missing:0,duplicates:0},columns:["age","name"],before_cols:["age","name"],after_cols:["age","name"],before:[{row:1,values:[null,"<script>alert(1)</script>"]}],after:[{row:1,values:[1,"A"],changed:[true,true]}],row:0,col:0,steps:[{op:"fill_mean"}],audit:[{operation:"fill_mean",column:"age",count:1,detail:"changed"}],can_redo:false};
page="studio";render();assert($("page").innerHTML.includes("Original preview"));assert($("page").innerHTML.includes("Cleaned CSV"));assert($("page").innerHTML.includes("&lt;script&gt;"));assert(!$("page").innerHTML.includes("<script>alert"));
page="large";advLarge={dataset:"large.csv",rows_in:4,rows_out:3,columns:2,missing_before:1,missing_after:0,trimmed:1,filled:1,dropped_missing:0,duplicates_removed:1,csv_bytes:25,seconds:.1,column_stats:[{column:"age",missing_before:1,missing_after:0}]};render();assert($("page").innerHTML.includes("Streaming configuration"));assert($("page").innerHTML.includes("Column missingness"));
page="recommendations";advRecScan=S.id;advRecommendations={items:[{title:"Trim",evidence:"Whitespace",risk:"candidate",step:{op:"trim",column:"name"},reason:"Review text"}]};render();assert($("page").innerHTML.includes("Apply to studio"));
page="workspace";advAccount={username:null,storage:"SQLite",ephemeral:true};render();assert($("page").innerHTML.includes("Create account"));advAccount.username="tester";advProjects=[{id:"x",name:"Saved recipe",summary:{dataset:"file.csv",rows:4},steps:1,created:"2026-01-01"}];advHistory=[];render();assert($("page").innerHTML.includes("Restore recipe"));assert($("page").innerHTML.includes("Save current project"));
`,ctx);
console.log("PASS: four v3 page renders, escaped previews, account guest and authenticated states");
