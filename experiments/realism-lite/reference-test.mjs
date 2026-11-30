// CPU reference only: not a shader compilation or GPU test.
function referenceTests(){
  const clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
  const smooth=(a,b,x)=>{const t=clamp((x-a)/(b-a),0,1);return t*t*(3-2*t)};
  const luma=c=>0.2126*c[0]+0.7152*c[1]+0.0722*c[2];
  function shade(src,neighbors,strength,space=1){
    strength=clamp(strength,0,1);
    if(space>=2||strength<=0||src.slice(0,3).some(x=>x<0||x>1)) return src.slice();
    const y=luma(src), ns=neighbors.map(luma), mean=ns.reduce((a,b)=>a+b,0)/4;
    const edge=Math.max(...ns.map(n=>Math.abs(n-y)));
    const protect=1-smooth(0.08,0.25,edge);
    const mid=smooth(0.02,0.15,y)*(1-smooth(0.72,0.98,y));
    const detail=clamp(y-mean,-0.035,0.035)*0.65*protect*mid;
    const fill=0.055*y*(1-y)*(1-y)*mid;
    const target=clamp(y+strength*(detail+fill),0,1);
    if(y<0.00001)return src.slice();
    const gain=Math.min(clamp(target/Math.max(y,0.00001),0.85,1.15),1/Math.max(...src.slice(0,3),0.00001));
    return [...src.slice(0,3).map(v=>v*gain),src[3]];
  }
  let checks=0, seed=1234567;
  const rand=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
  const check=(v,m)=>{checks++;if(!v)throw Error(m)};
  const eq=(a,b)=>a.every((v,i)=>Math.abs(v-b[i])<1e-10);
  for(let i=0;i<10000;i++){
    const p=[rand(),rand(),rand(),rand()];
    const n=Array.from({length:4},()=>[rand(),rand(),rand(),1]);
    const q=shade(p,n,rand());
    check(eq(shade(p,n,0),p),"off identity");
    check(eq(shade(p,n,1,2),p)&&eq(shade(p,n,1,3),p),"HDR bypass");
    check(q.slice(0,3).every(v=>Number.isFinite(v)&&v>=0&&v<=1+1e-12),"gamut");
    check(q[3]===p[3],"alpha");
    check(Math.abs(q[0]*p[1]-q[1]*p[0])<1e-10 && Math.abs(q[1]*p[2]-q[2]*p[1])<1e-10,"RGB ratios");
    check(Math.abs(luma(q)-luma(p))<=0.031,"bounded luma change");
  }
  for(const p of [[0,0,0,1],[1,1,1,1],[1,0,0,1],[0,1,0,1],[0,0,1,1],[-0.1,0.4,0.4,1],[1.2,0.4,0.4,1]])check(eq(shade(p,[p,p,p,p],1),p),"extreme identity");
  return {checks,randomPixels:10000};
}
console.log(referenceTests());
