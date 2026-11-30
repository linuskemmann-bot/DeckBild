// CPU math reference only; not compiled shader testing.
function localLightTests(){
 const clamp=(v,l,h)=>Math.max(l,Math.min(h,v)), smooth=(a,b,x)=>{const t=clamp((x-a)/(b-a),0,1);return t*t*(3-2*t)}, L=p=>p[0]*.2126+p[1]*.7152+p[2]*.0722;
 function shade(p,n,b,strength,space=1){
  strength=clamp(strength,0,1);
  if(space>=2||strength<=0||p.slice(0,3).some(x=>x<0||x>1))return p.slice();
  const y=L(p), ns=n.map(L), mean=ns.reduce((s,x)=>s+x,0)/4, edge=Math.max(...ns.map(x=>Math.abs(x-y)));
  const protect=1-smooth(.065,.22,edge), mid=smooth(.025,.16,y)*(1-smooth(.72,.98,y));
  const broad=b.map(L), weights=broad.map(x=>1-smooth(.06,.24,Math.abs(x-y)));
  const surround=(broad.reduce((s,x,i)=>s+x*weights[i],0)+y*.5)/(weights.reduce((s,x)=>s+x,0)+.5);
  const relief=clamp(mean-surround,-.05,.05)*.36*protect*mid, detail=clamp(y-mean,-.035,.035)*.50*protect*mid;
  const fill=.075*y*(1-y)*(1-y)*mid*(1-smooth(.30,.75,surround)), highlight=-.025*smooth(.60,.96,y)*(1-y);
  const delta=clamp(detail+relief+fill+highlight,-.03,.03);
  if(y<.00001)return p.slice();
  const gain=Math.min(clamp((y+strength*delta)/y,.85,1.15),1/Math.max(...p.slice(0,3),.00001));
  return [...p.slice(0,3).map(x=>x*gain),p[3]];
 }
 let checks=0,seed=836723;const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const check=(v,m)=>{checks++;if(!v)throw Error(m)}, eq=(a,b)=>a.every((x,i)=>Math.abs(x-b[i])<1e-10);
 const gray=x=>[x,x,x,1], near=(x)=>Array(4).fill(gray(x));
 for(let i=0;i<10000;i++){
  const p=[rand(),rand(),rand(),rand()], n=Array.from({length:4},()=>[rand(),rand(),rand(),1]), b=Array.from({length:4},()=>[rand(),rand(),rand(),1]), q=shade(p,n,b,rand());
  check(eq(shade(p,n,b,0),p),'zero');
  check(eq(shade(p,n,b,1,2),p)&&eq(shade(p,n,b,1,3),p),'HDR bypass');
  check(q.slice(0,3).every(x=>Number.isFinite(x)&&x>=0&&x<=1+1e-12),'gamut');
  check(q[3]===p[3],'alpha');
  check(Math.abs(q[0]*p[1]-q[1]*p[0])<1e-10&&Math.abs(q[1]*p[2]-q[2]*p[1])<1e-10,'RGB ratio');
  check(Math.abs(L(q)-L(p))<=.0300000001,'luminance bound');
 }
 for(const x of [0,1])check(eq(shade(gray(x),near(x),near(x),1),gray(x)),'extreme');
 check(L(shade(gray(.18),near(.18),near(.18),1))>.18,'shadow lift');
 check(L(shade(gray(.85),near(.85),near(.85),1))<.85,'highlight compression');
 check(L(shade(gray(.42),near(.42),near(.36),1))>L(shade(gray(.42),near(.42),near(.48),1)),'surround response');
 check(eq(shade(gray(.2),near(.2),near(.95),1),shade(gray(.2),near(.2),near(.2),1)),'unrelated bright surround rejection');
 return {checks,randomPixels:10000};
}
console.log(localLightTests());
