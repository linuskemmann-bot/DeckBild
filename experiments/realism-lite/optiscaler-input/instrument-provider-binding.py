"""Observe the common FSR provider call boundary, independently of Feature.
This is passive evidence only. No replacement of descriptors or GPU commands."""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"OptiScaler/proxies/FfxApi_Proxy.h"
s=p.read_text(encoding="utf-8-sig")
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected upstream layout "+a[:80])
    s=s.replace(a,b)
once('#include "../inputs/DeckBildLiveReadback.h"','#include "../inputs/DeckBildLiveReadback.h"\n#include "../inputs/RealismBindingObserve.h"')
a='        DeckBildGameInput::Observe(desc,DeckBildGameInput::Route::FfxProvider,[](const char* msg){LOG_INFO("DeckBild Realism game input: {}",msg);});'
once(a,a+'''
        if(desc&&desc->type==FFX_API_DISPATCH_DESC_TYPE_UPSCALE&&context&&*context){
            auto& d=*reinterpret_cast<const ffxDispatchDescUpscale*>(desc);
            if(d.commandList)RealismBindingObserve::InspectProvider(static_cast<ID3D12GraphicsCommandList*>(d.commandList),
                [](const char* msg){LOG_INFO("DeckBild Realism provider bindings: {}",msg);});
        }''')
p.write_text(s,encoding="utf-8")
print("PASS common FSR provider passive binding probe; no active renderer")
