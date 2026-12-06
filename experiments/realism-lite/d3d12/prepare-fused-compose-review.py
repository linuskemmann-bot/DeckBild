"""Review-only source transform. Compile original first, then isolated fused variant.
No change to the checked-in host recorder, admission, weights or production DLL.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])
compiler=Path(sys.argv[2])
p=root/"runway-host-recorder.h"
s=p.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected recorder anchor "+a[:80])
    s=s.replace(a,b)
once("R packed,work,result,color;","R packed,work,color;")
once("       transition(l,s.result.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);\n","")
once("       sync(l,s.work.Get());","       transition(l,s.work.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);")
once("    dispatch(3,0,0,dep,off,lp*3);sync(l,s.work.Get());dispatch(4,dep,1,0,0,pixels*3);\n    transition(l,s.result.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);","    dispatch(3,0,0,dep,off,lp*3);\n    transition(l,s.work.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);")
once("    struct Compose{UINT width,height,sourceOffset,enabled;float exposure;} v{W,H,lp*Ch,enabled?1u:0u,params.exposure};","    struct Compose{UINT width,height,sourceOffset,enabled;float exposure;UINT residualOffset;} v{W,H,lp*Ch,enabled?1u:0u,params.exposure,dep};\n    static_assert(sizeof(Compose)==6*sizeof(UINT));")
once("SetComputeRoot32BitConstants(2,5,&v,0)","SetComputeRoot32BitConstants(2,6,&v,0)")
once("compose_=pipeline(3,1,5,BC(compose,51),BC(compose,50))","compose_=pipeline(3,1,6,BC(compose,51),BC(compose,50))")
once("          s.work=buffer(UINT64(size)*2*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);\n          s.result=buffer(UINT64(pixels)*3*4,D3D12_HEAP_TYPE_DEFAULT,initial,true);","          s.work=buffer(UINT64(size)*2*4,D3D12_HEAP_TYPE_DEFAULT,initial,true);")
once("uav(s,s.work.Get(),8);uav(s,s.result.Get(),9);","uav(s,s.work.Get(),8);\n       // Modes 0–3 use u0 only. Explicit null u1 preserves root table ABI.\n       D3D12_UNORDERED_ACCESS_VIEW_DESC unused{};unused.Format=DXGI_FORMAT_UNKNOWN;unused.ViewDimension=D3D12_UAV_DIMENSION_BUFFER;unused.Buffer.NumElements=1;unused.Buffer.StructureByteStride=4;\n       d_->CreateUnorderedAccessView(nullptr,nullptr,&unused,s.cpu(9));")
once("srvBuf(s,s.result.Get(),12);","srvBuf(s,s.work.Get(),12);")
once("s.packed.Get(),s.work.Get(),s.result.Get(),s.color.Get()","s.packed.Get(),s.work.Get(),s.color.Get()")
assert "s.result" not in s and "dispatch(4," not in s
p.write_text(s)
c=compiler.read_text()
a='L"runway-linear-texture.hlsl","compose"'
assert c.count(a)==1
compiler.write_text(c.replace(a,'L"runway-fused-compose-review.hlsl","compose"'))
print("FUSED_REVIEW_SOURCE_READY: 1 fewer dispatch, no full RGB scratch, exact lifetime gates unchanged")
