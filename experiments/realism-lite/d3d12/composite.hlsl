// SDR guided reconstruction. Original scene color remains the base.
// Full-resolution verified binary geometry mask required. Separate output UAV.
Texture2D<float4> fullColor : register(t0);
Texture2D<float4> lowColor : register(t1);
Texture2D<float4> residual : register(t2);
Texture2D<float4> validity : register(t3);
RWTexture2D<float4> result : register(u0);
cbuffer Settings : register(b0) { uint enabled; uint sdrConfirmed; uint maskMode; float strength; };
bool finite3(float3 x){return all((asuint(x)&0x7f800000u)!=0x7f800000u);}
bool finite1(float x){return (asuint(x)&0x7f800000u)!=0x7f800000u;}
bool validAt(int2 p,int2 size){
    float m=validity.Load(int3(clamp(p,int2(0,0),size-1),0)).r;
    return finite1(m)&&m==1.0;
}
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
    uint w,h,sw,sh,lw,lh,rw,rh,mw,mh;
    result.GetDimensions(w,h);fullColor.GetDimensions(sw,sh);lowColor.GetDimensions(lw,lh);
    residual.GetDimensions(rw,rh);validity.GetDimensions(mw,mh);
    if(id.x>=w||id.y>=h)return;
    int2 p=int2(id.xy),full=int2(sw,sh),low=int2(lw,lh);
    if(id.x>=sw||id.y>=sh){result[p]=0;return;}
    float4 src=fullColor.Load(int3(p,0));
    [branch] if(enabled!=1||sdrConfirmed!=1||maskMode!=2||!finite1(strength)||strength<=0||
       w!=sw||h!=sh||mw!=sw||mh!=sh||rw!=lw||rh!=lh||
       lw==0||lh==0||!finite3(src.rgb)||any(src.rgb<0)||any(src.rgb>1)){
        result[p]=src;return;
    }
    [branch] if(!validAt(p,full)){result[p]=src;return;}
    int n=0;
    [unroll] for(int y=-1;y<=1;y++)[unroll] for(int x=-1;x<=1;x++)
        n+=validAt(p+int2(x,y),full)?1:0;
    float gate=saturate((float(n)-4)/5);
    if(gate<=0){result[p]=src;return;}
    float2 uv=(float2(p)+.5)*float2(low)/float2(full)-.5;
    int2 b=int2(floor(uv));float2 f=frac(uv);
    float3 sum=0;float total=0;
    [unroll] for(int y=0;y<2;y++)[unroll] for(int x=0;x<2;x++){
        int2 q=clamp(b+int2(x,y),int2(0,0),low-1);
        float4 r=residual.Load(int3(q,0));float3 c=lowColor.Load(int3(q,0)).rgb;
        if(r.a!=1||!finite3(r.rgb)||any(abs(r.rgb)>.15004)||!finite3(c)||any(c<0)||any(c>1))continue;
        float3 diff=src.rgb-c;
        float weight=(x==0?1-f.x:f.x)*(y==0?1-f.y:f.y)*exp(-dot(diff,diff)/.0128);
        sum+=weight*r.rgb;total+=weight;
    }
    [branch] if(total<=1e-8){result[p]=src;return;}
    float3 delta=sum/total*saturate(total/.25)*gate*saturate(strength);
    result[p]=float4(saturate(src.rgb+delta),src.a);
}
