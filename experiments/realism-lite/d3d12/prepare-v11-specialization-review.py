"""Independent, review-only V11 shader optimization experiments.

Invoke AFTER prepare-fused-block-review.py, and compile the already qualified
fusion as the baseline. This script changes only the chosen variant. Keep
original model weights, descriptor ABI, lifetime gates and history semantics.
"""
import sys
from pathlib import Path
root=Path(sys.argv[1])
variant=sys.argv[2]
assert variant in ("parallel-pack","fixed-cnn")
def replace_once(s,old,new):
    if s.count(old)!=1:raise ValueError("unexpected source anchor "+old[:100])
    return s.replace(old,new)
if variant=="parallel-pack":
    p=root/"runway-scene-pool.hlsl"
    s=p.read_text()
    anchor="[numthreads(8,8,1)]\nvoid main(uint3 id:SV_DispatchThreadID){"
    assert s.count(anchor)==1
    s=s[:s.index(anchor)]+r'''// Each thread loads one pixel, instead of serially loading a 2x2 quad.
 // A 16x8 group contains only complete 2x2 quads. Every lane reaches
 // the barrier, even on odd-sized render edges. Feature pooling uses
 // the same ordered FP32 sum as the reference and the same odd-edge policy.
groupshared float tile[11*128];
[numthreads(16,8,1)]
void main(uint3 id:SV_DispatchThreadID,uint lane:SV_GroupIndex,uint3 local:SV_GroupThreadID){
 uint lw=W/2,lh=H/2;
 bool valid=id.x<W&&id.y<H;
 float values[11];
 [unroll]for(uint c=0;c<11;c++)values[c]=0;
 if(valid){
   sampleFeatures(int2(id.xy),values);
   uint s=lw*lh*11+(id.y*W+id.x)*3;
   packed[s]=values[0];packed[s+1]=values[1];packed[s+2]=values[2];
   if(pad0==1.0)packed[lw*lh*11+W*H*3+id.y*W+id.x]=values[10];
 }
 [unroll]for(uint c=0;c<11;c++)tile[c*128+lane]=values[c];
 GroupMemoryBarrierWithGroupSync();
 if((local.x&1)==0&&(local.y&1)==0&&id.x/2<lw&&id.y/2<lh){
   uint o=((id.y/2)*lw+id.x/2)*11;
   [unroll]for(uint c=0;c<11;c++){
     uint at=c*128+lane;
     precise float sum=0;
     sum+=tile[at];sum+=tile[at+1];sum+=tile[at+16];sum+=tile[at+17];
     packed[o+c]=sum*.25;
   }
 }
}
'''
    p.write_text(s)
    p=root/"runway-host-recorder.h"
    s=p.read_text()
    s=replace_once(s,"l->Dispatch((W+15)/16,(H+15)/16,1);","l->Dispatch((W+15)/16,(H+7)/8,1);")
    p.write_text(s)
else:
    p=root/"runway-cnn.hlsl"
    s=p.read_text()
    assert "blockDepth[128]" in s and "if(mode==5)" in s
    # Keep only actually dispatched modes. Literal channel dimensions and
    # ordered unrolled accumulations avoid variable loop/index arithmetic.
    # No FP16, approximations, quantization or changes to the weight array.
    start=s.index(" if(mode==4){")
    end=s.index("\n uint width=mode==3?3:N;",start)
    s=s[:start]+s[end:]
    s=replace_once(s," uint width=mode==3?3:N;"," if(N!=16||Ch!=11||F!=2||reserved!=2)return;\n uint width=mode==3?3:16;")
    start=s.index(" if(mode==0){")
    s=s[:start]+r''' if(mode==0){
   // Same weight order and FP32 accumulation as original stem.
   precise float z=k[woff+16*11+c];
   [unroll]for(uint j=0;j<11;j++)z+=x[pixel*11+j]*k[woff+c*11+j];
   a[dst+i]=max(z,0.);return;
 }
 if(mode==3){
   precise float z=k[woff+3*16+c];
   [unroll]for(uint j=0;j<16;j++)z+=a[src+pixel*16+j]*k[woff+c*16+j];
   a[dst+i]=.1*tanh(z);return;
 }
}
'''
    s=replace_once(s,"       for(uint j=0;j<16;j++)v+=","       [unroll]for(uint j=0;j<16;j++)v+=")
    s=replace_once(s,"       for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){","       [unroll]for(int dy=-1;dy<=1;dy++)[unroll]for(int dx=-1;dx<=1;dx++){")
    # Compile-time guard remains before any group barrier, uniform for all lanes.
    p.write_text(s)
print("V11_SPECIALIZATION_SOURCE_READY variant="+variant+" fixture_only=true runtime_approved=false")
