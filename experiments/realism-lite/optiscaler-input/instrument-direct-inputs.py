"""Add direct FFX resource descriptor observation on existing upstream call paths.
No new hook, no forced backend, no native loader replacement and no GPU commands.
"""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
def edit(path,include,anchor,route):
    p=root/path;s=p.read_text(encoding="utf-8-sig")
    if s.count(include)!=1 or s.count(anchor)!=1:raise ValueError("unexpected upstream layout "+path)
    s=s.replace(include,include+'\n#include '+ ('"../inputs/DeckBildGameInput.h"' if path.startswith("proxies/") else '"DeckBildGameInput.h"'))
    s=s.replace(anchor,anchor+'\n        DeckBildGameInput::Observe(desc,DeckBildGameInput::Route::'+route+
        ',[](const char* msg){LOG_INFO("DeckBild Realism game input: {}",msg);});',1)
    p.write_text(s,encoding="utf-8")
dest=root/"inputs/DeckBildGameInput.h"
if dest.exists():raise ValueError("already instrumented")
dest.write_bytes((here/dest.name).read_bytes())
edit("inputs/FfxApi_Dx12.cpp",'#include "ffx_upscale.h"',
     'ffxReturnCode_t ffxDispatch_Dx12(ffxContext* context, ffxDispatchDescHeader* desc)\n{',"FfxInput")
edit("inputs/FfxApiExe_Dx12.cpp",'#include "ffx_upscale.h"',
     'static ffxReturnCode_t ffxDispatch_Dx12(ffxContext* context, ffxDispatchDescHeader* desc)\n{',"FfxExe")
# This entry is the provider proxy, not necessarily a game-owned dispatch.
edit("proxies/FfxApi_Proxy.h",'#pragma once',
     '    static ffxReturnCode_t D3D12_Dispatch(ffxContext* context, const ffxDispatchDescHeader* desc)\n    {',"FfxProvider")
