// Original DeckBild temporal residual research. Motion = current pixel to previous pixel, in pixel units.
// Depth must be comparable positive linear view depth in the same units; moving camera requires host-provided reprojection-compatible depth.
function temporalResidual({width,height,current,previous,motion,depth,previousDepth,valid,previousValid,confirmed=false,reset=false,generatedFrame=false,weight=.65}){
 const n=width*height;
 if(!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||!Number.isSafeInteger(n)||current.length!==3*n)throw Error("bad current dimensions");
 const out=Float32Array.from(current,x=>Number.isFinite(x)?Math.max(-.15,Math.min(.15,x)):0);
 if(!confirmed||reset||generatedFrame)return {out,accepted:0};
 if(previous?.length!==3*n||motion?.length!==2*n||depth?.length!==n||previousDepth?.length!==n||valid?.length!==n||previousValid?.length!==n||!Number.isFinite(weight))return {out,accepted:0};
 let accepted=0;weight=Math.max(0,Math.min(.75,weight));
 for(let y=0;y<height;y++)for(let x=0;x<width;x++){
  const i=y*width+x;
  if(valid[i]!==1||!Number.isFinite(depth[i])||depth[i]<=0)continue;
  const px=x+motion[2*i],py=y+motion[2*i+1];
  if(!Number.isFinite(px)||!Number.isFinite(py)||px<0||py<0||px>width-1||py>height-1)continue;
  const bx=Math.floor(px),by=Math.floor(py),fx=px-bx,fy=py-by;
  let h=[0,0,0],ok=true;
  for(let dy=0;dy<2;dy++)for(let dx=0;dx<2;dx++){
   const a=(dx?fx:1-fx)*(dy?fy:1-fy);if(a===0)continue;
   const j=Math.min(height-1,by+dy)*width+Math.min(width-1,bx+dx);
   const z=previousDepth[j];
   if(previousValid[j]!==1||!Number.isFinite(z)||z<=0||Math.abs(z-depth[i])>Math.max(.02,.015*depth[i])){ok=false;continue;}
   for(let c=0;c<3;c++){const r=previous[3*j+c];if(!Number.isFinite(r)||Math.abs(r)>.150001)ok=false;else h[c]+=a*r;}
  }
  if(!ok||weight===0)continue;
  if([0,1,2].some(c=>!Number.isFinite(current[3*i+c])||Math.abs(current[3*i+c])>.150001))continue;
  // Do not blend past a local current residual envelope, including a small epsilon.
  for(let c=0;c<3;c++){
   let lo=out[3*i+c],hi=lo;
   for(let dy=-1;dy<=1;dy++)for(let dx=-1;dx<=1;dx++){
    const sx=x+dx,sy=y+dy;if(sx<0||sy<0||sx>=width||sy>=height)continue;
    const j=sy*width+sx;
    if(valid[j]!==1||!Number.isFinite(depth[j])||Math.abs(depth[j]-depth[i])>Math.max(.02,.015*depth[i]))continue;
    const r=current[3*j+c];if(Number.isFinite(r)&&Math.abs(r)<=.150001){lo=Math.min(lo,r);hi=Math.max(hi,r);}
   }
   const bounded=Math.max(lo-.005,Math.min(hi+.005,h[c]));
   // Large residual disagreements are likely lighting/scene changes.
   const diff=Math.abs(bounded-current[3*i+c]),rawDiff=Math.abs(h[c]-current[3*i+c]);
   const a=weight*Math.max(0,1-rawDiff/.08);
   out[3*i+c]=Math.max(-.15,Math.min(.15,current[3*i+c]+a*(bounded-current[3*i+c])));
  }
  accepted++;
 }
 return {out,accepted};
}
function selfTest(){
 const width=7,height=5,n=width*height,center=2*width+3;
 const arr=(m,v)=>new Float32Array(m).fill(v);
 const base=()=>({width,height,current:arr(n*3,.02),previous:arr(n*3,.024),motion:arr(n*2,0),depth:arr(n,2),previousDepth:arr(n,2),valid:new Uint8Array(n).fill(1),previousValid:new Uint8Array(n).fill(1),confirmed:true});
 let passed=0;const check=(name,fn)=>{if(!fn())throw Error(name);passed++;};
 const val=d=>temporalResidual(d).out[3*center],near=(a,b)=>Math.abs(a-b)<1e-6;
 check("static blend",()=>val(base())>.02&&val(base())<.024);
 check("unconfirmed",()=>{const d=base();d.confirmed=false;return near(val(d),.02)});
 check("reset",()=>{const d=base();d.reset=true;return near(val(d),.02)});
 check("generated",()=>{const d=base();d.generatedFrame=true;return near(val(d),.02)});
 check("missing motion",()=>{const d=base();delete d.motion;return near(val(d),.02)});
 check("invalid current mask",()=>{const d=base();d.valid[center]=0;return near(val(d),.02)});
 check("invalid history mask",()=>{const d=base();d.previousValid[center]=0;return near(val(d),.02)});
 check("disocclusion",()=>{const d=base();d.previousDepth[center]=5;return near(val(d),.02)});
 check("offscreen",()=>{const d=base();d.motion[2*center]=100;return near(val(d),.02)});
 check("NaN motion",()=>{const d=base();d.motion[2*center]=NaN;return near(val(d),.02)});
 check("NaN history",()=>{const d=base();d.previous[3*center]=NaN;return near(val(d),.02)});
 check("motion reprojection",()=>{const d=base();d.previous.fill(.02);d.previous[3*(center+1)]=.024;d.motion[2*center]=1;return val(d)>.02});
 check("subpixel reprojection",()=>{const d=base();d.previous.fill(.02);d.previous[3*(center+1)]=.024;d.motion[2*center]=.5;return val(d)>.0205&&val(d)<.022});
 check("partial invalid bilinear",()=>{const d=base();d.motion[2*center]=.5;d.previousValid[center+1]=0;return near(val(d),.02)});
 check("large history rejection",()=>{const d=base();d.previous.fill(.14);return near(val(d),.02)});
 check("residual bounds",()=>{const d=base();d.current.fill(.2);return temporalResidual(d).out.every(x=>x<=.150001&&x>=-.150001)});
 check("finite fallback",()=>{const d=base();d.current[3*center]=NaN;return val(d)===0});
 check("zero weight",()=>{const d=base();d.weight=0;return near(val(d),.02)});
 return {passed,scope:"deterministic synthetic CPU reference, not game motion data"};
}
export {temporalResidual,selfTest};
if(process.argv.includes('--self-test'))console.log(JSON.stringify(selfTest(),null,2));
