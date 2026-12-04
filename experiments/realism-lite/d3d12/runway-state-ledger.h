#pragma once
// Explicit owner journal for one serialized, known command-list generation.
// NOT an inference from FFX declarations, a passive hook, or permission to
// use game resources. The owner must report creation/import and ALL relevant
// state transitions and invalidate on any unobserved work or ownership change.
// No implicit promotion/decay, split/alias barriers or enhanced-barrier support.
#include "runway-ffx-input.h"
namespace realism::runway {
class StateLedger {
 struct Entry {ComPtr<ID3D12Resource> resource;D3D12_RESOURCE_STATES state=D3D12_RESOURCE_STATE_COMMON;};
 std::array<Entry,64> entries_{};
 ComPtr<ID3D12Device> device_;
 ComPtr<ID3D12GraphicsCommandList> list_;
 UINT count_=0;
 UINT64 generation_=0;
 bool open_=false;
 Entry* Find(ID3D12Resource* resource) noexcept{
    if(resource)for(UINT i=0;i<count_;i++)if(Same(entries_[i].resource.Get(),resource))return &entries_[i];
    return nullptr;
 }
 bool Has(const FfxApiResource& r,D3D12_RESOURCE_STATES expected,UINT ffxState,bool optional=false)const noexcept{
    if(!r.resource)return optional;
    auto* resource=static_cast<ID3D12Resource*>(r.resource);
    if(r.state!=ffxState)return false;
    for(UINT i=0;i<count_;i++)if(Same(entries_[i].resource.Get(),resource))return entries_[i].state==expected;
    return false;
 }
public:
 StateLedger()=default;
 StateLedger(const StateLedger&)=delete;StateLedger& operator=(const StateLedger&)=delete;
 bool Begin(ID3D12Device* d,ID3D12GraphicsCommandList* l,UINT64 g,bool serializedOwner)noexcept{
    if(!serializedOwner||!g||g<=generation_||!d||!l||!Device(d,l)||
       l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||FAILED(d->GetDeviceRemovedReason())){Invalidate();return false;}
    entries_={};count_=0;device_=d;list_=l;generation_=g;open_=true;return true;
 }
 bool Open()const noexcept{return open_;}
 void Invalidate()noexcept{open_=false;}
 // Only call for successful owner-created committed textures or imported
 // resources whose exact state, lifetime and prior synchronization are proved.
 // A caller-supplied state is NOT proof unless the owner witnessed the source.
 bool Register(ID3D12Resource* r,D3D12_RESOURCE_STATES state,bool verifiedOrigin)noexcept{
    if(!open_||!verifiedOrigin||!Device(device_.Get(),r)||Find(r)||count_>=entries_.size()){Invalidate();return false;}
    const auto desc=r->GetDesc();
    D3D12_FEATURE_DATA_FORMAT_INFO fmt{desc.Format,0};
    if(desc.Dimension!=D3D12_RESOURCE_DIMENSION_TEXTURE2D||desc.DepthOrArraySize!=1||desc.MipLevels!=1||
       desc.SampleDesc.Count!=1||FAILED(device_->CheckFeatureSupport(D3D12_FEATURE_FORMAT_INFO,&fmt,sizeof(fmt)))||fmt.PlaneCount!=1){
        Invalidate();return false;
    }
    entries_[count_++]={r,state};return true;
 }
 // Only after the owner has recorded the ORIGINAL barrier batch on this list.
 // Unknown resources may be unrelated; aliasing or unknown barrier types
 // invalidate the entire snapshot. Explicitly invalidate on opaque operations.
 bool AfterBarriers(ID3D12GraphicsCommandList* l,UINT64 g,UINT n,const D3D12_RESOURCE_BARRIER* barriers)noexcept{
    if(!open_||g!=generation_||!Same(l,list_.Get())||n>256||(n&&!barriers)){Invalidate();return false;}
    for(UINT i=0;i<n;i++){
       const auto& b=barriers[i];
       if(b.Type==D3D12_RESOURCE_BARRIER_TYPE_UAV){
          if(b.Flags!=D3D12_RESOURCE_BARRIER_FLAG_NONE){Invalidate();return false;}
          continue;
       }
       if(b.Type!=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION){Invalidate();return false;}
       if(!b.Transition.pResource||b.Flags!=D3D12_RESOURCE_BARRIER_FLAG_NONE){Invalidate();return false;}
       auto* e=Find(b.Transition.pResource);
       if(!e)continue;
       if(
          (b.Transition.Subresource!=0&&b.Transition.Subresource!=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES)||
          e->state!=b.Transition.StateBefore){Invalidate();return false;}
       e->state=b.Transition.StateAfter;
    }
    return true;
 }
 bool Matches(const ffxDispatchDescUpscale& d,ID3D12GraphicsCommandList* l,UINT64 g)const noexcept{
    if(!open_||g!=generation_||d.commandList!=l||!Same(list_.Get(),l)||
       FAILED(device_->GetDeviceRemovedReason()))return false;
    constexpr auto read=D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    constexpr auto ffxRead=FFX_API_RESOURCE_STATE_COMPUTE_READ;
    if(!Has(d.color,read,ffxRead)||!Has(d.depth,read,ffxRead)||!Has(d.motionVectors,read,ffxRead)||
       !Has(d.output,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,FFX_API_RESOURCE_STATE_UNORDERED_ACCESS)||
       !Has(d.exposure,read,ffxRead,true)||!Has(d.reactive,read,ffxRead,true)||
       !Has(d.transparencyAndComposition,read,ffxRead,true))return false;
    // COM identity, not just pointer value or matching dimensions.
    std::array<const FfxApiResource*,7> inputs={&d.color,&d.depth,&d.motionVectors,&d.output,&d.exposure,&d.reactive,&d.transparencyAndComposition};
    for(size_t i=0;i<inputs.size();i++)if(inputs[i]->resource)
       for(size_t j=0;j<i;j++)if(inputs[j]->resource&&Same(static_cast<ID3D12Resource*>(inputs[i]->resource),static_cast<ID3D12Resource*>(inputs[j]->resource)))return false;
    return true;
 }
 bool Consume(const ffxDispatchDescUpscale& d,ID3D12GraphicsCommandList* l,UINT64 g)noexcept{
    if(!Matches(d,l,g))return false;
    // A provider call is opaque; this generation's snapshot cannot be reused
    // afterwards even if recording was ultimately denied.
    Invalidate();return true;
 }
};
}
