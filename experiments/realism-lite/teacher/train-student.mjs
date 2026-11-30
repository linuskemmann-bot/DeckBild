// Original CPU training; fixed splits, no external weights.
import {renderPair} from './render-pairs.mjs';
import fs from 'node:fs';
function trainStudent(renderPair){
 const width=96,height=60,D=27,H=8,O=3,params=D*H+H+H*O+O;
 let seed=90317;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const clamp=(v,l=0,h=1)=>Math.max(l,Math.min(h,v));
 function data(seeds){
  return seeds.map(s=>{
   const p=renderPair(s,width,height),n=width*height,f=new Float32Array(n*D),target=new Float32Array(n*3);
   for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    let k=(y*width+x)*D;
    for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
     const i=(clamp(y+dy,0,height-1)*width+clamp(x+dx,0,width-1))*3;
     for(let c=0;c<3;c++)f[k++]=p.input[i+c]-.5;
    }
    const i=(y*width+x)*3;
    for(let c=0;c<3;c++)target[i+c]=p.target[i+c]-p.input[i+c];
   }
   return {p,f,target};
  });
 }
 const train=data(Array.from({length:12},(_,i)=>10+i)),val=data([22,23,24,25]),test=data([101,102,103,104,105,106,107,108]);
 const w=new Float64Array(params),m=new Float64Array(params),v=new Float64Array(params),g=new Float64Array(params);
 const b0=D*H,w1=b0+H,b1=w1+H*O;
 for(let i=0;i<b0;i++)w[i]=(rand()-.5)*.24;
 for(let i=w1;i<b1;i++)w[i]=(rand()-.5)*.12;
 const hidden=new Float64Array(H),out=new Float64Array(O),err=new Float64Array(O);
 function forward(f,k){
  for(let j=0;j<H;j++){let a=w[b0+j];for(let i=0;i<D;i++)a+=w[j*D+i]*f[k+i];hidden[j]=Math.max(0,a)}
  for(let c=0;c<O;c++){let a=w[b1+c];for(let j=0;j<H;j++)a+=w[w1+c*H+j]*hidden[j];out[c]=a}
 }
 let sums=Array.from({length:3},()=>[0,0,0,0,0]);
 for(const s of train)for(let i=0;i<s.p.input.length;i++){const c=i%3,x=s.p.input[i],y=s.p.target[i],a=sums[c];a[0]++;a[1]+=x;a[2]+=y;a[3]+=x*x;a[4]+=x*y;}
 const affine=sums.map(([n,x,y,xx,xy])=>{const a=(n*xy-x*y)/(n*xx-x*x);return [a,(y-a*x)/n]});
 const steps=2200,batch=48;
 for(let t=1;t<=steps;t++){
  g.fill(0);
  for(let z=0;z<batch;z++){
   const s=train[Math.floor(rand()*train.length)],p=Math.floor(rand()*width*height),k=p*D;
   forward(s.f,k);
   for(let c=0;c<O;c++){err[c]=2*(out[c]-s.target[p*3+c])/(O*batch);g[b1+c]+=err[c];for(let j=0;j<H;j++)g[w1+c*H+j]+=err[c]*hidden[j]}
   for(let j=0;j<H;j++){if(hidden[j]<=0)continue;let e=0;for(let c=0;c<O;c++)e+=err[c]*w[w1+c*H+j];g[b0+j]+=e;for(let i=0;i<D;i++)g[j*D+i]+=e*s.f[k+i]}
  }
  const lr=t<1500?.003:.0015, a=1-Math.pow(.9,t),b=1-Math.pow(.999,t);
  for(let i=0;i<params;i++){m[i]=.9*m[i]+.1*g[i];v[i]=.999*v[i]+.001*g[i]*g[i];w[i]-=lr*(m[i]/a)/(Math.sqrt(v[i]/b)+1e-8)}
 }
 function evaluate(set){
  const accum={identity:0,affine:0,student:0,geometryStudent:0,geometryIdentity:0,geometryAffine:0,backgroundStudent:0,backgroundAffine:0,backgroundIdentity:0,n:0,geo:0,bg:0};
  const scenes=[];
  for(const s of set){let e0=0,e1=0,e2=0,n=0;
   for(let p=0;p<width*height;p++){forward(s.f,p*D);
    for(let c=0;c<3;c++){const i=p*3+c,x=s.p.input[i],y=s.p.target[i],base=Math.abs(x-y),aff=Math.abs(clamp(affine[c][0]*x+affine[c][1])-y),pred=clamp(x+clamp(out[c],-.35,.35)),e=Math.abs(pred-y);
     accum.identity+=base;accum.affine+=aff;accum.student+=e;accum.n++;
     if(s.p.valid[p]){accum.geo++;accum.geometryStudent+=e;accum.geometryIdentity+=base;accum.geometryAffine+=aff}
     else{accum.bg++;accum.backgroundStudent+=e;accum.backgroundAffine+=aff;accum.backgroundIdentity+=base}
     e0+=base;e1+=aff;e2+=e;n++;
    }
   }scenes.push({seed:s.p.seed,identity:e0/n,affine:e1/n,student:e2/n});
  }
  return {scenes,mae:{identity:accum.identity/accum.n,affine:accum.affine/accum.n,student:accum.student/accum.n},geometryMae:{identity:accum.geometryIdentity/accum.geo,affine:accum.geometryAffine/accum.geo,student:accum.geometryStudent/accum.geo},backgroundMae:{identity:accum.backgroundIdentity/accum.bg,affine:accum.backgroundAffine/accum.bg,student:accum.backgroundStudent/accum.bg}};
 }
 return {architecture:"3x3 RGB convolution 3->8, ReLU, 1x1 8->3 RGB residual",width,height,params,macsPerPixel:D*H+H*O,steps,batch,seed:90317,trainSeeds:train.map(s=>s.p.seed),validation:evaluate(val),test:evaluate(test),affine,weights:Array.from(w)};
}
const result=trainStudent(renderPair);
console.log(JSON.stringify({...result,weights:undefined},null,2));
if(process.argv[2])fs.writeFileSync(process.argv[2],JSON.stringify(result,null,2)+'\n',{flag:'wx'});
