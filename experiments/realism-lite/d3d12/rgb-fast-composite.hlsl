// Exact RGB-only texture guard (no external mask). SDR presentation research.
Texture2D<float4> fullColor:register(t0);
Texture2D<float4> lowColor:register(t1);
Texture2D<float4> residual:register(t2);
RWTexture2D<float4> outputColor:register(u0);
cbuffer Settings:register(b0){uint enabled;uint sdrConfirmed;uint reserved;float strength;};
bool finite4(float4 x){return all((asuint(x)&0x7f800000u)!=0x7f800000u);}
bool rgbOK(float3 c){return finite4(float4(c,0))&&all(c>=0)&&all(c<=1);}
// Cache each workgroup's full-color halo once (100 instead of 576 taps).
// UNORM8 source, exact float32 values; no half conversion or approximation.
groupshared float4 tile[100];
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID,uint3 group:SV_GroupID,uint lane:SV_GroupIndex,uint3 localId:SV_GroupThreadID){
 uint w,h,sw,sh,lw,lh,rw,rh;outputColor.GetDimensions(w,h);fullColor.GetDimensions(sw,sh);lowColor.GetDimensions(lw,lh);residual.GetDimensions(rw,rh);
 // Every lane participates, including partial boundary groups.
 if(sw==0||sh==0)return;
 [loop] for(uint j=lane;j<100;j+=64){
   int2 q=int2(group.xy*8)+int2(j%10,j/10)-1;
   tile[j]=fullColor.Load(int3(clamp(q,int2(0,0),int2(sw,sh)-1),0));
 }
 GroupMemoryBarrierWithGroupSync();
 if(id.x>=w||id.y>=h)return;
 int2 p=int2(id.xy),full=int2(w,h),low=int2(lw,lh);
 if(id.x>=sw||id.y>=sh){outputColor[p]=0;return;}
 uint center=(localId.y+1)*10+localId.x+1;
 float4 src=tile[center];
 if(enabled!=1||sdrConfirmed!=1||reserved!=0||w!=sw||h!=sh||w!=2*lw||h!=2*lh||lw!=rw||lh!=rh||!rgbOK(src.rgb)||!finite4(float4(strength,0,0,0))||strength<=0){outputColor[p]=src;return;}
 float local=0;
 [unroll] for(int y=-1;y<=1;y++)[unroll] for(int x=-1;x<=1;x++){
   float3 c=tile[int(center)+y*10+x].rgb;
   if(!rgbOK(c)){outputColor[p]=src;return;}
   float3 delta=abs(c-src.rgb);local=max(local,max(delta.r,max(delta.g,delta.b)));
 }
 float gate=saturate((local-.004)/.024)*saturate((.38-local)/.18);
 if(gate==0){outputColor[p]=src;return;}
 float2 uv=(float2(p)+.5)*.5-.5;int2 base=int2(floor(uv));float2 f=frac(uv);
 float3 bilColor=0;float4 bil=0;float3 differences[4];float4 taps[4];float coefficients[4];
 [unroll] for(int y=0;y<2;y++)[unroll] for(int x=0;x<2;x++){
   int2 q=clamp(base+int2(x,y),int2(0,0),low-1);float3 c=lowColor.Load(int3(q,0)).rgb;
   float4 r=residual.Load(int3(q,0));
   if(!rgbOK(c)||!finite4(r)||abs(r.a)>.25||any(abs(r.rgb)>.101)){outputColor[p]=src;return;}
   float k=(x==0?1-f.x:f.x)*(y==0?1-f.y:f.y);
   int i=y*2+x;
   differences[i]=src.rgb-c;taps[i]=r;coefficients[i]=k;
   bilColor+=k*c;bil+=k*r;
 }
 float3 diff=src.rgb-bilColor;float dist=dot(diff,diff);
 // Continuous transition avoids hard branch changes near the old .0025 cutoff.
 // Exact bilinear interior skips four exponentials; guided only where needed.
 float4 mix=bil;
 [branch] if(dist>.0020){
   float4 guided=0;float total=0;
   [unroll] for(int i=0;i<4;i++){
     float wt=coefficients[i]*exp(-dot(differences[i],differences[i])/.0128);
     guided+=wt*taps[i];total+=wt;
   }
   float t=saturate((dist-.0020)/.0010);t=t*t*(3-2*t);
   mix=lerp(bil,guided/max(total,1e-8)*saturate(total/.25),t);
 }
 float3 high=clamp(diff,-.12,.12)*saturate(1-dist/.06);
 float3 result=saturate(src.rgb+(mix.rgb+mix.a*high)*gate*saturate(strength));
 outputColor[p]=float4(result,src.a);
}
