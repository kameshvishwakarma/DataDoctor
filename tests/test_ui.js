// Genuine API response fixtures with a minimal DOM stub; not a browser E2E test.
const fs=require("fs"),vm=require("vm"),assert=require("assert");
const fixtures=JSON.parse(fs.readFileSync(process.argv[2],"utf8"));
const nodes=new Map(), handlers={};
function el(id){if(!nodes.has(id))nodes.set(id,{innerHTML:"",textContent:"",value:"",classList:{toggle(){},remove(){}},querySelectorAll(){return []}});return nodes.get(id)}
const context=vm.createContext({fixtures,assert,console,document:{getElementById:el,querySelectorAll(){return []},querySelector(){return el("sidebar")},addEventListener(type,fn){handlers[type]=fn}},window:{scrollTo(){}},fetch:async()=>({ok:true,json:async()=>({status:"ok"})})});
vm.runInContext(fs.readFileSync("web/app.js","utf8"),context);
vm.runInContext(`
S=fixtures.demo;rep=fixtures.repair;hist=fixtures.history;
for(const p of Object.keys(pages)){
 page=p;render();assert($("page").innerHTML.length>50,p+" failed");
}
page="drift";render();assert($("page").innerHTML.includes("Adjust alert thresholds"));
page="overview";render();assert($("page").innerHTML.includes("Review required"));
S=fixtures.pred;model=fixtures.model;page="models";render();
assert($("page").innerHTML.includes("Computed on 600 complete current pairs"));
assert(!$("page").innerHTML.includes("+fmt("));
assert($("page").innerHTML.includes("Confusion matrix"));
assert($("page").innerHTML.includes("Class-level metrics"));
for(const dataset of ["synthetic","wine"]){
 labDataset=dataset;lab=fixtures[dataset];page="lab";render();
 assert.equal(($("page").innerHTML.match(/class="legend"/g)||[]).length,1);
 assert($("page").innerHTML.includes(lab.f1_average));
}
S=fixtures.pred;page="drift";render();assert($("page").innerHTML.includes("reference dataset is required"));
const fields={column:{value:"age"},type:{value:"numeric"},min:{value:"18"},max:{value:"100"},allowed:{value:""},timeliness_hours:{value:""},required:{checked:true},unique:{checked:false},trim:{checked:false}};
$("ruleRows").querySelectorAll=()=>[{querySelector:s=>fields[s.match(/"([^"]+)"/)[1]]}];
writeRuleJSON();assert.deepEqual(JSON.parse($("rulesJSON").value),{age:{type:"numeric",min:18,max:100,required:true}});
fields.min.value="120";writeRuleJSON();assert($("ruleStatus").textContent.includes("Minimum exceeds maximum"));
`,context);
console.log("PASS: ten views, model metrics, confusion matrix, both experiment charts, no baseline and rule builder serialization/validation.");
