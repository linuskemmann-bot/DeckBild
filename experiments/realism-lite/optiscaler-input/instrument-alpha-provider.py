"""Integrate the owner-bound V11 bridge into the real native FFX provider.
No game activation, session creation, permit producer or public export."""
from pathlib import Path
import shutil,sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
research=here.parent/"d3d12"
dest=root/"inputs"
files=("runway-alpha-session.h","runway-host-recorder.h","runway-host-slot.h",
       "runway-late-slot.h","runway-ffx-input.h","runway-render-plan.h",
       "runway-host-restore.h","runway-d3d12-identity.h","runway-root-constants.h",
       "deckbild-precompiled.h","deckbild-qualified-weights.h")
for name in files:
    source=research/name
    target=dest/name
    if target.exists():
        assert target.read_bytes()==source.read_bytes(),name
    else:
        shutil.copyfile(source,target)
shutil.copyfile(here/"DeckBildAlphaProvider.h",dest/"DeckBildAlphaProvider.h")
p=root/"proxies/FfxApi_Proxy.h"
s=p.read_text(encoding="utf-8-sig")
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected upstream layout "+a[:80])
    s=s.replace(a,b)
once('#include "../inputs/RealismBindingObserve.h"','#include "../inputs/RealismBindingObserve.h"\n#include "../inputs/DeckBildAlphaProvider.h"')
a='    static ffxReturnCode_t D3D12_Dispatch(ffxContext* context, const ffxDispatchDescHeader* desc)\n    {'
once(a,'''    static ffxReturnCode_t D3D12_Dispatch(ffxContext* context, const ffxDispatchDescHeader* desc)
    {
        return D3D12_DispatchWithOwner(context,desc,nullptr);
    }

    // Internal explicit owner route; the normal native call sites have no
    // such contract and always pass nullptr. No public activation or hook
    // can manufacture OwnerCall from passive observations.
    static ffxReturnCode_t D3D12_DispatchWithOwner(ffxContext* context, const ffxDispatchDescHeader* desc,
                                                   const DeckBildAlphaProvider::OwnerCall* owner)
    {''')
# Keep existing observation on the original dispatch descriptor. Forward the
# exact backend dispatch body through the bridge, with no second FSR call.
start=s.index('    static ffxReturnCode_t D3D12_DispatchWithOwner(')
a=s.index('        auto type = GetType(desc->type);',start)
b=s.index('\n    template <typename QueryFn>',a)
body=s[a:b]
assert body.endswith('    }\n')
s=s[:a]+'''        return DeckBildAlphaProvider::Dispatch(context,desc,owner,
            [](ffxContext* context,const ffxDispatchDescHeader* desc)->ffxReturnCode_t {
'''+''.join('        '+line+'\n' if line else '\n' for line in body[:-6].splitlines())+'''            });
    }
'''+s[b:]
p.write_text(s,encoding="utf-8")
print("PASS native provider bridge attached; all existing call sites pass no owner, no game activation")
