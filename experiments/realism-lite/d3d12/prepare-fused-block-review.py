"""Review-only residual fusion layered on qualified composition fusion.

Apply only after the baseline executable has been compiled. Keep the
reference shader and recorder unchanged in the committed tree.
"""
from pathlib import Path
import subprocess,sys
root=Path(sys.argv[1])
compiler=Path(sys.argv[2])
subprocess.run([sys.executable,str(root/"prepare-fused-compose-review.py"),str(root),str(compiler)],check=True)
p=root/"runway-host-recorder.h"
s=p.read_text()
a="    for(UINT b=0;b<2;b++){dispatch(1,0,b==0?1:4,dep,off,size);sync(l,s.work.Get());off+=N*9+N;dispatch(2,0,dep,0,off,size);sync(l,s.work.Get());off+=N*N+N;}"
b="""    static_assert(N==16&&Ch==11);
    // Two disjoint work ranges; no in-place neighbor read/write race.
    // After two residual blocks the final features are back at offset zero.
    dispatch(5,0,1,dep,off,size);sync(l,s.work.Get());off+=N*9+N+N*N+N;
    dispatch(5,dep,4,0,off,size);sync(l,s.work.Get());off+=N*9+N+N*N+N;"""
assert s.count(a)==1
p.write_text(s.replace(a,b))
shader=root/"runway-cnn.hlsl"
s=shader.read_text()
def once(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
once("[numthreads(128,1,1)]",(root/"runway-fused-block-globals.hlsli").read_text()+"\n[numthreads(128,1,1)]")
once("void main(uint3 id:SV_DispatchThreadID){","void main(uint3 id:SV_DispatchThreadID,uint lane:SV_GroupIndex){")
once(" if(mode==4){",(root/"runway-fused-block-body.hlsli").read_text()+"\n if(mode==4){")
shader.write_text(s)
print("FUSED_BLOCK_REVIEW_SOURCE_READY: 3 fewer dispatches overall; two residual blocks ping-pong; FP32 weights and ABI unchanged")
