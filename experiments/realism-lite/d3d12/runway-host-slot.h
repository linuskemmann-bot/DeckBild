#pragma once
// Prototype admission/retirement for one host-owned recording.
// The owner supplies actual native frame, submission generation, queue/fence,
// and all resources used by the recorded work. No hook or submission here.
#include "runway-ffx-input.h"
#include <vector>
namespace realism::runway {
class HostSlot {
 enum class Phase { Empty, Recorded, Submitted, Poisoned };
 Phase phase_=Phase::Empty;
 UINT64 generation_=0,lastGeneration_=0,native_=0,lastNative_=0,expected_=0,lastFence_=0;
 bool seen_=false;
 ComPtr<ID3D12Device> device_;
 ComPtr<ID3D12CommandQueue> queue_;
 ComPtr<ID3D12GraphicsCommandList> list_;
 ComPtr<ID3D12Fence> fence_;
 std::vector<ComPtr<IUnknown>> retained_;
 bool Poison() noexcept {phase_=Phase::Poisoned;return false;}
public:
 HostSlot()=default;
 HostSlot(const HostSlot&)=delete;
 HostSlot& operator=(const HostSlot&)=delete;
 ~HostSlot(){
   // One bounded slot: uncertain GPU work must not lose references.
   if(phase_!=Phase::Empty){
     for(auto& r:retained_)(void)r.Detach();
     (void)device_.Detach();(void)queue_.Detach();(void)list_.Detach();(void)fence_.Detach();
   }
 }
 bool Reserve(ID3D12Device* d,ID3D12CommandQueue* q,ID3D12GraphicsCommandList* l,ID3D12Fence* f,
              UINT64 generation,UINT64 nativeFrame,UINT64 fenceValue,const Evidence& e,
              const std::vector<ComPtr<IUnknown>>& dependencies){
   if(phase_!=Phase::Empty||!generation||!fenceValue||fenceValue==UINT64_MAX||
      !e.preUI||!e.native||!e.encoding||!e.projection||!e.motion||!e.states||!e.ownership||
      !e.externalFGOff||!e.history||!d||!q||!l||!f||dependencies.empty()||dependencies.size()>64||
      !Device(d,q)||!Device(d,l)||!Device(d,f)||FAILED(d->GetDeviceRemovedReason())||
      q->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||
      (seen_&&(generation<=lastGeneration_||nativeFrame<=lastNative_||fenceValue<=lastFence_))||
      f->GetCompletedValue()>=fenceValue)return false;
   for(const auto& item:dependencies)if(!item)return false;
   // Allocate/retain before marking pending; the owner may safely bypass on allocation failure.
   try{retained_=dependencies;}catch(...){return false;}
   device_=d;queue_=q;list_=l;fence_=f;generation_=generation;native_=nativeFrame;expected_=fenceValue;
   phase_=Phase::Recorded;return true;
 }
 bool Submitted(ID3D12CommandQueue* q,ID3D12GraphicsCommandList* l,ID3D12Fence* f,
                UINT64 generation,UINT64 value,HRESULT signalResult){
   if(phase_!=Phase::Recorded)return false;
   if(!Same(queue_.Get(),q)||!Same(list_.Get(),l)||!Same(fence_.Get(),f)||
      generation!=generation_||value!=expected_||FAILED(signalResult)||FAILED(device_->GetDeviceRemovedReason()))return Poison();
   phase_=Phase::Submitted;return true;
 }
 bool Retire(){
   if(phase_!=Phase::Submitted)return false;
   auto value=fence_->GetCompletedValue();
   if(value==UINT64_MAX||FAILED(device_->GetDeviceRemovedReason()))return Poison();
   if(value<expected_)return false;
   lastGeneration_=generation_;lastNative_=native_;lastFence_=expected_;seen_=true;
   retained_.clear();device_.Reset();queue_.Reset();list_.Reset();fence_.Reset();phase_=Phase::Empty;return true;
 }
 bool Busy()const noexcept{return phase_!=Phase::Empty;}
};
}
