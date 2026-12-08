"""Review-only exact FP32 residual tile optimization.

Apply AFTER both qualified V11 specialization transforms.
A group computes 4x2 spatial positions, each with 16 channel lanes.
For dilation four, group positions are on the same dilation sublattice.
A 6x4 halo contains every 3x3 source sample needed by the eight outputs.
No model weight, descriptor, history, guard or dispatch-count changes.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
p=root/"runway-cnn.hlsl"
s=p.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected source anchor "+a[:100])
    s=s.replace(a,b)
once("groupshared float blockDepth[128];","groupshared float blockDepth[128];\ngroupshared float sourceTile[384];")
once("void main(uint3 id:SV_DispatchThreadID,uint lane:SV_GroupIndex){","void main(uint3 id:SV_DispatchThreadID,uint lane:SV_GroupIndex,uint3 group:SV_GroupID){")
a=s.index("if(mode==5){")
b=s.index("\n if(N!=16||Ch!=11||F!=2||reserved!=2)return;",a)
s=s[:a]+r'''if(mode==5){
    if(N!=16||F!=2||reserved!=2||Ch!=11||(aux!=1&&aux!=4))return;
    uint c=lane%16,localPixel=lane/16,tx=localPixel%4,ty=localPixel/4;
    int dilation=int(aux);
    int ox=int(group.x/aux*4*aux+group.x%aux);
    int oy=int(group.y/aux*2*aux+group.y%aux);
    int px=ox+int(tx)*dilation,py=oy+int(ty)*dilation;
    bool valid=px<int(lw)&&py<int(lh);
    // Each lane loads three coalesced channel values. Group-wide
    // synchronization occurs before all neighborhood reads, including
    // partial edge groups. Missing neighbors are skipped below exactly
    // as in the original depthwise accumulation.
    [unroll]for(uint load=0;load<3;load++){
       uint q=lane+load*128,t=q/16;
       int xx=ox+(int(t%6)-1)*dilation;
       int yy=oy+(int(t/6)-1)*dilation;
       float z=0;
       if(xx>=0&&yy>=0&&xx<int(lw)&&yy<int(lh))
          z=a[src+(uint(yy)*lw+uint(xx))*16+c];
       sourceTile[q]=z;
    }
    GroupMemoryBarrierWithGroupSync();
    float depth=0,prior=0;
    if(valid){
       prior=sourceTile[((ty+1)*6+tx+1)*16+c];
       depth=k[woff+16*9+c];
       [unroll]for(int dy=-1;dy<=1;dy++)[unroll]for(int dx=-1;dx<=1;dx++){
          int xx=px+dx*dilation,yy=py+dy*dilation;
          if(xx>=0&&yy>=0&&xx<int(lw)&&yy<int(lh))
             depth+=sourceTile[(uint(int(ty)+dy+1)*6+uint(int(tx)+dx+1))*16+c]*k[woff+c*9+uint((dy+1)*3+dx+1)];
       }
    }
    blockDepth[lane]=max(depth,0.);
    GroupMemoryBarrierWithGroupSync();
    if(valid){
       uint mix=woff+16*9+16;
       float v=k[mix+16*16+c];
       uint base=lane-c;
       [unroll]for(uint j=0;j<16;j++)v+=blockDepth[base+j]*k[mix+c*16+j];
       a[dst+(uint(py)*lw+uint(px))*16+c]=prior+v;
    }
    return;
}
'''+s[b:]
p.write_text(s)
p=root/"runway-host-recorder.h"
s=p.read_text()
once("l->SetComputeRoot32BitConstants(2,12,v,0);l->Dispatch((n+127)/128,1,1);",r'''l->SetComputeRoot32BitConstants(2,12,v,0);
       if(m==5){
          // Interleave the dilation residue classes, so every group
          // has a 4x2 tile whose samples share the same 3x3 halo.
          const UINT gx=((W/2+4*aux-1)/(4*aux))*aux;
          const UINT gy=((H/2+2*aux-1)/(2*aux))*aux;
          l->Dispatch(gx,gy,1);
       }else l->Dispatch((n+127)/128,1,1);''')
p.write_text(s)
print("V11_RESIDUAL_TILE_READY: 4x2 halo tiles, exact FP32, 3 cooperative input loads per lane, unchanged 6 dispatches")
