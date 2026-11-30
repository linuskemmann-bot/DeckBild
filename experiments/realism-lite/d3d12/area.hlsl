// Original Realism area reduction, D3D12 compute, cs_5_1.
// Only verified SDR code-value color, exact dimensions and owned output.
// No game hook, no resource state transitions inside shader.
Texture2D<float4> sourceColor : register(t0);
RWTexture2D<float4> lowColor : register(u0);
cbuffer Settings : register(b0) { uint enabled; uint sdrConfirmed; uint reserved; };
bool finite3(float3 x){return !any(isnan(x))&&!any(isinf(x));}
[numthreads(8,8,1)]
void main(uint3 id : SV_DispatchThreadID){
    uint w,h,sw,sh;lowColor.GetDimensions(w,h);sourceColor.GetDimensions(sw,sh);
    if(id.x>=w||id.y>=h)return;
    int2 p=int2(id.xy),size=int2(w,h),full=int2(sw,sh);
    if(enabled!=1||sdrConfirmed!=1||reserved!=0||any(full<size)||any(full>size*4)||any(full>16384)){
        lowColor[p]=float4(-1,-1,-1,0);return;
    }
    int2 lo=p*full,hi=(p+1)*full,begin=lo/size,end=(hi+size-1)/size;
    float3 sum=0;float mass=0;
    [loop] for(int y=begin.y;y<end.y;y++)[loop] for(int x=begin.x;x<end.x;x++){
        int2 q=int2(x,y),overlap=min(hi,(q+1)*size)-max(lo,q*size);
        if(any(overlap<=0))continue;
        float3 c=sourceColor.Load(int3(q,0)).rgb;
        if(!finite3(c)||any(c<0)||any(c>1)){lowColor[p]=float4(-1,-1,-1,0);return;}
        float weight=float(overlap.x)*float(overlap.y);
        sum+=c*weight;mass+=weight;
    }
    lowColor[p]=mass>0?float4(sum/mass,1):float4(-1,-1,-1,0);
}
