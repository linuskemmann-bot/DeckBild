// Presentation-only color preview, NOT pre-UI scene reconstruction.
// Owned output, conservative luminance correction. Edge suppression is not HUD detection.
Texture2D<float4> sourceColor:register(t0);
Texture2D<float4> lowColor:register(t1);
Texture2D<float4> residual:register(t2);
RWTexture2D<float4> outputColor:register(u0);
cbuffer Settings:register(b0){uint enabled;uint sdrConfirmed;uint reserved;float strength;};
bool finite3(float3 x){return all((asuint(x)&0x7f800000u)!=0x7f800000u);}
bool finite1(float x){return (asuint(x)&0x7f800000u)!=0x7f800000u;}
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 uint w,h,sw,sh,lw,lh,rw,rh;outputColor.GetDimensions(w,h);sourceColor.GetDimensions(sw,sh);lowColor.GetDimensions(lw,lh);residual.GetDimensions(rw,rh);
 if(id.x>=w||id.y>=h)return;
 int2 p=int2(id.xy),size=int2(w,h),small=int2(lw,lh);
 if(id.x>=sw||id.y>=sh){outputColor[p]=0;return;}
 float4 src=sourceColor.Load(int3(p,0));
 [branch] if(enabled!=1||sdrConfirmed!=1||reserved!=0||!finite1(strength)||strength<=0||w!=sw||h!=sh||lw!=rw||lh!=rh||!finite3(src.rgb)||any(src.rgb<0)||any(src.rgb>1)){
   outputColor[p]=src;return;
 }
 const float3 lum=float3(.2126,.7152,.0722);
 float y=dot(src.rgb,lum),edge=0;
 [unroll] for(int j=-1;j<=1;j++)[unroll] for(int i=-1;i<=1;i++){
   float3 q=sourceColor.Load(int3(clamp(p+int2(i,j),int2(0,0),size-1),0)).rgb;
   [branch] if(!finite3(q)||any(q<0)||any(q>1)){outputColor[p]=src;return;}
   edge=max(edge,max(abs(q.r-src.r),max(abs(q.g-src.g),abs(q.b-src.b))));
 }
 float gate=saturate((.18-edge)/.12)*saturate((y-.015)/.06)*saturate((.98-y)/.08);
 if(gate<=0){outputColor[p]=src;return;}
 float2 uv=(float2(p)+.5)*float2(small)/float2(size)-.5;int2 b=int2(floor(uv));float2 f=frac(uv);
 float3 acc=0;float total=0;
 [unroll] for(int j=0;j<2;j++)[unroll] for(int i=0;i<2;i++){
   int2 q=clamp(b+int2(i,j),int2(0,0),small-1);
   float4 r=residual.Load(int3(q,0));float3 c=lowColor.Load(int3(q,0)).rgb;
   if(r.a!=1||!finite3(r.rgb)||any(abs(r.rgb)>.15004)||!finite3(c)||any(c<0)||any(c>1))continue;
   float3 d=src.rgb-c;float wt=(i==0?1-f.x:f.x)*(j==0?1-f.y:f.y)*exp(-dot(d,d)/.0128);
   total+=wt;acc+=wt*r.rgb;
 }
 [branch] if(total<=1e-8){outputColor[p]=src;return;}
#ifdef REALISM_CANDIDATE_AXIAL
 const float cap=.08;
#else
 const float cap=.04;
#endif
 float gain=1+clamp(dot(acc/total,lum)/max(y,.015),-cap,cap)*gate*saturate(total/.25)*saturate(strength);
 gain=min(gain,1/max(max(src.r,max(src.g,src.b)),.0001));
 outputColor[p]=float4(src.rgb*gain,src.a);
}
