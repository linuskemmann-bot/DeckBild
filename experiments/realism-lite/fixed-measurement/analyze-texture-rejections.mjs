// Offline, read-only analysis of a canonical LAB diagnostic report.
// Exact predicate from DeckBildLiveReadback.h revision a6309898ede4cce39ddc465e835823da96b1eb98.
// Does not grant runtime approval or assert physical GPU readiness.
// Usage: node analyze-texture-rejections.mjs report.json
import { readFileSync } from 'node:fs';
function analyzeTextureRejections(evidence) {
  const keys=["ffx_type","ffx_format","ffx_flags","ffx_depth","ffx_mips","ffx_state","ffx_width","ffx_height","native_dimension","native_format","native_flags","native_array","native_mips","native_samples","native_layout","native_width","native_height"];
  const gateKeys=["mask","phase","list_identity","same_device","region_valid","reset"];
  const uint=(n,max)=>Number.isSafeInteger(n)&&n>=0&&n<=max;
  function exactKeys(v,ks){return v&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).length===ks.length&&ks.every(k=>Object.hasOwn(v,k));}
  function texture(t,depth){
    if(!exactKeys(t,keys)||!keys.every(k=>uint(t[k],k==="native_width"?Number.MAX_SAFE_INTEGER:0xffffffff)))throw Error("Invalid texture descriptor");
    const planar=depth&&t.native_format===19,expectedNative=depth?(planar?19:41):34;
    const checks=[
      ["ffx_format",t.ffx_format,depth?28:18],["ffx_type",t.ffx_type,2],
      ["ffx_flags",t.ffx_flags,0],["ffx_depth",t.ffx_depth,1],["ffx_mips",t.ffx_mips,1],
      ["ffx_state",t.ffx_state,4],["native_dimension",t.native_dimension,3],["native_format",t.native_format,expectedNative],
      ["native_width_vs_ffx",t.native_width,t.ffx_width],["native_height_vs_ffx",t.native_height,t.ffx_height],
      ["native_array",t.native_array,1],["native_mips",t.native_mips,1],["native_samples",t.native_samples,1],["native_layout",t.native_layout,0]];
    const failures=checks.filter(([,a,b])=>a!==b).map(([field,actual,expected])=>({field,actual,expected}));
    for(const k of ["native_width","native_height"])if(t[k]<16||t[k]>4096)failures.push({field:k+"_range",actual:t[k],expected:"16..4096"});
    const unexpected=Number(BigInt(t.native_flags)&~5n);
    if(planar?t.native_flags!==2:unexpected!==0)failures.push({field:"native_flags",actual:t.native_flags,expected:planar?"exactly 2":"subset of 1|4",unexpected_bits:planar?null:unexpected});
    return failures;
  }
  if(!evidence||!Array.isArray(evidence.texture_rejections)||!evidence.texture_rejections.length)
    return {status:"missing_diagnostics",reason:"No rejection descriptor rows; no exact format-subcondition conclusion."};
  if(evidence.schema!=="deckbild-live-depth-motion-v1"||!(/^[a-f0-9]{32}$/).test(evidence.run_id)||evidence.texture_rejections.length>32)throw Error("Invalid evidence envelope");
  let prev=0;
  const rows=evidence.texture_rejections.map(r=>{
    if(!exactKeys(r,["revision","sequence","code","motion","depth","gates"])||r.revision!==1||!uint(r.sequence,32)||r.sequence<=prev||![4,5].includes(r.code))throw Error("Invalid rejection row");
    prev=r.sequence;
    const g=r.gates;if(!exactKeys(g,gateKeys)||!uint(g.mask,511)||!uint(g.phase,6)||!gateKeys.slice(2).every(k=>uint(g[k],1)))throw Error("Invalid gate fields");
    const depth=texture(r.depth,true),motion=texture(r.motion,false);
    const relevant=r.code===4?depth:motion;
    const conditions={hooks_ready:!!(g.mask&1),queue_ready:!!(g.mask&2),not_disabled:!(g.mask&4),hook_coverage:!!(g.mask&8),list_present:!!(g.mask&16),list_open:!!(g.mask&32),same_thread:!!(g.mask&64),depth_state_known:!!(g.mask&128),motion_state_known:!!(g.mask&256),slot_empty:g.phase===0,list_identity:g.list_identity===1,same_device:g.same_device===1,region_valid:g.region_valid===1,not_reset:g.reset===0};
    return {sequence:r.sequence,code:r.code,depth_failures:depth,motion_failures:motion,reported_code_explained:relevant.length>0,blocked_snapshot:Object.keys(conditions).filter(k=>!conditions[k]),unobserved:["resource_pointer_equality","rate_limit","plane_footprint","copy_budget","allocation","submission","fence","reset_retirement","readback_values"]};
  });
  const grouped={};for(const r of rows){const key=JSON.stringify({code:r.code,depth:r.depth_failures,motion:r.motion_failures,blocked:r.blocked_snapshot});grouped[key]=(grouped[key]||0)+1;}
  return {status:"diagnostic_only",rows,groups:Object.entries(grouped).map(([k,count])=>({...JSON.parse(k),count})),runtime_approved:false};
}
const report=JSON.parse(readFileSync(process.argv[2],"utf8"));
const evidence=report.stages?.gameplay?.data?.live_readback_evidence??report;
if(report.run_id&&evidence.run_id&&report.run_id!==evidence.run_id)throw Error("Report/run mismatch");
console.log(JSON.stringify(analyzeTextureRejections(evidence),null,2));
