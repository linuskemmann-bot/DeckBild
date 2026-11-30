import {renderFacePair} from './render-faces.mjs';
import fs from 'node:fs';
function evaluateFaces(render,model){
 const w=model.weights, W=96,H=80,clamp=(x,l=0,h=1)=>Math.max(l,Math.min(h,x));
 const summary={}, seeds=[501,502,503,504,505,506,507,508];
 let n=0,partial=0;
 for(const seed of seeds){const p=render(seed,W,H);
 if(p.input.length!==W*H*3||p.regions.length!==W*H||p.target.length!==W*H*3)throw Error("shape");
 for(let y=0;y<H;y++)for(let x=0;x<W;x++){
  const k=y*W+x,idx=k*3,region=p.regions[k];
  if(p.valid[k]&&(p.depth[k]<=0||Math.abs(Math.hypot(...p.normals.slice(idx,idx+3))-1)>1e-7))throw Error("normal or depth");
  if(p.visibility[k]>0&&p.visibility[k]<1)partial++;
  const h=[];for(let j=0;j<8;j++){let v=w[216+j],a=j*27;for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++)for(let c=0;c<3;c++)v+=w[a++]*(p.input[(clamp(y+dy,0,H-1)*W+clamp(x+dx,0,W-1))*3+c]-.5);h.push(Math.max(0,v));}
  const s=summary[region]??={pixels:0,identitySum:0,studentSum:0};s.pixels++;n++;
  for(let c=0;c<3;c++){let a=w[248+c];for(let j=0;j<8;j++)a+=w[224+c*8+j]*h[j];const v=p.input[idx+c],t=p.target[idx+c],pred=clamp(v+clamp(a,-.35,.35));
  if(![v,t,pred].every(q=>Number.isFinite(q)&&q>=0&&q<=1))throw Error("range");
  s.identitySum+=Math.abs(v-t);s.studentSum+=Math.abs(pred-t);}
 }
 }
 const total=Object.values(summary).reduce((a,s)=>[a[0]+s.identitySum,a[1]+s.studentSum],[0,0]);
 return {seeds,width:W,height:H,pixels:n,partialVisibilityPixels:partial,overall:{identity:total[0]/(3*n),student:total[1]/(3*n)},regions:Object.fromEntries(Object.entries(summary).map(([k,s])=>[k,{pixels:s.pixels,identity:s.identitySum/(3*s.pixels),student:s.studentSum/(3*s.pixels)}]))};
}
const model=JSON.parse(fs.readFileSync(new URL('./student-v051.json',import.meta.url),'utf8'));console.log(JSON.stringify(evaluateFaces(renderFacePair,model),null,2));
