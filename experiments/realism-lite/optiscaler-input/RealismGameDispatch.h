// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Compiled seam at OptiScaler's actual FSR31FeatureDx12::Evaluate call.
// No owner producer exists in this revision. The only live caller passes null.
// Passive binding journals, environment variables and profile flags cannot
// construct permission to record. A future host owner must supply evidence.
#include "runway-owner-dispatch.h"
namespace RealismGameDispatch {
using namespace realism::runway;
struct OwnerCall {
    HostRecorder& recorder;
    OwnerDispatchSession& session;
    const OwnerDispatchFrame& frame;
    const HostRestore& restore;
    const std::vector<ComPtr<IUnknown>>& dependencies;
    // The owner must prove that replay at this boundary is sufficient; RCAS,
    // scaling, auto-exposure and menu passes can otherwise change bindings.
    bool finalBindingBoundaryVerified=false;
    bool providerCallCannotThrow=false;
};
template<class Provider>
ffxReturnCode_t Invoke(ffxContext* context, const ffxDispatchDescUpscale& original,
                       ID3D12GraphicsCommandList* list, const OwnerCall* owner,
                       Provider&& provider) {
    // Preserve the exact original descriptor pointer, provider, return code
    // and exception behaviour when no authorized owner is present.
    if(!owner || !owner->finalBindingBoundaryVerified || !owner->providerCallCannotThrow)
        return provider(context,&original.header);
    auto result=owner->session.Invoke(owner->recorder,original,list,owner->frame,
        owner->restore,owner->dependencies,[&](const ffxDispatchDescUpscale& desc) noexcept {
            return provider(context,&desc.header);
        });
    // Do not retry after recording. This is the original provider status,
    // including errors; session remembers a recorded failure.
    return result.status;
}
}
