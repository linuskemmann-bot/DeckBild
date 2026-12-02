"""Add more scalar FSR input/context evidence at the pinned dispatch boundary."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
dest=root/"inputs"/"RealismSessionDetails.h"
if dest.exists():raise ValueError("already instrumented")
p=root/"upscalers/fsr31/FSR31Feature_Dx12.cpp"
s=p.read_text(encoding="utf-8-sig")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected upstream anchor "+a[:100])
    s=s.replace(a,b)
rep('#include "../../inputs/RealismBindingObserve.h"','#include "../../inputs/RealismBindingObserve.h"\n#include "../../inputs/RealismSessionDetails.h"')
rep('    auto result = FfxApiProxy::D3D12_Dispatch(&_context, &params.header);',
'''    RealismSessionDetails::Inspect(params,static_cast<unsigned long long>(_frameCount),
        Version().major,Version().minor,Version().patch,_contextDesc.flags,useSS,_customAutoExposure,
        Config::Instance()->RcasEnabled.value_or_default() || params.enableSharpening,
        !Config::Instance()->OverlayMenu.value_or_default(),
        [](const char* msg){LOG_INFO("DeckBild Realism context: {}",msg);});
    auto result = FfxApiProxy::D3D12_Dispatch(&_context, &params.header);''')
dest.write_bytes((here/dest.name).read_bytes())
p.write_text(s,encoding="utf-8")
