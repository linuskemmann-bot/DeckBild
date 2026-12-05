"""Observe the actual backend's context-specific provider version, not proxy's synthesized query.
Review-only; keep normal dispatch and public FFX query unchanged.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1])/"OptiScaler/proxies/FfxApi_Proxy.h"
s=p.read_text(encoding="utf-8-sig")
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected upstream layout "+a[:80])
    s=s.replace(a,b)
a="    static ffxReturnCode_t D3D12_CreateContext(ffxContext* context, ffxCreateContextDescHeader* desc,"
once(a,'''    // Query only the actual backend just used to create the context.
    // No application-facing query rewrite, pointer export or context mutation.
    static void AuditNativeUpscaleProvider(FfxModule& backend, ffxContext* context,
                                           FFXStructType type, ffxReturnCode_t result) noexcept
    {
        if (!DeckBildLiveReadback::enabled() || type != FFXStructType::Upscaling ||
            result != FFX_API_RETURN_OK || !context || !*context || !backend.Query)
            return;
        try {
            ffxQueryGetProviderVersion q{};
            q.header.type=FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION;
            auto rc=backend.Query(context,&q.header);
            if(rc!=FFX_API_RETURN_OK || !q.versionName || !q.versionId) {
                LOG_INFO("DeckBild Realism native provider version: unavailable rc={}",(unsigned)rc);
                return;
            }
            // SDK owns a NUL-terminated provider name; export only bounded numeric versions.
            char name[32]{};unsigned i=0,dots=0;
            for(;i<31&&q.versionName[i];++i){
                char c=q.versionName[i];
                if(c=='.')++dots;
                else if(c<'0'||c>'9')return;
                name[i]=c;
            }
            if(i==31||!i||dots!=2)return;
            LOG_INFO("DeckBild Realism native provider version: id={} name={}",q.versionId,name);
        } catch(...) {}
    }

'''+a)
once("            result = upscaling_dx12.CreateContext(context, desc, memCb);\n            contextToType[*context] = type;","            result = upscaling_dx12.CreateContext(context, desc, memCb);\n            AuditNativeUpscaleProvider(upscaling_dx12,context,type,result);\n            contextToType[*context] = type;")
once("            result = main_dx12.CreateContext(context, desc, memCb);\n\n            if (isFg)","            result = main_dx12.CreateContext(context, desc, memCb);\n            AuditNativeUpscaleProvider(main_dx12,context,type,result);\n\n            if (isFg)")
p.write_text(s,encoding="utf-8")
print("PASS context-specific version audit in actual provider creation paths")
