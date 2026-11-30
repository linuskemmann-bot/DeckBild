// Original CPU reference for residual reconstruction; no GPU timing.
import {renderPair} from './render-pairs.mjs';
import fs from 'node:fs';
function reconstructTests(renderPair,model){
 const w=model.weights, W=192,H=120,clamp=(x,l=0,h=1)=>Math.max(l,Math.min(h,x));
 function evaluate(seed,scale,mode){
  const p=renderPair(seed,W,H),lw=W/scale,lh=H/scale,low=new Float32Array(lw*lh*3),delta=new Float32Array(low.length);
  for(let y=0;y<lh;y++)for(let x=0;x<lw;x++)for(let c=0;c<3;c++){
   let sum=0;for(let j=0;j<scale;j++)for(let i=0;i<scale;i++)sum+=p.input[((y*scale+j)*W+x*scale+i)*3+c];
   low[(y*lw+x)*3+c]=sum/(scale*scale);
  }
  for(let y=0;y<lh;y++)for(let x=0;x<lw;x++){
   const h=[];for(let j=0;j<8;j++){let v=w[216+j],k=j*27;for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++)for(let c=0;c<3;c++)v+=w[k++]*(low[(clamp(y+dy,0,lh-1)*lw+clamp(x+dx,0,lw-1))*3+c]-.5);h.push(Math.max(0,v));}
   for(let c=0;c<3;c++){let a=w[248+c];for(let j=0;j<8;j++)a+=w[224+c*8+j]*h[j];delta[(y*lw+x)*3+c]=clamp(a,-.35,.35)}
  }
  let sum=0,bg=0,edge=0,n=0,nb=0,ne=0,geo=0,ng=0;const image=new Float32Array(p.input.length);
  for(let y=0;y<H;y++)for(let x=0;x<W;x++){
   const k=y*W+x,idx=k*3,u=(x+.5)/scale-.5,v=(y+.5)/scale-.5,ix=Math.floor(u),iy=Math.floor(v),fx=u-ix,fy=v-iy;
   let d=[0,0,0],total=0;
   for(let j=0;j<2;j++)for(let i=0;i<2;i++){
    const q=(clamp(iy+j,0,lh-1)*lw+clamp(ix+i,0,lw-1))*3;
    let weight=(i?fx:1-fx)*(j?fy:1-fy);
    if(mode==="guided"){let dist=0;for(let c=0;c<3;c++)dist+=(p.input[idx+c]-low[q+c])**2;weight*=Math.exp(-dist/.0128)}
    total+=weight;for(let c=0;c<3;c++)d[c]+=weight*delta[q+c];
   }
   const confidence=mode==="guided"?Math.min(1,total/.25):1;
   const isEdge=[x>0?k-1:k,x<W-1?k+1:k,y>0?k-W:k,y<H-1?k+W:k].some(q=>p.material[q]!==p.material[k]);
   for(let c=0;c<3;c++){
    const correction=mode==="off"?0:mode==="oracle"&&!p.valid[k]?0:d[c]/Math.max(total,1e-12)*confidence;
    const a=clamp(p.input[idx+c]+correction),err=Math.abs(a-p.target[idx+c]);image[idx+c]=a;sum+=err;n++;
    if(p.valid[k]){geo+=err;ng++}else{bg+=err;nb++}if(isEdge){edge+=err;ne++}
   }
  }
  return {mae:sum/n,geometry:geo/ng,background:bg/Math.max(1,nb),edges:edge/Math.max(1,ne)};
 }
 const validationSeeds=[201,202,203,204], testSeeds=[301,302,303,304,305,306];
 const configs=[["off",1,"off"],["native",1,"bilinear"],["half-bilinear",2,"bilinear"],["half-guided",2,"guided"],["quarter-bilinear",4,"bilinear"],["quarter-guided",4,"guided"],["quarter-oracle",4,"oracle"]];
 function split(seeds){return Object.fromEntries(configs.map(([name,scale,mode])=>{const rows=seeds.map(s=>evaluate(s,scale,mode));return [name,Object.fromEntries(Object.keys(rows[0]).map(k=>[k,rows.reduce((v,r)=>v+r[k],0)/rows.length]))]}))}
 return {width:W,height:H,validationSeeds,testSeeds,validation:split(validationSeeds),test:split(testSeeds),note:"oracle uses true background mask and bilinear reconstruction, diagnostic only; not a runtime candidate"};
}
const model=JSON.parse(fs.readFileSync(new URL('./student-v051.json',import.meta.url),'utf8'));const report=reconstructTests(renderPair,model);console.log(JSON.stringify(report,null,2));
