const assert=require("node:assert/strict");
global.DFL={ToggleField:"ToggleField"};global.h=(kind,props)=>({kind,props});
global.button=(label,click,disabled)=>({label,click,disabled});
const m=require(process.argv[2]);
const active={phase:"done",opti_version:"realism-0.9.5-test"},normal={phase:"done",opti_version:"stable-0.9.5"};
assert.equal(m.realismDraft(active,null),true);
assert.equal(m.realismDraft(active,{realism:false}),false);
assert.equal(m.realismDraft(active,{scale:"fsr4",fg:"off"}),true);
assert.equal(m.realismDraft(normal,null),false);
assert.equal(m.realismDraft(normal,{realism:true}),true);
assert.equal(m.realismDraft({phase:"reset",opti_version:active.opti_version},{realism:true}),false);
for(const s of ["auto","fsr2","fsr3","fsr4","xess"]){
 assert(m.realismCompatible("292030",s,"off"));
 assert(!m.realismApplyBlocked(false,true,"292030",s,"off"));
}
for(const [id,s,f] of [["42","auto","off"],["292030","stock","off"],["292030","helix-fsr","off"],["292030","fsr4","xe"],["292030","fsr4","mako"]]){
 assert(!m.realismCompatible(id,s,f));
 assert(m.realismApplyBlocked(false,true,id,s,f));
 assert(!m.realismApplyBlocked(false,false,id,s,f));
 assert(!m.realismApplyBlocked(true,true,id,s,f));
}
let value=false;
let toggle=m.realismControl(value,x=>value=x,false);
assert.equal(toggle.props.checked,false);toggle.props.onChange(true);assert(value);
delete global.DFL.ToggleField;
let fallback=m.realismControl(value,x=>value=x,false);
assert.equal(fallback.label,"Realism: Ein");fallback.click();assert(!value);
console.log("realism_integrated_ui_drafts_switch_and_apply_gates=passed");
