#pragma once
// Research owner contract. Calls must be serialized by the actual host.
// Never guess a queue from a prior frame. No hooks or implicit admission.
// The host calls AfterExecute only AFTER its original ExecuteCommandLists,
// and ResetObserved only for the actual successful Reset of this generation.
#include "runway-ffx-input.h"
#include <vector>
namespace realism::runway {
class LateSlot {
 enum class Phase {Empty,Recording,Closed,Reset,Poisoned};
 Phase phase_=Phase::Empty;
 UINT64 generation_=0,lastGeneration_=0,native_=0,lastNative_=0,serial_=0;
 bool seen_=false;
 ComPtr<ID3D12Device> device_;
 ComPtr<ID3D12GraphicsCommandList> list_;
 ComPtr<ID3D12CommandQueue> queue_;
 ComPtr<ID3D12Fence> fence_;
 std::vector<ComPtr<IUnknown>> retained_;
 bool Poison() noexcept {phase_=Phase::Poisoned;return false;}
 bool healthy()const noexcept{return device_&&SUCCEEDED(device_->GetDeviceRemovedReason());}
 bool matches(ID3D12GraphicsCommandList* l,UINT64 g)const noexcept{return g==generation_&&Same(list_.Get(),l);}
public:
 LateSlot()=default;
 LateSlot(const LateSlot&)=delete;LateSlot& operator=(const LateSlot&)=delete;
 ~LateSlot(){
    // An uncertain or still resubmittable list must not lose GPU references.
    if(phase_!=Phase::Empty){
       for(auto& r:retained_)(void)r.Detach();
       (void)device_.Detach();(void)list_.Detach();(void)queue_.Detach();(void)fence_.Detach();
    }
 }
 bool Reserve(ID3D12Device* d,ID3D12GraphicsCommandList* l,UINT64 generation,UINT64 native,
              const Evidence& e,const std::vector<ComPtr<IUnknown>>& dependencies) noexcept{
    if(phase_!=Phase::Empty||!generation||!d||!l||
       !e.preUI||!e.native||!e.encoding||!e.projection||!e.motion||!e.states||!e.ownership||
       !e.externalFGOff||!e.history||!Device(d,l)||FAILED(d->GetDeviceRemovedReason())||
       l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||dependencies.empty()||dependencies.size()>64||
       (seen_&&(generation<=lastGeneration_||native<=lastNative_)))return false;
    for(const auto& r:dependencies)if(!r)return false;
    ComPtr<ID3D12Fence> f;
    if(FAILED(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&f))))return false;
    try{retained_=dependencies;}catch(...){return false;}
    device_=d;list_=l;fence_=f;generation_=generation;native_=native;serial_=0;
    phase_=Phase::Recording;return true;
 }
 bool Closed(ID3D12GraphicsCommandList* l,UINT64 generation,HRESULT result) noexcept{
    if(phase_==Phase::Empty||phase_==Phase::Poisoned)return false;
    if(!Same(list_.Get(),l))return false;
    if(!matches(l,generation)||phase_!=Phase::Recording||FAILED(result)||!healthy())return Poison();
    phase_=Phase::Closed;return true;
 }
 // Only for the ORIGINAL host batch, immediately after the actual call.
 // Any repeated execution of this closed generation requires a new signal.
 // An unexpected queue poisons the bounded slot; never discard references.
 bool AfterExecute(ID3D12CommandQueue* q,UINT count,ID3D12CommandList* const* batch,UINT64 generation) noexcept{
    if(phase_==Phase::Empty||phase_==Phase::Poisoned)return false;
    if(!batch||!count||count>256)return Poison();
    UINT matchesCount=0;
    for(UINT i=0;i<count;i++)if(Same(list_.Get(),batch[i]))++matchesCount;
    if(!matchesCount)return false;
    if(matchesCount!=1||phase_!=Phase::Closed||generation!=generation_||!q||
       !Device(device_.Get(),q)||q->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||
       !healthy()||(queue_&&!Same(queue_.Get(),q))||serial_>=UINT64_MAX-1)return Poison();
    if(!queue_)queue_=q;
    // Private fence, signaled on the actual queue, never via CPU Fence::Signal.
    UINT64 next=serial_+1;
    if(FAILED(q->Signal(fence_.Get(),next))||!healthy())return Poison();
    serial_=next;return true;
 }
 bool ResetObserved(ID3D12GraphicsCommandList* l,UINT64 generation,HRESULT hr) noexcept{
    if(phase_==Phase::Empty||phase_==Phase::Poisoned||!Same(list_.Get(),l))return false;
    // Reset may legally occur while GPU work is pending; keep all references.
    if(!matches(l,generation)||phase_!=Phase::Closed||!serial_||FAILED(hr)||!healthy())return Poison();
    phase_=Phase::Reset;return true;
 }
 bool Retire() noexcept{
    if(phase_!=Phase::Reset)return false;
    UINT64 done=fence_->GetCompletedValue();
    if(done==UINT64_MAX||!healthy())return Poison();
    if(done<serial_)return false;
    lastGeneration_=generation_;lastNative_=native_;seen_=true;
    retained_.clear();queue_.Reset();list_.Reset();fence_.Reset();device_.Reset();
    phase_=Phase::Empty;return true;
 }
 bool Busy()const noexcept{return phase_!=Phase::Empty;}
 // An upstream owner with contradictory identity/lifecycle evidence must
 // quarantine the actual slot too. Never reinterpret a later notification
 // as retroactive proof of a missed or ambiguous submission.
 void Quarantine() noexcept {if(phase_!=Phase::Empty)Poison();}
 bool Poisoned()const noexcept{return phase_==Phase::Poisoned;}
 UINT64 Submissions()const noexcept{return serial_;}
};
}
