// Read-only audit of a genuine fixed-measurement report against the alpha
// admission contract. Never produce an admission permit from passive evidence.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
export function audit(report){
 const g=report?.stages?.gameplay?.data;
 if(!g||!report.run_id)throw Error('missing fixed-measurement gameplay');
 const s=g.observation?.samples;
 if(!s)throw Error('missing native observations');
 const arr=k=>Array.isArray(s[k])?s[k]:[];
 const context=arr('fsr_context_details'), bindings=arr('fsr_host_bindings'), submits=arr('actual_fsr_submission'), lifecycle=arr('fsr_list_lifecycle');
 const readback=g.live_readback_evidence;
 const rows=readback?.rows??[];
 const count=(a,p)=>a.filter(p).length;
 return {
  run_id:report.run_id,
  passive_lab_complete:g.input_acceptance?.complete===true,
  actual_context_observations:context.length,
  context_flags_41:count(context,r=>r.context_flags===41),
  fsr_3_1_6:count(context,r=>JSON.stringify(r.provider)==='[3,1,6]'),
  zero_world_scale:count(context,r=>Array.isArray(r.camera)&&r.camera.length===4&&r.camera[3]===0),
  positive_world_scale:count(context,r=>Array.isArray(r.camera)&&Number.isFinite(r.camera[3])&&r.camera[3]>0),
  binding_observations:bindings.length,
  reset_observed:count(bindings,r=>r.reset_observed===true),
  bindings_known:count(bindings,r=>r.bindings_known===true),
  direct_same_device_submit:count(submits,r=>r.list_matched===true&&r.direct_queue===true&&r.same_device===true&&r.close_observed===true),
  lifecycle_observations:lifecycle.length,
  depth_motion_readbacks:rows.length,
  gpu_fence_and_reset:count(rows,r=>r.fence_verified===true&&r.reset_verified===true),
  // Intentionally not joined by nearest frame or array index. The sampled
  // feature/generation numbers and lifecycle numbers are different domains.
  // No passive observation here proves a prospective replay or native model.
  missing_proofs:['active owner authorization and serialized recording','descriptor and GPU virtual address resource lifetime','metric projection and motion/jitter interpretation','fresh physical GPU load bound to retired model frame'],
  active_model_authorized:false,
  runtime_approved:false
 };
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 if(process.argv.length!==3)throw Error('usage: node alpha-live-contract-audit.mjs report.json');
 console.log(JSON.stringify(audit(JSON.parse(readFileSync(process.argv[2],'utf8'))),null,2));
}
