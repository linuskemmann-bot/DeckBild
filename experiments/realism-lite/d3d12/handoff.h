#pragma once
// Original input descriptor is never mutated. The downstream caller owns
// the submission and must retain the FrameSlot through GPU completion.
#include "frame-runtime.h"
namespace realism {
template<class Dispatch,class MakeReadableResource>
bool CorrectedDispatch(const Dispatch& original,Dispatch& candidate,const FrameSlot& slot,
    ID3D12GraphicsCommandList* list,bool acceptsFp16,MakeReadableResource makeResource){
    auto* source=static_cast<ID3D12Resource*>(original.color.resource);
    auto* corrected=slot.CorrectedFor(list,source);
    if(!corrected||!source||!acceptsFp16)return false;
    auto d=corrected->GetDesc(),s=source->GetDesc();
    if(d.Format!=DXGI_FORMAT_R16G16B16A16_FLOAT||
       d.Width!=original.renderSize.width||d.Height!=original.renderSize.height||
       d.Width!=s.Width||d.Height!=s.Height||d.MipLevels!=1||
       d.DepthOrArraySize!=1||d.SampleDesc.Count!=1)return false;
    // The host-specific factory MUST construct the correct API resource
    // description and compute-read state; never copy stale format/state fields.
    auto replacement=makeResource(corrected);
    if(replacement.resource!=corrected)return false;
    auto copy=original;
    copy.color=replacement;
    candidate=copy;
    return true;
}
}
