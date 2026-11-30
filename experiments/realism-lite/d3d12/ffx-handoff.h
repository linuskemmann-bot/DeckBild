#pragma once
// Adapter to the exact FidelityFX SDK used by pinned OptiScaler.
// Does not call FSR, submit a list, infer resource states, or enable Realism.
#include "handoff.h"
#include "ffx_upscale.h"
#include "dx12/ffx_api_dx12.h"
namespace realism {
inline bool FfxCorrectedDispatch(const ffxDispatchDescUpscale& original,
    ffxDispatchDescUpscale& candidate,const FrameSlot& slot,
    ID3D12GraphicsCommandList* list,bool acceptsFp16){
    if(original.header.type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||
       original.header.pNext!=nullptr||original.commandList!=list||
       original.color.state!=FFX_API_RESOURCE_STATE_COMPUTE_READ||
       !original.color.resource||original.color.resource==original.output.resource)return false;
    ffxDispatchDescUpscale result{};
    if(!CorrectedDispatch(original,result,slot,list,acceptsFp16,
        [](ID3D12Resource* resource){
            return ffxApiGetResourceDX12(resource,FFX_API_RESOURCE_STATE_COMPUTE_READ);
        }))return false;
    if(result.color.description.format!=FFX_API_SURFACE_FORMAT_R16G16B16A16_FLOAT||
       result.color.description.width!=original.renderSize.width||
       result.color.description.height!=original.renderSize.height||
       result.color.state!=FFX_API_RESOURCE_STATE_COMPUTE_READ)return false;
    candidate=result;
    return true;
}
}
