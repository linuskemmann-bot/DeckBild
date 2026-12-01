// Area reduction of mapped scene-linear HDR without a full-resolution intermediate.
#include "hdr-common.hlsli"
// Only verified SDR code-value color, exact dimensions and owned output.
// No game hook, no resource state transitions inside shader.
Texture2D<float4> sourceColor : register(t0);
RWTexture2D<float4> lowColor : register(u0);
cbuffer Settings : register(b0) { uint enabled; uint hdrConfirmed; uint reserved; float unusedStrength; float preExposure; };
[numthreads(8,8,1)]
void main(uint3 id : SV_DispatchThreadID){
    uint w,h,sw,sh;lowColor.GetDimensions(w,h);sourceColor.GetDimensions(sw,sh);
    if(id.x>=w||id.y>=h)return;
    uint2 p=id.xy,size=uint2(w,h),full=uint2(sw,sh);
    [branch] if(enabled!=1||hdrConfirmed!=1||!exposureOK(preExposure)||reserved!=0||any(full<size)||any(full>size*4)||any(full>16384u)){
        lowColor[p]=float4(-1,-1,-1,0);return;
    }
#ifndef REALISM_DISABLE_AREA_FAST
    // Exact 4x4 box, retain legacy floating-point weight and accumulation.
    // Remove integer division/overlap only; do not normalize early.
    [branch] if(all(full==size*4)){
        float3 total=0;float mass=0;
        float weight=float(size.x)*float(size.y);
        uint2 origin=p*4;
        [loop] for(uint y=0;y<4;y++)[loop] for(uint x=0;x<4;x++){
            uint2 q=origin+uint2(x,y);
            float3 c;
            [branch] if(!prepare(sourceColor.Load(int3(q,0)).rgb,preExposure,c)){lowColor[p]=float4(-1,-1,-1,0);return;}
            total+=c*weight;mass+=weight;
        }
        lowColor[p]=float4(total/mass,1);return;
    }
#endif
    uint2 lo=p*full,hi=(p+1)*full,begin=lo/size,end=(hi+size-1)/size;
    float3 sum=0;float mass=0;
    [loop] for(uint y=begin.y;y<end.y;y++)[loop] for(uint x=begin.x;x<end.x;x++){
        uint2 q=uint2(x,y),upper=min(hi,(q+1)*size),lower=max(lo,q*size);
        if(any(upper<=lower))continue;
        uint2 overlap=upper-lower;
        float3 c;
        [branch] if(!prepare(sourceColor.Load(int3(q,0)).rgb,preExposure,c)){lowColor[p]=float4(-1,-1,-1,0);return;}
        float weight=float(overlap.x)*float(overlap.y);
        sum+=c*weight;mass+=weight;
    }
    [branch] if(mass<=0){lowColor[p]=float4(-1,-1,-1,0);return;}
    lowColor[p]=float4(sum/mass,1);
}
