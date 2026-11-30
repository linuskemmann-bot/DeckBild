// Original stylized bust renderer; no external assets.
function renderFacePair(seed,width=96,height=60){
  if(!Number.isInteger(seed)||!Number.isInteger(width)||!Number.isInteger(height)||width<16||height<16||width>640||height>400)throw Error("invalid render size/seed");
  let state=seed>>>0;
  const rand=()=>{state=(Math.imul(state,1664525)+1013904223)>>>0;return state/4294967296};
  const add=(a,b)=>a.map((v,i)=>v+b[i]), sub=(a,b)=>a.map((v,i)=>v-b[i]), mul=(a,s)=>a.map(v=>v*s);
  const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0), norm=a=>mul(a,1/Math.sqrt(Math.max(dot(a,a),1e-20)));
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
  // Stylized ellipsoid bust, not a scan or an anatomical model.
  const skinTone=.55+rand()*.45, eyeColor=[.07+rand()*.12,.10+rand()*.14,.08+rand()*.15];
  const mats=[{color:[.27,.28,.30],rough:.85,metal:0},
    {color:[.63*skinTone,.35*skinTone,.24*skinTone],rough:.54,metal:0},
    {color:[.12,.06,.035],rough:.8,metal:0},{color:[.60,.62,.65],rough:.24,metal:.85},
    {color:[.12,.20,.27],rough:.92,metal:0},{color:[.76,.74,.69],rough:.32,metal:0},
    {color:eyeColor,rough:.25,metal:0},{color:[.055,.035,.025],rough:.82,metal:0},
    {color:[.42*skinTone,.15*skinTone,.13*skinTone],rough:.48,metal:0}];
  const balls=[];
  const shape=(p,r,id,region)=>balls.push({p,r,id,region});
  const breadth=.94+rand()*.12, nose=.92+rand()*.16;
  shape([0,.66,0],[.94,.39,.39],4,"clothing");
  shape([0,1.10,0],[.23,.42,.25],1,"neck");
  shape([0,1.78,0],[.55*breadth,.74,.43],1,"face");
  shape([0,1.45,.12],[.36*breadth,.30,.34],1,"jaw");
  shape([0,2.13,-.055],[.56*breadth,.43,.45],7,"hair");
  for(const s of [-1,1]){
    shape([s*.53*breadth,1.72,-.01],[.13,.23,.10],1,"ear");
    shape([s*.29*breadth,1.67,.31],[.22,.19,.16],1,"cheek");
    shape([s*.22*breadth,1.88,.367],[.138,.070,.075],5,"eye");
    shape([s*.22*breadth,1.88,.425],[.046,.050,.025],6,"iris");
    shape([s*.22*breadth,1.88,.445],[.022,.026,.008],7,"iris");
    shape([s*.22*breadth,1.995,.35],[.16,.037,.08],7,"brow");
    shape([s*.077,1.67,.448],[.070,.055,.070],1,"nose");
  }
  shape([0,1.79,.415],[.092,.21,.115*nose],1,"nose");
  shape([0,1.68,.49],[.105,.075,.09*nose],1,"nose");
  shape([0,1.48,.407],[.17,.048,.045],8,"lips");
  shape([0,1.42,.402],[.13,.035,.04],8,"lips");
  const eye=[(rand()-.5)*1.1,1.82+(rand()-.5)*.24,4.2],forward=norm(sub([0,1.64,0],eye)),right=norm(cross(forward,[0,1,0])),up=cross(right,forward);
  const light=[(rand()<.5?-1:1)*(1.2+rand()*2),2.6+rand()*2.2,1.4+rand()*2],tint=[1,.87+rand()*.13,.75+rand()*.25];
  function hit(o,d,limit=Infinity){
    let t=limit,obj=-1;
    if(d[1]<-1e-8){const g=-o[1]/d[1];if(g>1e-4&&g<t){t=g;obj=0}}
    for(let i=0;i<balls.length;i++){
      const b=balls[i],q=sub(o,b.p).map((v,j)=>v/b.r[j]),v=d.map((x,j)=>x/b.r[j]);
      const A=dot(v,v),B=dot(q,v),C=dot(q,q)-1,disc=B*B-A*C;
      if(disc>=0){const s=Math.sqrt(disc);let k=(-B-s)/A;if(k<=1e-4)k=(-B+s)/A;if(k>1e-4&&k<t){t=k;obj=i+1}}
    }
    return {t,obj};
  }
  const input=[],target=[],depth=[],normals=[],material=[],visibility=[],valid=[],regions=[];
  const encode=x=>clamp(x<=.0031308?12.92*x:1.055*Math.pow(x,1/2.4)-.055);
  const taps=[[0,0],[-.65,-.65],[.65,-.65],[-.65,.65],[.65,.65],[-.9,0],[.9,0],[0,-.9],[0,.9]];
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const d=norm(add(forward,add(mul(right,(2*(x+.5)/width-1)*width/height*.40),mul(up,(1-2*(y+.5)/height)*.40))));
    const h=hit(eye,d);
    if(h.obj<0){const bg=[.18,.24,.31].map(encode);input.push(...bg);target.push(...bg);depth.push(0);normals.push(0,0,0);material.push(-1);visibility.push(1);valid.push(0);regions.push('background');continue}
    const p=add(eye,mul(d,h.t)), b=balls[h.obj-1], n=h.obj===0?[0,1,0]:norm(sub(p,b.p).map((v,j)=>v/(b.r[j]*b.r[j]))), id=h.obj===0?0:b.id,m=mats[id],o=add(p,mul(n,.001)),view=mul(d,-1);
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
    input.push(...base);target.push(...out);depth.push(h.t);normals.push(...n);material.push(id);visibility.push(vis/taps.length);valid.push(1);regions.push(h.obj===0?'ground':b.region);
  }
  return {seed,width,height,encoding:"sRGB normalized RGB; depth ray distance, zero invalid; world normals; material IDs: -1 background, 0 ground, 1 skin proxy, 4 cloth, 5 sclera, 6 iris, 7 hair/pupil, 8 lips; regions are synthetic labels",input,target,depth,normals,material,visibility,valid,regions};
}

export {renderFacePair};
