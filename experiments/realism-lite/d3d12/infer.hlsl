// Original 375-parameter residual model, identical weight ordering to Vulkan.
Texture2D<float4> lowColor : register(t0);
StructuredBuffer<float> weights : register(t1);
RWTexture2D<float4> residual : register(u0);
cbuffer Settings : register(b0) { uint enabled; uint sdrConfirmed; uint reserved; };
bool finite3(float3 x){return all((asuint(x)&0x7f800000u)!=0x7f800000u);}
#ifndef REALISM_DISABLE_INFER_CACHE
// One cooperative load of all 375 coefficients per 64-thread workgroup.
// All lanes participate, including partial tiles and invalid pixels.
groupshared float cachedWeights[375];
#define W(i) cachedWeights[i]
#else
#define W(i) weights[i]
#endif
[numthreads(8,8,1)]
void main(uint3 id : SV_DispatchThreadID,uint lane : SV_GroupIndex){
    uint w,h,sw,sh,n,stride;residual.GetDimensions(w,h);lowColor.GetDimensions(sw,sh);weights.GetDimensions(n,stride);
#ifndef REALISM_DISABLE_INFER_CACHE
    // Uniform resource-size test; never access a malformed weight buffer.
    if(n==375){
        [loop] for(uint i=lane;i<375;i+=64)cachedWeights[i]=weights[i];
    }
    GroupMemoryBarrierWithGroupSync();
#endif
    if(id.x>=w||id.y>=h)return;
    int2 p=int2(id.xy),size=int2(w,h);
    [branch] if(enabled!=1||sdrConfirmed!=1||reserved!=0||sw!=w||sh!=h||n!=375){
        residual[p]=0;return;
    }
    float3 neighborhood[9];int k=0;
    [unroll] for(int y=-1;y<=1;y++)[unroll] for(int x=-1;x<=1;x++){
        int2 offset=int2(x,y);
#ifdef REALISM_CANDIDATE_AXIAL
        // Frozen candidate uses axial radius 3, diagonal radius 1.
        if((x==0)!=(y==0))offset*=3;
#endif
        float3 c=lowColor.Load(int3(clamp(p+offset,int2(0,0),size-1),0)).rgb;
        [branch] if(!finite3(c)||any(c<0)||any(c>1)){residual[p]=0;return;}
        neighborhood[k++]=c-.5;
    }
#ifdef REALISM_HDR_DIRECT_GAIN
    // Frozen scalar output is replicated in the exported 375-weight layout.
    float delta=W(372);
#else
    float3 delta=float3(W(372),W(373),W(374));
#endif
    [loop] for(int j=0;j<12;j++){
        float a=W(324+j);
        [loop] for(int i=0;i<9;i++){
            int b=j*27+i*3;
            a+=dot(neighborhood[i],float3(W(b),W(b+1),W(b+2)));
        }
#ifdef REALISM_HDR_DIRECT_GAIN
        delta+=max(a,0)*W(336+j);
#else
        delta+=max(a,0)*float3(W(336+j),W(348+j),W(360+j));
#endif
    }
#ifdef REALISM_HDR_DIRECT_GAIN
    [branch] if((asuint(delta)&0x7f800000u)==0x7f800000u){residual[p]=0;return;}
    delta=clamp(delta,-.12,.12);
    residual[p]=float4(delta,delta,delta,1);
#else
    [branch] if(!finite3(delta)){residual[p]=0;return;}
    residual[p]=float4(clamp(delta,-.15,.15),1);
#endif
}
