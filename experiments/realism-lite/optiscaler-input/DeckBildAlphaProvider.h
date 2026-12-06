#pragma once
// Internal native bridge. No public activation API, no environment or
// observation-derived permission. The actual renderer owner must provide
// its live session AND current verified frame contract at the call site.
// The owner also owns Close/Execute/Reset/Retire and session lifetime.
#include "runway-alpha-session.h"
namespace DeckBildAlphaProvider {
using realism::runway::AlphaSession;
using realism::runway::AlphaFrame;
struct OwnerCall final {
 AlphaSession& session;
 const AlphaFrame& frame;
 realism::runway::AlphaDecision* decision=nullptr;
};
template<class Original>
ffxReturnCode_t Dispatch(ffxContext* context,const ffxDispatchDescHeader* desc,
                         const OwnerCall* owner,Original&& original) noexcept {
 // No owner => no model initialization, no extra GPU commands, no descriptor
 // mutation, no provider retry. Not even a session object is constructed.
 if(!owner)return original(context,desc);
 auto result=owner->session.Dispatch(context,desc,&owner->frame,
     std::forward<Original>(original),[]() noexcept {},true);
 if(owner->decision)*owner->decision=result;
 return result.result;
}
}
