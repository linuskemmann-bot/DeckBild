// Standalone downstream stand-in. Not FSR, DLSS or a game hook.
Texture2D<float4> correctedColor : register(t0);
RWTexture2D<float4> result : register(u0);
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 uint w,h,sw,sh;result.GetDimensions(w,h);correctedColor.GetDimensions(sw,sh);
 if(id.x>=w||id.y>=h)return;
 if(w!=sw||h!=sh){result[id.xy]=0;return;}
 result[id.xy]=correctedColor.Load(int3(id.xy,0));
}
