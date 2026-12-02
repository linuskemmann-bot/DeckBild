// Research scene-linear composition. Source color is read-only.
// Do not invert the near-saturated SDR shoulder. Apply only a bounded delta
// back to the original pre-exposed scene RGB. Output is distinct RGBA FP32.
Texture2D<float4> rawColor:register(t0);
StructuredBuffer<float> packed:register(t1);
StructuredBuffer<float> predicted:register(t2);
#ifdef DECKBILD_LINEAR_TEXTURE
RWTexture2D<float4> destination:register(u0);
#else
RWStructuredBuffer<float> destination:register(u0);
#endif
cbuffer Settings:register(b0){uint W,H,sourceOffset,enabled;float exposure;};
float inverseProxy(float v){
 float l=v<=.04045?v/12.92:pow((v+.055)/1.055,2.4);
 return l<=.75?l:.75-.25*log(max((1-l)*4,1e-8));
}
float max3(float3 x){return max(x.x,max(x.y,x.z));}
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 if(id.x>=W||id.y>=H)return;
 uint i=id.y*W+id.x;float4 original=rawColor.Load(int3(id.xy,0));float3 result=original.rgb;
 float3 src=float3(packed[sourceOffset+3*i],packed[sourceOffset+3*i+1],packed[sourceOffset+3*i+2]);
 float3 dst=float3(predicted[3*i],predicted[3*i+1],predicted[3*i+2]);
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
#ifdef DECKBILD_LINEAR_TEXTURE
 destination[id.xy]=float4(result,original.a);
#else
 destination[i*4]=result.x;destination[i*4+1]=result.y;destination[i*4+2]=result.z;destination[i*4+3]=original.a;
#endif
}
