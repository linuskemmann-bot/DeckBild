// Scene texture -> common 11-channel FP32 input, source RGB appended.
// No writes to any game texture. No inverse tonemap or live output handoff.
Texture2D<float4> color:register(t0);
Texture2D<float> depth:register(t1);
Texture2D<float2> motion:register(t2);
Texture2D<float4> previousColor:register(t3);
Texture2D<float> previousDepth:register(t4);
RWStructuredBuffer<float> packed:register(u0);
cbuffer Settings:register(b0){
 uint W,H,reset,linearInput;
 float a,b,pa,pb;
 float sx,sy,jx,jy;
 float exposure,previousExposure,nearM,farM;
 float previousNearM,previousFarM,pad0,pad1;
};
bool finite3(float3 x){return all(isfinite(x));}
bool decode(float d,float A,float B,float n,float f,out float z){
 z=0;if(!isfinite(d)||d<0||d>1||abs(d-A)<1e-12)return false;
 z=B/(d-A);return isfinite(z)&&z>=n*(1-1e-5)&&z<1e6&&(f==0||z<=f*(1+1e-5));
}
float3 proxy(float3 v){
 v=max(v,0);v=min(v,.75)+.25*(1-exp(-4*max(v-.75,0)));
 return float3(v.x<=.0031308?12.92*v.x:1.055*pow(v.x,1/2.4)-.055,v.y<=.0031308?12.92*v.y:1.055*pow(v.y,1/2.4)-.055,v.z<=.0031308?12.92*v.z:1.055*pow(v.z,1/2.4)-.055);
}
bool convert(float3 c,float ex,out float3 v){
 v=0;if(!finite3(c))return false;
 if(linearInput!=0)v=proxy(c/ex);else{if(any(c<0)||any(c>1))return false;v=c;}
 return finite3(v);
}
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 if(id.x>=W||id.y>=H)return;
 int2 p=int2(id.xy);uint i=id.y*W+id.x;uint o=i*11;
 float3 rgb;bool col=convert(color.Load(int3(p,0)).rgb,exposure,rgb);
 float z;bool geom=decode(depth.Load(int3(p,0)),a,b,nearM,farM,z)&&col;
 float2 mv=motion.Load(int3(p,0))*float2(sx,sy)+float2(jx,jy);
 bool mOK=all(isfinite(mv))&&all(abs(mv)<=16384);
 if(!geom||!mOK||reset!=0)mv=0;
 float3 prev=0;bool hist=geom&&mOK&&reset==0;
 if(hist){
   float2 uv=float2(p)+mv;int2 base=int2(floor(uv));float2 f=frac(uv);
   [unroll]for(int y=0;y<2;y++)[unroll]for(int x=0;x<2;x++){
     float wt=(x==0?1-f.x:f.x)*(y==0?1-f.y:f.y);
     if(wt<=0)continue;
     int2 q=base+int2(x,y);
     if(any(q<0)||q.x>=int(W)||q.y>=int(H)){hist=false;continue;}
     float pz;float3 pc;
     bool ok=decode(previousDepth.Load(int3(q,0)),pa,pb,previousNearM,previousFarM,pz);
     ok=convert(previousColor.Load(int3(q,0)).rgb,previousExposure,pc)&&ok;
     if(!ok||abs(z-pz)>.002+.0001*abs(pz)){hist=false;continue;}
     prev+=wt*pc;
   }
 }
 if(!hist)prev=0;
 packed[o]=rgb.x;packed[o+1]=rgb.y;packed[o+2]=rgb.z;packed[o+3]=geom?log(1+z)/4:0;
 packed[o+4]=mv.x/W;packed[o+5]=mv.y/H;
 packed[o+6]=prev.x;packed[o+7]=prev.y;packed[o+8]=prev.z;packed[o+9]=hist?1:0;packed[o+10]=geom?1:0;
 uint src=W*H*11+i*3;packed[src]=rgb.x;packed[src+1]=rgb.y;packed[src+2]=rgb.z;
}
