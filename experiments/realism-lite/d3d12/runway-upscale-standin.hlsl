// Isolated 2x nearest-neighbour consumer. NOT FSR/DLSS/OptiScaler.
Texture2D<float4> corrected:register(t0);
RWTexture2D<float4> outputTexture:register(u0);
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 uint w,h,iw,ih;outputTexture.GetDimensions(w,h);corrected.GetDimensions(iw,ih);
 if(id.x>=w||id.y>=h)return;
 if(w!=iw*2||h!=ih*2){outputTexture[id.xy]=0;return;}
 outputTexture[id.xy]=corrected.Load(int3(id.xy/2,0));
}
