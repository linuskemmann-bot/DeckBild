// Original 375-parameter residual model, identical weight ordering to Vulkan.
Texture2D<float4> lowColor : register(t0);
StructuredBuffer<float> weights : register(t1);
RWTexture2D<float4> residual : register(u0);
cbuffer Settings : register(b0) { uint enabled; uint sdrConfirmed; uint reserved; };
bool finite3(float3 x){return all((asuint(x)&0x7f800000u)!=0x7f800000u);}
[numthreads(8,8,1)]
void main(uint3 id : SV_DispatchThreadID){
    uint w,h,sw,sh,n,stride;residual.GetDimensions(w,h);lowColor.GetDimensions(sw,sh);weights.GetDimensions(n,stride);
    if(id.x>=w||id.y>=h)return;
    int2 p=int2(id.xy),size=int2(w,h);
    [branch] if(enabled!=1||sdrConfirmed!=1||reserved!=0||sw!=w||sh!=h||n!=375){
        residual[p]=0;return;
    }
    float3 neighborhood[9];int k=0;
    [unroll] for(int y=-1;y<=1;y++)[unroll] for(int x=-1;x<=1;x++){
        float3 c=lowColor.Load(int3(clamp(p+int2(x,y),int2(0,0),size-1),0)).rgb;
        [branch] if(!finite3(c)||any(c<0)||any(c>1)){residual[p]=0;return;}
        neighborhood[k++]=c-.5;
    }
    float3 delta=float3(weights[372],weights[373],weights[374]);
    [loop] for(int j=0;j<12;j++){
        float a=weights[324+j];
        [loop] for(int i=0;i<9;i++){
            int b=j*27+i*3;
            a+=dot(neighborhood[i],float3(weights[b],weights[b+1],weights[b+2]));
        }
        delta+=max(a,0)*float3(weights[336+j],weights[348+j],weights[360+j]);
    }
    [branch] if(!finite3(delta)){residual[p]=0;return;}
    residual[p]=float4(clamp(delta,-.15,.15),1);
}
