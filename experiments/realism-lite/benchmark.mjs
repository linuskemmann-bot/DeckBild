// Analyze native per-frame durations; NOT a capture tool or GPU timer.
import fs from 'node:fs';
function analyze(input){
  const median=a=>quantile(a,.5);
  function quantile(a,p){const s=[...a].sort((a,b)=>a-b),i=(s.length-1)*p,j=Math.floor(i);return s[j]+(s[Math.min(j+1,s.length-1)]-s[j])*(i-j)}
  function stats(a){
    if(!Array.isArray(a)||a.length<120||a.some(v=>!Number.isFinite(v)||v<=0))throw Error("Each run requires at least 120 positive finite individual frame durations in ms.");
    const mean=a.reduce((s,v)=>s+v,0)/a.length;
    return {frames:a.length,meanMs:mean,medianMs:median(a),p99Ms:quantile(a,.99),meanFps:1000/mean};
  }
  if(input.unit!=="ms"||input.sampleType!=="individual-native-frame"||input.frameGeneration!==false||input.fpsCap!==false||input.hdr!==false)throw Error("Require uncapped native per-frame ms, FG off, SDR.");
  if(!["classic","local-light","neural"].includes(input.model)||!Number.isFinite(input.strength)||input.strength<=0||input.strength>1||typeof input.scene!=="string"||!input.scene.trim()||typeof input.resolution!=="string"||!input.resolution.trim()||typeof input.settings!=="string"||!input.settings.trim())throw Error("Missing experiment metadata.");
  if(!Array.isArray(input.pairs)||input.pairs.length<3)throw Error("Require >=3 baseline/active/baseline triplets.");
  const pairs=input.pairs.map(({before,active,after})=>{
    const b=stats(before),a=stats(active),c=stats(after);
    const base=(b.meanMs+c.meanMs)/2, drift=100*Math.abs(b.meanMs-c.meanMs)/base;
    return {before:b,active:a,after:c,baselineDriftPct:drift,nativeFpsLossPct:100*(1-base/a.meanMs),medianFrameDeltaMs:a.medianMs-(b.medianMs+c.medianMs)/2,p99FrameDeltaMs:a.p99Ms-(b.p99Ms+c.p99Ms)/2};
  });
  const driftOk=pairs.every(p=>p.baselineDriftPct<=3),loss=median(pairs.map(p=>p.nativeFpsLossPct));
  return {model:input.model,scene:input.scene,resolution:input.resolution,settings:input.settings,strength:input.strength,pairs,medianNativeFpsLossPct:loss,medianFrameDeltaMs:median(pairs.map(p=>p.medianFrameDeltaMs)),medianP99DeltaMs:median(pairs.map(p=>p.p99FrameDeltaMs)),fpsGate:!driftOk?"inconclusive-baseline-drift":loss<=5?"pass":"fail",gpuTimeGate:"not measured: frame duration is not GPU execution time",visualGate:"manual A/B required",activationGate:"host log / visible effect must be verified separately"};
}
if(process.argv[2]==='--self-test'){
 const a=v=>Array(180).fill(v),base={"unit":"ms","sampleType":"individual-native-frame","frameGeneration":false,"fpsCap":false,"hdr":false,"model":"neural","strength":0.35,"scene":"synthetic test","resolution":"1280x800","settings":"fixed"};
 const pair=(x,y,z)=>({before:a(x),active:a(y),after:a(z)});
 const tests=[[{...base,pairs:Array(3).fill(pair(20,20.8,20))},'pass'],[{...base,pairs:Array(3).fill(pair(20,22,20))},'fail'],[{...base,pairs:Array(3).fill(pair(20,20,22))},'inconclusive-baseline-drift'],[{...base,pairs:Array(2).fill(pair(20,20,20))},'reject'],[{...base,frameGeneration:true,pairs:Array(3).fill(pair(20,20,20))},'reject'],[{...base,pairs:Array(3).fill(pair(20,-1,20))},'reject'],[{...base,fpsCap:true,pairs:Array(3).fill(pair(20,20,20))},'reject'],[{...base,settings:'',pairs:Array(3).fill(pair(20,20,20))},'reject']];
 for(const [input,expected] of tests){let got;try{got=analyze(input).fpsGate}catch(e){got='reject'}if(got!==expected)throw Error(got+' != '+expected)}
 console.log('8/8 self-tests passed');
}else if(process.argv[2]){console.log(JSON.stringify(analyze(JSON.parse(fs.readFileSync(process.argv[2],'utf8'))),null,2))}else{console.error('Usage: node benchmark.mjs run.json | --self-test');process.exitCode=2}
