// REVIEW ONLY: equivalent CNN mode 4 + scene-linear texture composition.
// Same FP32 residual interpolation, guards and bounded delta. No game writes.
Texture2D<float4> rawColor:register(t0);
StructuredBuffer<float> packed:register(t1);
StructuredBuffer<float> work:register(t2);
RWTexture2D<float4> destination:register(u0);
cbuffer Settings:register(b0){uint W,H,sourceOffset,enabled;float exposure;uint residualOffset;};
float inverseProxy(float v){
 float l=v<=.04045?v/12.92:pow((v+.055)/1.055,2.4);
 return l<=.75?l:.75-.25*log(max((1-l)*4,1e-8));
}
float max3(float3 x){return max(x.x,max(x.y,x.z));}
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 if(id.x>=W||id.y>=H)return;
 uint pixel=id.y*W+id.x;
 float4 original=rawColor.Load(int3(id.xy,0));
 float3 result=original.rgb;
 uint base=sourceOffset+3*pixel;
 float3 src=float3(packed[base],packed[base+1],packed[base+2]);
 float3 dst=src;
 if(enabled==1 && packed[sourceOffset+W*H*3+pixel]==1.0){
   uint lw=W/2,lh=H/2;
   float2 uv=(float2(id.xy)+.5)*float2(lw,lh)/float2(W,H)-.5;
   int2 b=int2(floor(uv)),lim=int2(lw,lh)-1;float2 f=frac(uv);
   // Preserve the scalar channel arithmetic and accumulation order of mode 4.
   precise float3 delta=float3(0,0,0);
   [unroll]for(uint c=0;c<3;c++){
     precise float v=0;
     for(int y=0;y<2;y++)for(int x=0;x<2;x++){
       int2 q=clamp(b+int2(x,y),int2(0,0),lim);
       v+=work[residualOffset+(uint(q.y)*lw+uint(q.x))*3+c]*(x==0?1-f.x:f.x)*(y==0?1-f.y:f.y);
     }
     delta[c]=v;
   }
   float peak=max(src.x,max(src.y,src.z));
   float floorRGB=min(src.x,min(src.y,src.z));
   float strength=saturate((.98-peak)/.12)*saturate((peak-.005)/.035);
   float cap=.1*(.25+.75*saturate(peak-floorRGB+.1));
   // Mode 4 previously stored these FP32 values in a separate UAV.
   precise float3 bounded=clamp(delta,-cap,cap)*strength;
   precise float3 prediction=clamp(src+bounded,0.,1.);
   dst=prediction;
 }
 if(enabled==1&&isfinite(exposure)&&exposure>=1./1024&&exposure<=1024&&
    all(isfinite(original))&&all(original.rgb>=0)&&all(isfinite(src))&&all(isfinite(dst))&&
    all(src>=0)&&all(src<=1)&&all(dst>=0)&&all(dst<=1)&&any(src!=dst)){
    float3 lin=original.rgb/exposure;
    float peak=max(max3(src),max3(dst));
    if(all(isfinite(lin))&&max3(lin)>1e-6&&peak<.98){
       float scale=saturate((.98-peak)/.08);
       float3 a=float3(inverseProxy(src.x),inverseProxy(src.y),inverseProxy(src.z));
       float3 b=float3(inverseProxy(dst.x),inverseProxy(dst.y),inverseProxy(dst.z));
       float3 cap=.25*max(lin,.02);
       float3 change=clamp(b-a,-cap,cap)*scale;
       float3 next=max(original.rgb+change*exposure,0);
       if(all(isfinite(next)))result=next;
    }
 }
 destination[id.xy]=float4(result,original.a);
}
