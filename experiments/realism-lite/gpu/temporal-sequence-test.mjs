// Synthetic translating surface, disocclusion and explicit light-change reset.
// This tests the CPU reference only, with known motion and depth.
import {temporalResidual} from './temporal-reference.mjs';
function sequenceTest(temporalResidual){
 const width=32,height=20,n=width*height,frames=36;
 let prev=null,history=null,errRaw=0,errFiltered=0,count=0,disoccMax=0,stepMax=0,stableRaw=0,stableFiltered=0,stableN=0;
 const scene=t=>{
  const current=new Float32Array(n*3),truth=new Float32Array(n*3),depth=new Float32Array(n),motion=new Float32Array(n*2),valid=new Uint8Array(n).fill(1);
  const x0=2+t%16, light=t>=18?.10:.035;
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
   const i=y*width+x,object=x>=x0&&x<x0+10&&y>=4&&y<15;
   depth[i]=object?2:6;motion[2*i]=object&&t%16!==0?-1:0;
   const v=object?light+.005*Math.sin((x-x0)*.4+y*.2):.002;
   for(let c=0;c<3;c++){truth[3*i+c]=v;current[3*i+c]=v+.004*((t+x+y+c)%2?1:-1);}
  }
  return {current,truth,depth,motion,valid};
 };
 for(let t=0;t<frames;t++){
  const d=scene(t),reset=t%16===0||t===18;
  const result=temporalResidual({width,height,current:d.current,previous:history,motion:d.motion,depth:d.depth,previousDepth:prev?.depth,valid:d.valid,previousValid:prev?.valid,confirmed:!!prev,reset});
  for(let i=0;i<n;i++){
   const x=i%width,px=x+d.motion[2*i],j=i-x+px,disocc=prev&&px>=0&&px<width&&prev.depth[j]!==d.depth[i];
   for(let c=0;c<3;c++){
    const k=3*i+c;errRaw+=Math.abs(d.current[k]-d.truth[k]);errFiltered+=Math.abs(result.out[k]-d.truth[k]);count++;
    if(disocc)disoccMax=Math.max(disoccMax,Math.abs(result.out[k]-d.current[k]));
    if(t===18)stepMax=Math.max(stepMax,Math.abs(result.out[k]-d.current[k]));
    if(prev&&!reset&&!disocc&&d.depth[i]===6){stableRaw+=Math.abs(d.current[k]-prev.current[k]);stableFiltered+=Math.abs(result.out[k]-history[k]);stableN++;}
   }
  }
  prev=d;history=result.out;
 }
 const out={frames,width,height,rawMAE:errRaw/count,filteredMAE:errFiltered/count,stableBackgroundRawDelta:stableRaw/stableN,stableBackgroundFilteredDelta:stableFiltered/stableN,disocclusionHistoryLeakMax:disoccMax,resetLightingHistoryLeakMax:stepMax};
 if(!(out.filteredMAE<out.rawMAE&&out.stableBackgroundFilteredDelta<out.stableBackgroundRawDelta&&disoccMax<1e-7&&stepMax<1e-7))throw Error(JSON.stringify(out));
 return out;
}
console.log(JSON.stringify(sequenceTest(temporalResidual),null,2));
