"""Add passive observation to already existing upstream hooks, not a new detour.
The base upstream source is pinned by CI. No game installation or activation."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
def replace(s,a,b,n=1):
    if s.count(a)!=n:raise ValueError("unexpected upstream layout: "+a)
    return s.replace(a,b)
fsr=root/"upscalers/fsr31/FSR31Feature_Dx12.cpp"
track=root/"resource_tracking/ResTrack_dx12.cpp"
header=root/"inputs/RealismSubmitObserve.h"
metadata=root/"inputs/RealismInput.h"
if header.exists() or metadata.exists():raise ValueError("already instrumented")
s=fsr.read_text(encoding="utf-8-sig")
s=replace(s,'#include "FSR31Feature_Dx12.h"','#include "FSR31Feature_Dx12.h"\n#include "../../inputs/RealismSubmitObserve.h"\n#include "../../inputs/RealismInput.h"')
a='    auto result = FfxApiProxy::D3D12_Dispatch(&_context, &params.header);'
s=replace(s,a,'''    if (RealismSubmitObserve::Enabled())
        RealismInput::InspectBackend(params, Device, InCommandList,
            static_cast<unsigned long long>(_frameCount),
            State::Instance().activeFgOutput == FGOutput::NoFG &&
            State::Instance().currentFG == nullptr && !Config::Instance()->FGEnabled.value_or_default(),
            [](const char* msg) { LOG_INFO("DeckBild Realism backend: {}", msg); });
'''+a+'''
    // Observe an already successful upstream dispatch. No descriptor alteration.
    if (result == FFX_API_RETURN_OK &&
        State::Instance().activeFgOutput == FGOutput::NoFG &&
        State::Instance().currentFG == nullptr && !Config::Instance()->FGEnabled.value_or_default())
        RealismSubmitObserve::Arm(InCommandList, static_cast<unsigned long long>(_frameCount));
''')
t=track.read_text(encoding="utf-8-sig")
t=replace(t,'#include "ResTrack_dx12.h"','#include "ResTrack_dx12.h"\n#include "../inputs/RealismSubmitObserve.h"')
a='o_ExecuteCommandLists(This, NumCommandLists, ppCommandLists);'
t=replace(t,a,a+'''
    RealismSubmitObserve::Executed(This, NumCommandLists, ppCommandLists,
        [](const char* msg) { LOG_INFO("DeckBild Realism submission: {}", msg); });''',2)
t=replace(t,'    return o_Close(This);','''    auto result = o_Close(This);
    RealismSubmitObserve::Closed(This, result);
    return result;''')
t=replace(t,'void ResTrack_Dx12::ReleaseDeviceHooks()\n{','void ResTrack_Dx12::ReleaseDeviceHooks()\n{\n    RealismSubmitObserve::Invalidate();')
header.write_bytes((here/header.name).read_bytes())
metadata.write_bytes((here/metadata.name).read_bytes())
fsr.write_text(s,encoding="utf-8")
track.write_text(t,encoding="utf-8")
print("Instrumented existing FSR, Close, ExecuteCommandLists paths; no active renderer")
