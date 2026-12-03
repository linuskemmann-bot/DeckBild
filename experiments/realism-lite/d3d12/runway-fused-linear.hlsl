// Research-only fused version of guarded runway-cnn mode 4 and
// scene-linear-compose. Same FP32 residual and guard; no new features/weights.
// Source textures and packed features remain read-only. Distinct destination.
// Only the already-qualified pooled, guarded layout is supported.
Texture2D<float4> rawColor:register(t0);
StructuredBuffer<float> packed:register(t1);
StructuredBuffer<float> residual:register(t2);
RWTexture2D<float4> destination:register(u0);
cbuffer Settings:register(b0){
 uint W,H,residualOffset,enabled;
 float exposure;
};
float inverseProxy(float v){
 float l=v<=.04045?v/12.92:pow((v+.055)/1.055,2.4);
 return l<=.75?l:.75-.25*log(max((1-l)*4,1e-8));
}
float max3(float3 x){return max(x.x,max(x.y,x.z));}
float4 reconstruct(uint2 id){
 float4 original=rawColor.Load(int3(id,0));
 if(enabled!=1||!isfinite(exposure)||exposure<1./1024||exposure>1024||
    W<2||H<2||!all(isfinite(original))||any(original.rgb<0))return original;
 uint lw=W/2,lh=H/2,lp=lw*lh,full=W*H,i=id.y*W+id.x;
 if(packed[lp*11+full*3+i]!=1.0)return original;
 uint base=lp*11+3*i;
 float3 src=float3(packed[base],packed[base+1],packed[base+2]);
 if(!all(isfinite(src))||any(src<0)||any(src>1))return original;
 float peak=max3(src),floorRGB=min(src.x,min(src.y,src.z));
 float strength=saturate((.98-peak)/.12)*saturate((peak-.005)/.035);
 if(strength==0)return original;
 float cap=.1*(.25+.75*saturate(peak-floorRGB+.1));
 float2 uv=(float2(id)+.5)*float2(lw,lh)/float2(W,H)-.5;
 int2 b=int2(floor(uv)),lim=int2(lw,lh)-1;float2 f=frac(uv);
 float3 v=0;
 [unroll]for(int y=0;y<2;y++)[unroll]for(int x=0;x<2;x++){
  int2 q=clamp(b+int2(x,y),int2(0,0),lim);
  uint n=residualOffset+(uint(q.y)*lw+uint(q.x))*3;
  float3 r=float3(residual[n],residual[n+1],residual[n+2]);
  v+=r*(x==0?1-f.x:f.x)*(y==0?1-f.y:f.y);
 }
 if(!all(isfinite(v)))return original;
 float3 dst=clamp(src+clamp(v,-cap,cap)*strength,0.,1.);
 if(!any(src!=dst))return original;
 float3 lin=original.rgb/exposure;
 peak=max(max3(src),max3(dst));
 if(!all(isfinite(lin))||max3(lin)<=1e-6||peak>=.98)return original;
 float scale=saturate((.98-peak)/.08);
 float3 a=float3(inverseProxy(src.x),inverseProxy(src.y),inverseProxy(src.z));
 float3 z=float3(inverseProxy(dst.x),inverseProxy(dst.y),inverseProxy(dst.z));
 float3 limRGB=.25*max(lin,.02);
 float3 change=clamp(z-a,-limRGB,limRGB)*scale;
 float3 next=max(original.rgb+change*exposure,0);
 return all(isfinite(next))?float4(next,original.a):original;
}
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 if(id.x>=W||id.y>=H)return;
 destination[id.xy]=reconstruct(id.xy);
}
