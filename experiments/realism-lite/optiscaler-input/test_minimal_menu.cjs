const assert=require("node:assert/strict");
const card=require(process.argv[2]);
const run=(o={})=>{
 let calls=[];
 const base={id:"292030",profile:{},scale:"fsr4",fg:"off",resetRequired:false,busy:false,ready:true,gameStopped:true,missing:false,
 h:(_tag,_props,...children)=>children.filter(Boolean),note:(text,type)=>({text,type}),button:(text,click,disabled)=>({text,click,disabled}),
 action:(_msg,f)=>f(),changeProfile:(...args)=>calls.push(args)};
 let items=card({...base,...o}).flat().filter(Boolean),btn=items.find(x=>typeof x.click==="function");
 assert(btn,"Realism button disappeared");
 return {items,btn,calls};
};
let good=run();assert.equal(good.btn.disabled,false);good.btn.click();assert.deepEqual(good.calls,[[false,"realism"]]);
let active=run({profile:{opti_version:"realism-0.9.5-test"}});assert.equal(active.btn.text,"Realism ausschalten");active.btn.click();assert.deepEqual(active.calls,[[false,false]]);
for(const props of [{id:"42"},{scale:"stock"},{scale:"helix-fsr"},{fg:"xe"},{fg:"lsfg"},{fg:"mako"},{gameStopped:false},{ready:false},{busy:true},{missing:true},{resetRequired:true}])assert.equal(run(props).btn.disabled,true,JSON.stringify(props));
assert(run({scale:"stock"}).items.some(x=>x.text.includes("Spielstandard ohne Upscaler: noch nicht unterstützt")));
for(const scale of ["auto","fsr2","fsr3","fsr4","xess"])assert.equal(run({scale}).btn.disabled,false);
console.log("minimal_realism_button_compatibility_and_actions=passed");
