// Offline metadata-only audit. No device or network access; never grants runtime approval.
import fs from "node:fs";
function audit(report) {
  if(report?.schema!=="deckbild-fixed-measurement-v1") throw Error("unsupported report schema");
  const g=report.stages?.gameplay?.data;
  const o=g?.observation;
  if(!o || o.malformed!==0 || !o.samples) throw Error("missing or malformed observation");
  const s=o.samples;
  const list=k=>{if(!Array.isArray(s[k]))throw Error("missing "+k);return s[k];};
  const indexed=k=>{const m=new Map();for(const x of list(k)){if(!Number.isSafeInteger(x.feature_frame)||x.feature_frame<0||m.has(x.feature_frame))throw Error("invalid or duplicate feature frame "+k);m.set(x.feature_frame,x);}return m;};
  const dispatch=indexed("actual_fsr_before_dispatch"), submit=indexed("actual_fsr_submission"), context=indexed("fsr_context_details"), binding=indexed("fsr_host_bindings");
  const dimensions=x=>Array.isArray(x)&&x.length===2&&x.every(n=>Number.isSafeInteger(n)&&n>=16&&n<=4096);
  const equal=(a,b)=>dimensions(a)&&dimensions(b)&&a.every((x,i)=>x===b[i]);
  const within=(a,b)=>dimensions(a)&&dimensions(b)&&a.every((x,i)=>x<=b[i]);
  const counts={dispatches:dispatch.size,reset_frames:0,descriptor_compatible:0,descriptor_and_submission_compatible:0,matched_context:0,matched_reset_observation:0,binding_known:0,padded_allocations:0,paired_lifecycle_generations:0};
  const blocked={};
  const reject=k=>blocked[k]=(blocked[k]??0)+1;
  for(const [f,d] of dispatch){
    if(d.reset===true)counts.reset_frames++;
    if(within(d.render,d.depth_size)&&within(d.render,d.motion_size)&&(!equal(d.render,d.depth_size)||!equal(d.render,d.motion_size)))counts.padded_allocations++;
    const c=context.get(f),b=binding.get(f),q=submit.get(f);
    if(c)counts.matched_context++;
    if(b?.reset_observed===true)counts.matched_reset_observation++;
    if(b?.bindings_known===true)counts.binding_known++;
    if(d.reset!==false){reject("reset_or_unknown");continue;}
    if(![19,41].includes(d.depth_fmt)||d.motion_fmt!==34){reject("native_format");continue;}
    if(d.depth_state!==4||d.motion_state!==4||d.declared_read!==true){reject("provider_declared_state");continue;}
    if(d.direct_list!==true||d.device_ok!==true||d.extension_chain!==false){reject("provider_metadata");continue;}
    if(!within(d.render,d.depth_size)||!within(d.render,d.motion_size)||!Array.isArray(d.motion_scale)||d.motion_scale.length!==2||!d.motion_scale.every(n=>typeof n==="number"&&Number.isFinite(n)&&n!==0&&Math.abs(n)<=16384)){reject("region_or_scale");continue;}
    counts.descriptor_compatible++;
    if(!q||q.close_observed!==true||q.direct_queue!==true||q.list_matched!==true||q.same_device!==true||!Number.isSafeInteger(q.batch_lists)||q.batch_lists<1||q.batch_lists>256){reject("submission_unproven");continue;}
    counts.descriptor_and_submission_compatible++;
  }
  const life=new Map();
  for(const x of list("fsr_list_lifecycle")){
    if(!Number.isSafeInteger(x.generation)||x.generation<1)throw Error("invalid lifecycle generation");
    if(!life.has(x.generation))life.set(x.generation,[]);
    life.get(x.generation).push(x);
  }
  for(const v of life.values())if(v.length===2&&v[0].event==="first_submit"&&v[1].event==="reset_after_submit"&&v.every(x=>x.submissions===1&&x.observed_only===true))counts.paired_lifecycle_generations++;
  return {schema:"deckbild-offline-admission-audit-v1",counts,blocked,unknown:["runtime_dll_identity","lease_at_dispatch","exact_hook_coverage","same_list_thread_and_generation","actual_depth_and_motion_barrier_states","native_resource_flags_and_plane_layout","allocation_fence_map_and_gpu_values"],gpu_contents_verified:false,runtime_approved:false};
}
function selftest(){
  const d={feature_frame:1,reset:false,render:[64,64],depth_size:[80,80],motion_size:[80,80],depth_fmt:19,motion_fmt:34,depth_state:4,motion_state:4,declared_read:true,direct_list:true,device_ok:true,extension_chain:false,motion_scale:[64,64]};
  const q={feature_frame:1,close_observed:true,direct_queue:true,list_matched:true,same_device:true,batch_lists:2};
  const make=()=>({schema:"deckbild-fixed-measurement-v1",stages:{gameplay:{data:{observation:{malformed:0,samples:{actual_fsr_before_dispatch:[{...d}],actual_fsr_submission:[{...q}],fsr_context_details:[{feature_frame:1}],fsr_host_bindings:[{feature_frame:1,reset_observed:true,bindings_known:false}],fsr_list_lifecycle:[{generation:7,event:"first_submit",submissions:1,observed_only:true},{generation:7,event:"reset_after_submit",submissions:1,observed_only:true}]}}}}}});
  const samples=r=>r.stages.gameplay.data.observation.samples;
  const check=(v,m)=>{if(!v)throw Error(m);};
  let r=make(),a=audit(r);check(a.counts.descriptor_and_submission_compatible===1&&a.counts.padded_allocations===1&&a.counts.paired_lifecycle_generations===1&&!a.gpu_contents_verified&&!a.runtime_approved,"positive metadata not GPU approval");
  for(const [key,value,reason] of [["reset",true,"reset_or_unknown"],["depth_fmt",28,"native_format"],["depth_state",13,"provider_declared_state"],["extension_chain",true,"provider_metadata"],["motion_scale",[0,64],"region_or_scale"]]){
    r=make();samples(r).actual_fsr_before_dispatch[0][key]=value;a=audit(r);check(a.counts.descriptor_compatible===0&&a.blocked[reason]===1,reason);
  }
  r=make();samples(r).actual_fsr_submission[0].feature_frame=2;a=audit(r);check(a.counts.descriptor_compatible===1&&a.counts.descriptor_and_submission_compatible===0&&a.blocked.submission_unproven===1,"unmatched submission");
  r=make();samples(r).actual_fsr_submission.push({...q});let threw=false;try{audit(r);}catch{threw=true;}check(threw,"duplicate rejection");
  r=make();samples(r).fsr_list_lifecycle.reverse();check(audit(r).counts.paired_lifecycle_generations===0,"out-of-order lifecycle");
  return 9;
}
if(process.argv.length===3&&process.argv[2]==="--self-test"){console.log(`PASS ${selftest()} audit tests`);}else if(process.argv.length===3){console.log(JSON.stringify(audit(JSON.parse(fs.readFileSync(process.argv[2],"utf8"))),null,2));}else{console.error("Usage: node audit-report-admission.mjs <local-report.json> | --self-test");process.exitCode=2;}
