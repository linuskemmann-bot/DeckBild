// Research reference only: a conservative bridge from verified scene-linear
// pre-exposed HDR to the existing SDR student. Not an HDR-trained model.
// Exposure convention: storedRGB = sceneRGB * preExposure. Never assume
// this from the display HDR toggle or the FFX HDR flag alone.
const luma=v=>v[0]*.2126+v[1]*.7152+v[2]*.0722;
const finiteRGB=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const encode=x=>x<=.0031308?12.92*x:1.055*Math.pow(x,1/2.4)-.055;
const decode=x=>x<=.04045?x/12.92:Math.pow((x+.055)/1.055,2.4);
function prepare(rgb,context){
 if(!finiteRGB(rgb)||rgb.some(x=>x<0||x>65504)||!context||context.linearRec709!==true||
    context.exposureConvention!=="stored=scene*preExposure"||!Number.isFinite(context.preExposure)||
    context.preExposure<1/1024||context.preExposure>1024)return null;
 const scene=rgb.map(x=>x/context.preExposure),peak=Math.max(...scene);
 if(!Number.isFinite(peak)||peak>65504)return null;
 // Compress by peak, preserving channel ratios in the compressed linear domain.
 const code=scene.map(x=>encode(x/(1+peak)));
 return {code,preExposure:context.preExposure,source:rgb.slice()};
}
function apply(rgb,delta,context,strength=1){
 const p=prepare(rgb,context);
 if(!p||!finiteRGB(delta)||delta.some(x=>Math.abs(x)>.15004)||!Number.isFinite(strength))return {rgb,applied:false,gain:1};
 const old=luma(p.code.map(decode)),next=luma(p.code.map((x,i)=>decode(clamp(x+delta[i]*clamp(strength,0,1),0,1))));
 // No additive energy in black; shadow floor and peak attenuation reduce
 // extreme gain on deep shadows and bright, highly compressed highlights.
 if(old<.002||Math.max(...delta.map(Math.abs))===0||strength<=0)return {rgb,applied:false,gain:1};
 const attenuation=clamp(old/.025,0,1)*clamp((1-old)/.2,0,1);
 const maxGain=Math.min(1.08,65504/Math.max(...rgb));
 const gain=clamp(1+clamp(next/old-1,-.08,.08)*attenuation,.92,maxGain);
 return {rgb:rgb.map(x=>x*gain),applied:gain!==1,gain};
}
function selfTest(){
 const ctx={linearRec709:true,exposureConvention:"stored=scene*preExposure",preExposure:2};
 const assert=(x,m)=>{if(!x)throw Error(m)};
 let state=42;const rand=()=>{state=(Math.imul(state,1664525)+1013904223)>>>0;return state/4294967296};
 for(let i=0;i<10000;i++){
   const rgb=Array.from({length:3},()=>Math.pow(10,rand()*6-4));
   const delta=Array.from({length:3},()=>rand()*.3-.15);
   const p=prepare(rgb,ctx);assert(p&&p.code.every(x=>x>=0&&x<=1),"mapping");
   const q=prepare(rgb.map(x=>x*2),{...ctx,preExposure:4});
   assert(q.code.every((x,j)=>Math.abs(x-p.code[j])<1e-12),"exposure equivalence");
   const identity=apply(rgb,[0,0,0],ctx);assert(identity.rgb.every((x,j)=>Object.is(x,rgb[j]))&&!identity.applied,"identity");
   const out=apply(rgb,delta,ctx);assert(out.gain>=.92&&out.gain<=1.08&&out.rgb.every(x=>Number.isFinite(x)&&x>=0&&x<=65504),"bounded");
   assert(out.rgb.every((x,j)=>Math.abs(x/rgb[j]-out.gain)<1e-12),"channel ratio");
 }
 for(const bad of [{...ctx,linearRec709:false},{...ctx,preExposure:0},{...ctx,exposureConvention:"unknown"}]){
   assert(!prepare([1,2,3],bad)&&!apply([1,2,3],[.1,.1,.1],bad).applied,"unknown bypass");
 }
 for(const rgb of [[0,0,0],[65504,65504,65504],[-1,0,1],[NaN,1,1]]){
   const out=apply(rgb,[.15,.15,.15],ctx);
   assert(out.rgb.every((x,j)=>Object.is(x,rgb[j])),"extreme identity");
 }
 return {random_cases:10000,explicit_bypass_cases:7,scope:"numeric CPU reference only; no HDR model training or gameplay"};
}
export {prepare,apply,selfTest};
if(process.argv.includes("--self-test"))console.log(JSON.stringify(selfTest()));
