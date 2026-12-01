// PQ model bridge: color-only experimental presentation, not scene reconstruction.
// BT.2020 luminance correction, reject outside the Rec.709 training gamut.
#include "pq-model-common.hlsli"
Texture2D<float4> sourceColor:register(t0);
Texture2D<float4> lowColor:register(t1);
Texture2D<float4> residual:register(t2);
RWTexture2D<float4> outputColor:register(u0);
cbuffer Settings:register(b0){uint enabled;uint scRGBConfirmed;uint mode;float strength;};
#if defined(REALISM_HDR_DIRECT_GAIN) && !defined(REALISM_DISABLE_HDR_TILE)
#define REALISM_USE_HDR_TILE 1
// One 10x10 color-code tile (8x8 group plus a one-pixel halo).
// Every lane, including padding lanes, participates in the barrier.
groupshared float4 hdrTile[100];
#endif
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID,uint3 group:SV_GroupID,uint3 local:SV_GroupThreadID,uint lane:SV_GroupIndex){
 uint w,h,sw,sh,lw,lh,rw,rh;outputColor.GetDimensions(w,h);sourceColor.GetDimensions(sw,sh);lowColor.GetDimensions(lw,lh);residual.GetDimensions(rw,rh);
#ifdef REALISM_USE_HDR_TILE
 if(w==sw&&h==sh&&w&&h&&enabled==1&&scRGBConfirmed==1&&mode==4){
   [loop] for(uint t=lane;t<100;t+=64){
     int2 q=clamp(int2(group.xy)*8+int2(t%10,t/10)-1,int2(0,0),int2(w,h)-1);
     float3 pixel=sourceColor.Load(int3(q,0)).rgb,c;
     const bool valid=pqPrepare(pixel,c);
     hdrTile[t]=float4(c,valid?1:0);
   }
 }
 GroupMemoryBarrierWithGroupSync();
#endif
 if(id.x>=w||id.y>=h)return;
 int2 p=int2(id.xy),size=int2(w,h),small=int2(lw,lh);
 if(id.x>=sw||id.y>=sh){outputColor[p]=0;return;}
 float4 src=sourceColor.Load(int3(p,0));float3 code;
 [branch] if(enabled!=1||scRGBConfirmed!=1||mode!=4||!finite1(strength)||strength<=0||strength>1||w!=sw||h!=sh||lw!=rw||lh!=rh||!lw||!lh){outputColor[p]=src;return;}
#ifdef REALISM_USE_HDR_TILE
 float4 cached=hdrTile[(local.y+1)*10+local.x+1];
 if(cached.a!=1){outputColor[p]=src;return;}
 code=cached.rgb;
#else
 if(!pqPrepare(src.rgb,code)){outputColor[p]=src;return;}
#endif
 const float3 lum=float3(.2126,.7152,.0722);
 float3 n=pqDecode(src.rgb);float peak=max(n.r,max(n.g,n.b))/80.0;float old=dot(decode(code),lum);
 [branch] if(old<.002||peak>=12.5){outputColor[p]=src;return;}
 float edge=0;
 [unroll] for(int j=-1;j<=1;j++)[unroll] for(int i=-1;i<=1;i++){
#ifdef REALISM_USE_HDR_TILE
   float4 cachedNeighbor=hdrTile[(int(local.y)+1+j)*10+int(local.x)+1+i];
   if(cachedNeighbor.a!=1){outputColor[p]=src;return;}
   float3 c=cachedNeighbor.rgb;
#else
   float3 q=sourceColor.Load(int3(clamp(p+int2(i,j),int2(0,0),size-1),0)).rgb,c;
   [branch] if(!pqPrepare(q,c)){outputColor[p]=src;return;}
#endif
   edge=max(edge,max(abs(c.r-code.r),max(abs(c.g-code.g),abs(c.b-code.b))));
 }
 float gate=saturate((.18-edge)/.12)*saturate(old/.025)*saturate((12.5-peak)/8.5);
 if(gate<=0){outputColor[p]=src;return;}
 float2 uv=(float2(p)+.5)*float2(small)/float2(size)-.5;int2 b=int2(floor(uv));float2 f=frac(uv);
 float3 acc=0;float total=0;
 [unroll] for(int j=0;j<2;j++)[unroll] for(int i=0;i<2;i++){
   int2 q=clamp(b+int2(i,j),int2(0,0),small-1);
   float4 r=residual.Load(int3(q,0));float3 c=lowColor.Load(int3(q,0)).rgb;
   if(r.a!=1||!finite3(r.rgb)||any(abs(r.rgb)>.15004)||!finite3(c)||any(c<0)||any(c>1))continue;
   float3 d=code-c;float wt=(i==0?1-f.x:f.x)*(j==0?1-f.y:f.y)*exp(-dot(d,d)/.0128);
   total+=wt;acc+=wt*r.rgb;
 }
 [branch] if(total<=1e-8){outputColor[p]=src;return;}
#ifdef REALISM_HDR_DIRECT_GAIN
 // Direct predicted linear gain: clamp after FP16 storage and reconstruction.
 float gain=1+clamp(acc.r/total,-.12,.12)*gate*saturate(total/.25)*strength;
#else
 float next=dot(decode(saturate(code+acc/total)),lum);
#ifdef REALISM_HDR_FIXTURE
 const float cap=.08;
#else
 const float cap=.04;
#endif
 float gain=1+clamp(next/old-1,-cap,cap)*gate*saturate(total/.25)*strength;
#endif
 // Multiplicative linear light correction preserves ratios, alpha and HDR range.
 if(gain==1){outputColor[p]=src;return;}
 outputColor[p]=float4(pqEncode(n*gain),src.a);
}
