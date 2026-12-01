const assert = require("node:assert/strict");
const card = require(process.argv[2]);
const run = (o={}) => {
  const calls=[];
  const base={id:"292030",profile:{},scale:"stock",fg:"off",resetRequired:false,busy:false,ready:true,gameStopped:true,missing:false,
    h:(_tag,_props,...children)=>children.filter(Boolean),note:(text,type)=>({text,type}),button:(text,click,disabled)=>({text,click,disabled}),
    action:(_msg,f)=>f(),changeProfile:(...args)=>calls.push(args)};
  const btn=card({...base,...o}).flat().find(x=>typeof x.click==="function");
  assert(btn);
  return {btn,calls};
};
const active={opti_version:"realism-0.9.5-test",native_realism:true};
let stock=run({missing:true});
assert.equal(stock.btn.disabled,false);
stock.btn.click(); assert.deepEqual(stock.calls,[[false,"realism"]]);
let off=run({profile:active,missing:true});
assert.equal(off.btn.text,"Realism ausschalten");
assert.equal(off.btn.disabled,false);
off.btn.click();assert.deepEqual(off.calls,[[true,false]]);
let normal=run({profile:active,scale:"fsr4"});
normal.btn.click();assert.deepEqual(normal.calls,[[false,false]]);
for(const scale of ["auto","fsr2","fsr3","fsr4","xess"]) {
  const t=run({scale});assert.equal(t.btn.disabled,false);
  assert.equal(run({scale,missing:true}).btn.disabled,true);
}
for(const props of [{id:"42"},{scale:"helix-fsr"},{fg:"xe"},{fg:"lsfg"},{gameStopped:false},{ready:false},{busy:true},{resetRequired:true}])
  assert.equal(run(props).btn.disabled,true,JSON.stringify(props));
for(const props of [{gameStopped:false},{ready:false},{busy:true},{resetRequired:true}])
  assert.equal(run({...props,profile:active}).btn.disabled,true,JSON.stringify(props));
console.log("native_realism_button_and_stock_reset=passed");
