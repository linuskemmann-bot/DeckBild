"""Add an intentionally non-shippable active test export to the review DLL."""
from pathlib import Path
import shutil,sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
for n in ("alpha-native-review-abi.h","alpha-native-review-implementation.inc"):
    shutil.copyfile(here/n,root/"inputs"/n)
p=root/"inputs/FfxApi_Dx12.cpp"
s=p.read_text(encoding="utf-8-sig")
assert '#include "proxies/FfxApi_Proxy.h"' in s
assert 'alpha-native-review-implementation.inc' not in s
p.write_text(s+'\n// REVIEW ONLY; must never ship in a game package.\n#include "alpha-native-review-implementation.inc"\n',encoding="utf-8")
proxy=root/"proxies/FfxApi_Proxy.h"
s=proxy.read_text(encoding="utf-8-sig")
anchor="    static ffxReturnCode_t D3D12_DispatchWithOwner("
assert s.count(anchor)==1
s=s.replace(anchor,'''    // REVIEW ONLY: query the actual module selected for this live context,
    // not the public proxy's indirect-type or synthesized version query.
    static bool AlphaReviewProviderVerified(ffxContext* context)
    {
        if(!context||!*context)return false;
        auto found=contextToType.find(*context);
        if(found==contextToType.end()||found->second!=FFXStructType::Upscaling)return false;
        auto& backend=upscaling_dx12.dll?upscaling_dx12:main_dx12;
        if(!backend.dll||!backend.Query)return false;
        ffxQueryGetProviderVersion q{};
        q.header.type=FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION;
        return backend.Query(context,&q.header)==FFX_API_RETURN_OK&&q.versionId&&
               q.versionName&&std::strcmp(q.versionName,"3.1.6")==0;
    }

'''+anchor)
proxy.write_text(s,encoding="utf-8")
print("REVIEW ONLY: active owned fixture export compiled, not production activation")
