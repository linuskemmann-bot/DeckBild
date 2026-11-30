// Original CPU mixed-scene training; fixed splits, no third-party weights.
import {renderPair} from './render-pairs.mjs';
import {renderFacePair} from './render-faces.mjs';
import fs from 'node:fs';
function trainMixed(sphere,face,old){
 const D=27,H=12,O=3,B0=D*H,W1=B0+H,B1=W1+H*O,P=B1+O;
 let seed=84621;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const clamp=(v,l=0,h=1)=>Math.max(l,Math.min(h,v));
 const protect=new Set(["background","eye","iris","hair","brow","lips"]);
 function scenes(kind,seeds){
  return seeds.map(seed=>{
   const p=kind==="face"?face(seed,96,80):sphere(seed,96,60),n=p.width*p.height,f=new Float32Array(n*D),target=new Float32Array(n*3);
   const groups={};
   for(let y=0;y<p.height;y++)for(let x=0;x<p.width;x++){
    const i=y*p.width+x;let k=i*D;
    for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){const j=(clamp(y+dy,0,p.height-1)*p.width+clamp(x+dx,0,p.width-1))*3;for(let c=0;c<3;c++)f[k++]=p.input[j+c]-.5;}
    const region=p.regions?p.regions[i]:p.valid[i]?"geometry":"background";
    (groups[region]??=[]).push(i);
    for(let c=0;c<3;c++)target[i*3+c]=p.target[i*3+c]-p.input[i*3+c];
   }
   return {kind,p,f,target,groups,keys:Object.keys(groups)};
  });
 }
 const seq=(start,n)=>Array.from({length:n},(_,i)=>start+i);
 const train=[scenes("sphere",seq(610,12)),scenes("face",seq(710,16))];
 const val=[...scenes("sphere",seq(810,4)),...scenes("face",seq(820,4))];
 const test=[...scenes("sphere",seq(910,6)),...scenes("face",seq(920,6))];
 const w=new Float64Array(P),m=new Float64Array(P),v=new Float64Array(P),g=new Float64Array(P),h=new Float64Array(H),o=new Float64Array(O),e=new Float64Array(O);
 for(let i=0;i<B0;i++)w[i]=(rand()-.5)*.24;
 for(let i=W1;i<B1;i++)w[i]=(rand()-.5)*.12;
 function forward(f,k,weights,hidden,out){
  const n=hidden.length,b0=D*n,w1=b0+n,b1=w1+n*3;
  for(let j=0;j<n;j++){let a=weights[b0+j];for(let i=0;i<D;i++)a+=weights[j*D+i]*f[k+i];hidden[j]=Math.max(0,a);}
  for(let c=0;c<3;c++){let a=weights[b1+c];for(let j=0;j<n;j++)a+=weights[w1+c*n+j]*hidden[j];out[c]=a;}
 }
 const steps=5200,batch=64;
 // 50/50 family sampling; half of face draws stratified by region.
 // Protected-region correction penalty intentionally trades off teacher matching against safety.
 for(let t=1;t<=steps;t++){
  g.fill(0);
  for(let z=0;z<batch;z++){
   const family=train[z%2],s=family[Math.floor(rand()*family.length)];
   const regionDraw=s.kind==="face"&&rand()<.5;
   let p,region;
   if(regionDraw){region=s.keys[Math.floor(rand()*s.keys.length)];const a=s.groups[region];p=a[Math.floor(rand()*a.length)];}
   else{p=Math.floor(rand()*s.p.width*s.p.height);region=s.p.regions?s.p.regions[p]:s.p.valid[p]?"geometry":"background";}
   const isProtected=protect.has(region),lambda=region==="background"?5:isProtected?2:0,weight=isProtected?1.5:1,k=p*D;
   forward(s.f,k,w,h,o);
   for(let c=0;c<3;c++){
    const target=s.target[p*3+c];
    e[c]=2*weight*((o[c]-target)+lambda*o[c])/(3*batch);
    g[B1+c]+=e[c];for(let j=0;j<H;j++)g[W1+c*H+j]+=e[c]*h[j];
   }
   for(let j=0;j<H;j++){if(h[j]<=0)continue;let a=0;for(let c=0;c<3;c++)a+=e[c]*w[W1+c*H+j];g[B0+j]+=a;for(let i=0;i<D;i++)g[j*D+i]+=a*s.f[k+i];}
  }
  const lr=t<3500?.0025:.001,a=1-Math.pow(.9,t),b=1-Math.pow(.999,t);
  for(let i=0;i<P;i++){m[i]=.9*m[i]+.1*g[i];v[i]=.999*v[i]+.001*g[i]*g[i];w[i]-=lr*(m[i]/a)/(Math.sqrt(v[i]/b)+1e-8);}
 }
 const ho=new Float64Array(8),oo=new Float64Array(3);
 function evaluate(set){
  const result={};for(const s of set){
   const f=result[s.kind]??={all:[0,0,0,0],regions:{}};
   for(let p=0;p<s.p.width*s.p.height;p++){
    forward(s.f,p*D,w,h,o);forward(s.f,p*D,old.weights,ho,oo);
    const region=s.p.regions?s.p.regions[p]:s.p.valid[p]?"geometry":"background",r=f.regions[region]??=[0,0,0,0];
    for(let c=0;c<3;c++){const k=p*3+c,x=s.p.input[k],y=s.p.target[k],errors=[Math.abs(x-y),Math.abs(clamp(x+clamp(oo[c],-.35,.35))-y),Math.abs(clamp(x+clamp(o[c],-.15,.15))-y)];
     for(const a of [f.all,r]){a[0]++;for(let j=0;j<3;j++)a[j+1]+=errors[j];}
    }
   }
  }
  const fmt=a=>({pixels:a[0]/3,identity:a[1]/a[0],old:a[2]/a[0],mixed:a[3]/a[0]});
  return Object.fromEntries(Object.entries(result).map(([k,f])=>[k,{all:fmt(f.all),regions:Object.fromEntries(Object.entries(f.regions).map(([r,a])=>[r,fmt(a)]))}]));
 }
 return {architecture:"3x3 RGB conv 3->12, ReLU, 1x1 12->3 RGB residual",parameters:P,macsPerPixel:D*H+H*O,steps,batch,seed:84621,trainSeeds:{sphere:seq(610,12),face:seq(710,16)},validationSeeds:{sphere:seq(810,4),face:seq(820,4)},testSeeds:{sphere:seq(910,6),face:seq(920,6)},loss:"region-weighted MSE + protected-region zero-residual penalty; labels training only; inference residual clipped +/-0.15",validation:evaluate(val),test:evaluate(test),weights:Array.from(w)};
}
const old=JSON.parse(fs.readFileSync(new URL('./student-v051.json',import.meta.url),'utf8'));const result=trainMixed(renderPair,renderFacePair,old);console.log(JSON.stringify({...result,weights:undefined},null,2));if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify(result,null,2)+'\n',{flag:'wx'});
