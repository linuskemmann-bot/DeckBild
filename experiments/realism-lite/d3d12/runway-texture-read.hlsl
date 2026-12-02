// Fixture-only stand-in downstream consumer; no FSR dispatch.
Texture2D<float4> scene:register(t0);
RWStructuredBuffer<float> destination:register(u0);
cbuffer Settings:register(b0){uint W,H;};
[numthreads(8,8,1)]
void main(uint3 id:SV_DispatchThreadID){
 if(id.x>=W||id.y>=H)return;
 uint i=(id.y*W+id.x)*4;
 float4 p=scene.Load(int3(id.xy,0));
 destination[i]=p.x;destination[i+1]=p.y;destination[i+2]=p.z;destination[i+3]=p.w;
}
