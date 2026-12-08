"""Exact FP32 pack + first CNN layer fusion on measured specialized V11.

Apply after both specialization transforms. Same weight ABI and ordered
arithmetic; retain private scratch sizes, original color/guard offsets and
the existing owner/lifetime/budget gates. Review only.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"runway-scene-pool.hlsl"
s=p.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected source anchor "+a[:100])
    s=s.replace(a,b)
once("RWStructuredBuffer<float> packed:register(u0);","StructuredBuffer<float> stemWeights:register(t5);\nRWStructuredBuffer<float> packed:register(u0);\nRWStructuredBuffer<float> stemOutput:register(u1);")
once("groupshared float tile[11*128];","groupshared float tile[11*128];\ngroupshared float pooled[32*11];")
a=s.index(" if((local.x&1)==0")
s=s[:a]+r''' uint quad=(local.y/2)*8+local.x/2;
 uint qx=id.x/2,qy=id.y/2;
 bool fullQuad=qx<lw&&qy<lh;
 if((local.x&1)==0&&(local.y&1)==0&&fullQuad){
   [unroll]for(uint c=0;c<11;c++){
     uint at=c*128+lane;
     precise float sum=0;
     sum+=tile[at];sum+=tile[at+1];sum+=tile[at+16];sum+=tile[at+17];
     pooled[quad*11+c]=sum*.25;
   }
 }
 GroupMemoryBarrierWithGroupSync();
 if(fullQuad){
   float features[11];
   [unroll]for(uint j=0;j<11;j++)features[j]=pooled[quad*11+j];
   uint channel=(local.y&1)*2+(local.x&1);
   uint pixel=qy*lw+qx;
   // Four lanes per 2x2 quad, each computes four output channels.
   [unroll]for(uint block=0;block<4;block++){
     uint c=channel+4*block;
     precise float z=stemWeights[16*11+c];
     [unroll]for(uint j=0;j<11;j++)z+=features[j]*stemWeights[c*11+j];
     stemOutput[pixel*16+c]=max(z,0.);
   }
 }
}
'''
p.write_text(s)
p=root/"runway-host-recorder.h"
s=p.read_text()
once("pack_=pipeline(5,1,20,BC(pack,51),BC(pack,50));","pack_=pipeline(6,2,20,BC(pack,51),BC(pack,50));")
once("hd.NumDescriptors=14;","hd.NumDescriptors=22;")
once("       srvBuf(s,s.packed.Get(),6);",r'''       // Additional private descriptor tables for fused pack+stem. Other
       // tables retain the exact existing offsets; all resources are
       // already retained by the original owner/retirement contract.
       srvTex(s,color,14);srvTex(s,depth,15);srvTex(s,motion,16);srvTex(s,oldColor,17);srvTex(s,oldDepth,18);
       srvBuf(s,weights_.Get(),19);uav(s,s.packed.Get(),20);uav(s,s.work.Get(),21);
       srvBuf(s,s.packed.Get(),6);''')
once("bind(l,s,pack_,0,5);","bind(l,s,pack_,14,20);")
once("    bind(l,s,cnn_,6,8);","    sync(l,s.work.Get()); // fused stem UAV writes before residual reads\n    bind(l,s,cnn_,6,8);")
once("    UINT off=0,dep=size;dispatch(0,0,0,0,off,size);sync(l,s.work.Get());off+=N*Ch+N;","    UINT off=N*Ch+N,dep=size; // stem already produced work offset zero")
p.write_text(s)
print("V11_PACK_STEM_FUSION_READY: 5 model dispatches; no global pooled input write/read, unchanged FP32 weights and ownership gates")
