// Original analytic ray-traced paired scene generator, no external assets.
import fs from 'node:fs';
import path from 'node:path';
function renderPair(seed,width=96,height=60){
  if(!Number.isInteger(seed)||!Number.isInteger(width)||!Number.isInteger(height)||width<16||height<16||width>640||height>400)throw Error("invalid render size/seed");
  let state=seed>>>0;
  const rand=()=>{state=(Math.imul(state,1664525)+1013904223)>>>0;return state/4294967296};
  const add=(a,b)=>a.map((v,i)=>v+b[i]), sub=(a,b)=>a.map((v,i)=>v-b[i]), mul=(a,s)=>a.map(v=>v*s);
  const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0), norm=a=>mul(a,1/Math.sqrt(Math.max(dot(a,a),1e-20)));
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
  const mats=[{color:[.40,.34,.26],rough:.85,metal:0},{color:[.55,.28,.19],rough:.6,metal:0},{color:[.28,.13,.07],rough:.48,metal:0},{color:[.65,.68,.71],rough:.24,metal:.85},{color:[.13,.31,.23],rough:.92,metal:0}];
  const balls=[-1.6,0,1.6].map((x,i)=>{const r=.49+rand()*.23;return {p:[x+(rand()-.5)*.24,r, (rand()-.5)*.65],r,id:1+((i+seed%4)%4)}});
  const eye=[(rand()-.5)*2,2.1+rand()*.6,5.4], forward=norm(sub([0,.65,0],eye)), right=norm(cross(forward,[0,1,0])), up=cross(right,forward);
  const light=[-3+rand()*2,4+rand()*2,1.8+rand()*2], tint=[1,.94+rand()*.06,.84+rand()*.15];
  function hit(o,d,limit=Infinity){
    let t=limit,obj=-1;
    if(d[1]<-1e-8){const g=-o[1]/d[1];if(g>1e-4&&g<t){t=g;obj=0}}
    for(let i=0;i<balls.length;i++){
      const b=balls[i],q=sub(o,b.p),k=dot(q,d),disc=k*k-dot(q,q)+b.r*b.r;
      if(disc>=0){const s=Math.sqrt(disc);let v=-k-s;if(v<=1e-4)v=-k+s;if(v>1e-4&&v<t){t=v;obj=i+1}}
    }
    return {t,obj};
  }
  const input=[],target=[],depth=[],normals=[],material=[],visibility=[],valid=[];
  const encode=x=>clamp(x<=.0031308?12.92*x:1.055*Math.pow(x,1/2.4)-.055);
  const taps=[[0,0],[-.65,-.65],[.65,-.65],[-.65,.65],[.65,.65],[-.9,0],[.9,0],[0,-.9],[0,.9]];
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const d=norm(add(forward,add(mul(right,(2*(x+.5)/width-1)*width/height*.40),mul(up,(1-2*(y+.5)/height)*.40))));
    const h=hit(eye,d);
    if(h.obj<0){const bg=[.18,.24,.31].map(encode);input.push(...bg);target.push(...bg);depth.push(0);normals.push(0,0,0);material.push(-1);visibility.push(1);valid.push(0);continue}
    const p=add(eye,mul(d,h.t)), b=balls[h.obj-1], n=h.obj===0?[0,1,0]:norm(sub(p,b.p)), id=h.obj===0?0:b.id,m=mats[id],o=add(p,mul(n,.001)),view=mul(d,-1);
    const l=norm(sub(light,p)), ndl=Math.max(0,dot(n,l));
    const dist=Math.sqrt(dot(sub(light,p),sub(light,p)));
    const hard=hit(o,l,dist-.002).obj<0?1:0;
    const base=m.color.map((v,i)=>encode(v*(.24+.72*ndl*(.48+.52*hard))*tint[i]));
    let rgb=[0,0,0],vis=0;
    for(const [a,c] of taps){
      const lp=add(light,[a,0,c]),delta=sub(lp,p),length=Math.sqrt(dot(delta,delta)),ld=mul(delta,1/length);
      const visible=hit(o,ld,length-.002).obj<0?1:0;vis+=visible;
      const diff=Math.max(0,dot(n,ld)), half=norm(add(ld,view)), nh=Math.max(0,dot(n,half));
      const spec=Math.pow(nh,Math.max(4,2/(m.rough*m.rough)-2))*(1-m.rough)*.65;
      rgb=rgb.map((v,i)=>v+visible*tint[i]*(m.color[i]*diff*(1-m.metal)*.82+spec*(.04*(1-m.metal)+m.color[i]*m.metal)));
    }
    let occlusion=0;
    const tangent=norm(cross(n,Math.abs(n[1])>.9?[1,0,0]:[0,1,0])), bitangent=cross(n,tangent);
    for(let j=0;j<8;j++){const angle=(j+.5)*Math.PI/4,ray=norm(add(n,add(mul(tangent,Math.cos(angle)*1.3),mul(bitangent,Math.sin(angle)*1.3))));if(hit(o,ray,1.25).obj>=0)occlusion++}
    const ambient=.20*(1-.65*occlusion/8)*(.65+.35*Math.max(0,n[1]));
    const out=rgb.map((v,i)=>encode(v/taps.length+m.color[i]*ambient*(i===2?1.12:1)));
    input.push(...base);target.push(...out);depth.push(h.t);normals.push(...n);material.push(id);visibility.push(vis/taps.length);valid.push(1);
  }
  return {seed,width,height,encoding:"sRGB normalized RGB; depth ray distance, zero invalid; world normals; material IDs -1 sky, 0 ground, 1 skin-color proxy, 2 leather proxy, 3 metal proxy, 4 cloth proxy",input,target,depth,normals,material,visibility,valid};
}
function verify(renderPair){
  let count=0,changed=0,visible=0,soft=0;
  for(let seed=10;seed<26;seed++){
    const p=renderPair(seed,64,40),n=p.width*p.height;
    if(p.input.length!==n*3||p.target.length!==n*3||p.normals.length!==n*3||p.depth.length!==n||p.material.length!==n||p.visibility.length!==n||p.valid.length!==n)throw Error("shape");
    if(!p.input.concat(p.target).every(x=>Number.isFinite(x)&&x>=0&&x<=1))throw Error("color range");
    for(let i=0;i<n;i++){
      if(p.valid[i]){visible++;if(p.depth[i]<=0||Math.abs(Math.hypot(...p.normals.slice(i*3,i*3+3))-1)>1e-7)throw Error("geometry");if(p.visibility[i]>0&&p.visibility[i]<1)soft++}
      else if(p.depth[i]!==0||p.material[i]!==-1||p.input.slice(i*3,i*3+3).some((x,j)=>x!==p.target[i*3+j]))throw Error("sky");
      if(p.input.slice(i*3,i*3+3).some((x,j)=>Math.abs(x-p.target[i*3+j])>1e-5))changed++;
      count++;
    }
  }
  if(JSON.stringify(renderPair(10,32,20))!==JSON.stringify(renderPair(10,32,20)))throw Error("determinism");
  if(!changed||!soft)throw Error("no meaningful teacher difference");
  return {scenes:16,pixels:count,geometryPixels:visible,changedPixels:changed,partialLightVisibilityPixels:soft,deterministic:true};
}
export {renderPair,verify};
if(process.argv[2]==='--self-test') console.log(JSON.stringify(verify(renderPair),null,2));
else if(process.argv[2]==='--generate'){
 const dir=process.argv[3]; if(!dir)throw Error('output directory required');fs.mkdirSync(dir,{recursive:true});
 for(const [split,start,end] of [['train',10,22],['validation',22,26]]){
  const dest=path.join(dir,split);fs.mkdirSync(dest,{recursive:true});
  for(let seed=start;seed<end;seed++){const p=renderPair(seed);fs.writeFileSync(path.join(dest,'scene-'+seed+'.json'),JSON.stringify(p),{flag:'wx'});}
 }
 console.log('12 training and 4 validation scenes written');
}
