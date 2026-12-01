#pragma once
// Adapter-neutral, serialized admission for a verified native input BEFORE FG.
// Never infer native identity from Present counts or a configured FG name.
// Tokens are host-provided opaque identities, not dereferenced pointers.
#include <cstdint>
namespace realism {
enum class FGProvider { Unknown, XeFG, FSRFG, External };
enum class FrameKind { Unknown, Native, Generated };
struct FGFrameEvidence {
    FGProvider provider=FGProvider::Unknown;
    FrameKind kind=FrameKind::Unknown;
    uint64_t epoch=0,frame=0,context=0,resource=0,queue=0;
    bool beforeInterpolation=false,identityVerified=false,resourceVerified=false,
         orderVerified=false,lifetimeVerified=false,hudSeparated=false,
         encodingVerified=false,coherentFGInputs=false;
};
class FGAdmission {
    uint64_t epoch_=0,context_=0,queue_=0,last_=0;
    FGProvider provider_=FGProvider::Unknown;
    bool armed_=false,seen_=false;
public:
    // Re-arm only after the previous host context has been safely retired.
    bool Begin(uint64_t epoch,FGProvider provider,uint64_t context,uint64_t queue,bool retired){
        if(!retired||!epoch||epoch<=epoch_||!context||!queue||
           (provider!=FGProvider::XeFG&&provider!=FGProvider::FSRFG))return false;
        epoch_=epoch;provider_=provider;context_=context;queue_=queue;
        armed_=true;seen_=false;last_=0;return true;
    }
    void Stop(){armed_=false;}
    bool Admit(const FGFrameEvidence& e){
        if(!armed_||e.epoch!=epoch_||e.provider!=provider_||e.context!=context_||e.queue!=queue_||
           !e.resource||e.kind!=FrameKind::Native||!e.beforeInterpolation||!e.identityVerified||
           !e.resourceVerified||!e.orderVerified||!e.lifetimeVerified||!e.hudSeparated||
           !e.encodingVerified||!e.coherentFGInputs||(seen_&&e.frame<=last_))return false;
        // Reserve once before recording. Failure must not allow duplicate work.
        seen_=true;last_=e.frame;return true;
    }
};
}
