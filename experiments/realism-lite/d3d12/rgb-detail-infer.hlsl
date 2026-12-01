// Frozen 388-weight RGB-only model. Research-only D3D12 port.
Texture2D<float4> lowColor:register(t0);
StructuredBuffer<float> weights:register(t1);
RWTexture2D<float4> residual:register(u0);
cbuffer Settings:register(b0){uint enabled;uint sdrConfirmed;uint reserved;};
bool finite4(float4 x){return all((asuint(x)&0x7f800000u)!=0x7f800000u);}
bool rgbOK(float3 c){return finite4(float4(c,0))&&all(c>=0)&&all(c<=1);}
groupshared float w[388];
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID,uint lane:SV_GroupIndex){
 uint sw,sh,ww,hh,n,stride;residual.GetDimensions(ww,hh);lowColor.GetDimensions(sw,sh);weights.GetDimensions(n,stride);
 if(n==388){[loop] for(uint j=lane;j<388;j+=64)w[j]=weights[j];}
 GroupMemoryBarrierWithGroupSync();
 if(id.x>=ww||id.y>=hh)return;
 int2 p=int2(id.xy),size=int2(ww,hh);
 const float4 invalid=float4(0,0,0,-2);
 if(enabled!=1||sdrConfirmed!=1||reserved!=0||ww!=sw||hh!=sh||n!=388){residual[p]=invalid;return;}
 float3 a[9];int k=0;
 [unroll] for(int y=-1;y<=1;y++)[unroll] for(int x=-1;x<=1;x++){
   float3 c=lowColor.Load(int3(clamp(p+int2(x,y),int2(0,0),size-1),0)).rgb;
   if(!rgbOK(c)){residual[p]=invalid;return;}a[k++]=c-.5;
 }
 float4 delta=float4(w[384],w[385],w[386],w[387]);
 [loop] for(int j=0;j<12;j++){
   float h=w[324+j];
   [unroll] for(int i=0;i<9;i++)[unroll] for(int c=0;c<3;c++)h+=a[i][c]*w[(i*3+c)*12+j];
   if(!finite4(float4(h,0,0,0))){residual[p]=invalid;return;}
   int b=336+j*4;delta+=max(h,0)*float4(w[b],w[b+1],w[b+2],w[b+3]);
 }
 if(!finite4(delta)){residual[p]=invalid;return;}
 residual[p]=clamp(delta,float4(-.1,-.1,-.1,-.25),float4(.1,.1,.1,.25));
}
