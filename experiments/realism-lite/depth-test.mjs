// CPU math only; no GPU or ReShade compilation.
function depthTests(){
 const clamp=(v,l,h)=>Math.max(l,Math.min(h,v)), smooth=(a,b,x)=>{const t=clamp((x-a)/(b-a),0,1);return t*t*(3-2*t)}, valid=z=>z>0.00001&&z<.995;
 function shade(color,z,depths,strength=.35,confirmed=false,space=1){
  if(space>=2||!confirmed||strength<=0||color.slice(0,3).some(x=>x<0||x>1)||!valid(z)||!depths.every(valid))return color.slice();
  const den=Math.max(z,.001),diff=depths.map(d=>(z-d)/den);
  const response=diff.map(d=>smooth(.005,.04,d)*(1-smooth(.08,.20,Math.abs(d))));
  const cx=Math.max(0,(2*z-depths[0]-depths[1])/den),cy=Math.max(0,(2*z-depths[2]-depths[3])/den);
  const curvature=smooth(.005,.06,Math.max(cx,cy));
  const occ=response.reduce((a,b)=>a+b,0)/4*curvature;
  const darken=.12*clamp(strength,0,1)*clamp(occ,0,1);
  return [...color.slice(0,3).map(x=>x*(1-darken)),color[3]];
 }
 let checks=0,seed=72389;const random=()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
 const check=(v,m)=>{checks++;if(!v)throw Error(m)},eq=(a,b)=>a.every((x,i)=>Math.abs(x-b[i])<1e-10);
 for(let i=0;i<10000;i++){
  const p=[random(),random(),random(),random()],z=.01+random()*.8,ds=Array.from({length:4},()=>z*(.75+random()*.5)),s=random(),q=shade(p,z,ds,s,true);
  check(eq(shade(p,z,ds,s,false),p),'unconfirmed bypass');
  check(eq(shade(p,z,ds,0,true),p),'zero bypass');
  check(eq(shade(p,z,ds,1,true,2),p)&&eq(shade(p,z,ds,1,true,3),p),'HDR bypass');
  check(eq(shade(p,0,ds,1,true),p)&&eq(shade(p,z,[0,...ds.slice(1)],1,true),p),'invalid bypass');
  check(q.slice(0,3).every((x,j)=>Number.isFinite(x)&&x>=p[j]*.88-1e-12&&x<=p[j]+1e-12),'bounded darken');
  check(q[3]===p[3],'alpha');
  check(eq(shade(p,z,[z,z,z,z],1,true),p),'flat plane');
  check(eq(shade(p,z,[z*.95,z*1.05,z*.98,z*1.02],1,true),p),'linear slope');
 }
 const p=[.5,.4,.3,1];
 check(shade(p,.5,[.475,.475,.5,.5],1,true)[0]<p[0],'contact response');
 check(eq(shade(p,.5,[.2,.2,.2,.2],1,true),p),'silhouette suppression');
 return {checks,randomCases:10000};
}
console.log(depthTests());
