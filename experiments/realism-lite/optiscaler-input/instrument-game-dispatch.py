"""Compile-only model seam at the pinned real OptiScaler FSR dispatch.
The live call is permanently null-owner in this patch. No new hooks,
no environment activation, no packaging and no game approval.
"""
import hashlib,sys
from pathlib import Path
upstream,model=map(Path,sys.argv[1:])
root=upstream/"OptiScaler"
here=Path(__file__).resolve().parent
dest=root/"inputs"
files=("runway-owner-dispatch.h","runway-host-recorder.h","runway-dispatch-transaction.h",
       "runway-ffx-input.h","runway-render-plan.h","runway-host-slot.h",
       "runway-late-slot.h","runway-host-restore.h","runway-root-constants.h","runway-d3d12-identity.h")
def copy(src,target):
    data=src.read_bytes()
    if target.exists() and target.read_bytes()!=data:raise ValueError("conflicting header "+target.name)
    target.write_bytes(data)
for name in files:copy(here.parent/"d3d12"/name,dest/name)
copy(here/"RealismGameDispatch.h",dest/"RealismGameDispatch.h")
copy(model/"deckbild-precompiled.h",dest/"deckbild-precompiled.h")
data=(model/"data"/"weights.f32").read_bytes()
if len(data)!=1107*4:raise ValueError("qualified weight ABI")
(dest/"deckbild-qualified-weights.h").write_text(
    "#pragma once\nstatic const unsigned char deckbild_qualified_weights[]={"+
    ",".join(str(x) for x in data)+"};\n",encoding="ascii")
p=root/"upscalers/fsr31/FSR31Feature_Dx12.cpp"
s=p.read_text(encoding="utf-8-sig")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected upstream anchor "+a[:100])
    s=s.replace(a,b)
rep('#include "FSR31Feature_Dx12.h"','#include "FSR31Feature_Dx12.h"\n#include "../../inputs/RealismGameDispatch.h"')
rep('    auto result = FfxApiProxy::D3D12_Dispatch(&_context, &params.header);',
'''    // No verified owner producer yet. Always execute the original provider.
    auto result = RealismGameDispatch::Invoke(&_context, params, InCommandList, nullptr,
        [](ffxContext* ctx, const ffxDispatchDescHeader* desc) {
            return FfxApiProxy::D3D12_Dispatch(ctx, desc);
        });''')
if s.count("RealismGameDispatch::Invoke(")!=1:raise ValueError("dispatch seam count")
p.write_text(s,encoding="utf-8")
print("actual upstream FSR call seam installed with null owner; weights sha256="+hashlib.sha256(data).hexdigest())
