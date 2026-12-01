// Isolated HDR10 PQ output experiment, no game hook or metadata modification.
// Conservative luminance-only gain derived from verified SDR-model residuals.
// Residual generation for BT.2020 needs separate validation before integration.
#include "pq-common.hlsli"
Texture2D<float4> sourceColor:register(t0);
Texture2D<float4> residual:register(t1);
RWTexture2D<float4> outputColor:register(u0);
cbuffer Settings:register(b0){uint enabled;uint pqConfirmed;uint mode;float strength;};
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 uint w,h,sw,sh,rw,rh;outputColor.GetDimensions(w,h);sourceColor.GetDimensions(sw,sh);residual.GetDimensions(rw,rh);
 if(id.x>=w||id.y>=h)return;
 int2 p=int2(id.xy);
 if(id.x>=sw||id.y>=sh){outputColor[p]=0;return;}
 float4 src=sourceColor.Load(int3(p,0));
 [branch] if(enabled!=1||pqConfirmed!=1||mode!=4||!pqFinite(strength)||strength<=0||strength>1||w!=sw||h!=sh||w!=rw||h!=rh||!pqValid(src.rgb)){outputColor[p]=src;return;}
 float4 r=residual.Load(int3(p,0));
 [branch] if(r.a!=1||!pqFinite(r.r)||abs(r.r)>.15004){outputColor[p]=src;return;}
 float3 n=pqDecode(src.rgb);
 float peak=max(n.r,max(n.g,n.b));
 const float3 lum=float3(.2627,.6780,.0593);
 float y=dot(n,lum);
 [branch] if(y<.1||peak>=1000||r.r==0){outputColor[p]=src;return;}
 float edge=0;
 [unroll] for(int j=-1;j<=1;j++)[unroll] for(int i=-1;i<=1;i++){
   float3 q=sourceColor.Load(int3(clamp(p+int2(i,j),int2(0,0),int2(w,h)-1),0)).rgb;
   [branch] if(!pqValid(q)){outputColor[p]=src;return;}
   edge=max(edge,max(abs(q.r-src.r),max(abs(q.g-src.g),abs(q.b-src.b))));
 }
 float gate=saturate((.09-edge)/.06)*saturate((y-.1)/4.9)*saturate((1000-peak)/600);
 float gain=1+clamp(r.r,-.04,.04)*gate*strength;
 [branch] if(gain==1){outputColor[p]=src;return;}
 outputColor[p]=float4(pqEncode(n*gain),src.a);
}
