#pragma once
// Isolated research handoff on a single serialized DIRECT queue.
// The owner must report actual ExecuteCommandLists + Signal, and retain every
// other dependency (allocator, descriptor heap, PSO, upstream resources).
// This class neither submits nor waits, and cannot prove external state/order.
#include "runway-ffx-input.h"
namespace realism::runway {
class SceneLease {
 enum class Phase { Empty, Recorded, ProducerSubmitted, ConsumerSubmitted, Retired, Failed };
 Phase phase_=Phase::Empty;
 ComPtr<ID3D12Device> device_;
 ComPtr<ID3D12CommandQueue> queue_;
 ComPtr<ID3D12GraphicsCommandList> producer_,consumer_;
 ComPtr<ID3D12Fence> fence_;
 ComPtr<ID3D12Resource> source_,corrected_,depth_,motion_,output_;
 ffxDispatchDescUpscale original_{};
 UINT64 first_=0,last_=0;
 bool issued_=false;
 bool Fault() noexcept {phase_=Phase::Failed;return false;}
 bool SameReceipt(ID3D12CommandQueue* q,ID3D12GraphicsCommandList* l,ID3D12Fence* f,ID3D12GraphicsCommandList* expected) const {
   return Same(queue_.Get(),q)&&Same(expected,l)&&Same(fence_.Get(),f);
 }
public:
 SceneLease()=default;
 SceneLease(const SceneLease&)=delete;
 SceneLease& operator=(const SceneLease&)=delete;
 ~SceneLease(){
   // An owner that abandons an unretired lease may still have GPU work.
   // Quarantine the bounded references for process lifetime, not unsafe reuse.
   if(phase_!=Phase::Empty&&phase_!=Phase::Retired){
     (void)source_.Detach();(void)corrected_.Detach();(void)depth_.Detach();
     (void)motion_.Detach();(void)output_.Detach();(void)producer_.Detach();
     (void)consumer_.Detach();(void)fence_.Detach();(void)queue_.Detach();(void)device_.Detach();
   }
 }
 bool Bind(ID3D12Device* d,ID3D12CommandQueue* q,ID3D12GraphicsCommandList* p,
           ID3D12GraphicsCommandList* c,ID3D12Fence* f,UINT64 first,
           const ffxDispatchDescUpscale& original,ID3D12Resource* corrected,
           bool orderedOwner,bool backendAcceptsRGBA32F,bool readStateRecorded){
   if(phase_!=Phase::Empty||!orderedOwner||!backendAcceptsRGBA32F||!readStateRecorded||
      !d||!q||!p||!c||!f||!corrected||!first||first>=UINT64_MAX-1||
      !Device(d,q)||!Device(d,p)||!Device(d,c)||!Device(d,f)||
      q->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||
      p->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||c->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||
      Same(p,c)||!Same(c,static_cast<ID3D12GraphicsCommandList*>(original.commandList))||
      FAILED(d->GetDeviceRemovedReason())||f->GetCompletedValue()>=first||
      original.header.type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||original.header.pNext||
      original.exposure.resource||original.reactive.resource||original.transparencyAndComposition.resource)return false;
   // Optional surfaces are not yet owned/retained by this narrow fixture lease.
   const UINT w=original.renderSize.width,h=original.renderSize.height;
   auto* src=static_cast<ID3D12Resource*>(original.color.resource);
   auto* dep=static_cast<ID3D12Resource*>(original.depth.resource);
   auto* mv=static_cast<ID3D12Resource*>(original.motionVectors.resource);
   auto* out=static_cast<ID3D12Resource*>(original.output.resource);
   if(w<4||h<4||w>1280||h>800||!Device(d,out)||
      original.upscaleSize.width!=w*2||original.upscaleSize.height!=h*2||
      original.output.state!=FFX_API_RESOURCE_STATE_UNORDERED_ACCESS||
      !Texture(d,original.color,w,h,DXGI_FORMAT_R32G32B32A32_FLOAT)||
      !Texture(d,original.depth,w,h,DXGI_FORMAT_R32_FLOAT)||
      !Texture(d,original.motionVectors,w,h,DXGI_FORMAT_R32G32_FLOAT)||
      !Texture(d,ffxApiGetResourceDX12(corrected,FFX_API_RESOURCE_STATE_COMPUTE_READ),w,h,DXGI_FORMAT_R32G32B32A32_FLOAT))return false;
   auto od=out->GetDesc();auto actual=ffxApiGetResourceDX12(out,FFX_API_RESOURCE_STATE_UNORDERED_ACCESS).description;
   if(od.Dimension!=D3D12_RESOURCE_DIMENSION_TEXTURE2D||od.Width!=w*2||od.Height!=h*2||
      od.Format!=DXGI_FORMAT_R32G32B32A32_FLOAT||od.MipLevels!=1||od.DepthOrArraySize!=1||od.SampleDesc.Count!=1||
      !(od.Flags&D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS)||
      original.output.description.width!=actual.width||original.output.description.height!=actual.height||
      original.output.description.format!=actual.format||original.output.description.depth!=actual.depth||
      original.output.description.type!=actual.type)return false;
   ID3D12Resource* all[]={src,dep,mv,out,corrected};
   for(unsigned i=0;i<5;i++)for(unsigned j=0;j<i;j++)if(Same(all[i],all[j]))return false;
   device_=d;queue_=q;producer_=p;consumer_=c;fence_=f;source_=src;depth_=dep;motion_=mv;output_=out;corrected_=corrected;
   original_=original;first_=first;last_=first+1;phase_=Phase::Recorded;return true;
 }
 bool ProducerSubmitted(ID3D12CommandQueue* q,ID3D12GraphicsCommandList* l,ID3D12Fence* f,UINT64 value,HRESULT hr){
   if(phase_!=Phase::Recorded)return false;
   if(!SameReceipt(q,l,f,producer_.Get())||value!=first_||FAILED(hr)||FAILED(device_->GetDeviceRemovedReason()))return Fault();
   phase_=Phase::ProducerSubmitted;return true;
 }
 bool Candidate(ID3D12GraphicsCommandList* list,ffxDispatchDescUpscale& candidate){
   if(phase_!=Phase::ProducerSubmitted||issued_||!Same(consumer_.Get(),list)||FAILED(device_->GetDeviceRemovedReason()))return false;
   auto copy=original_;
   copy.color=ffxApiGetResourceDX12(corrected_.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
   candidate=copy;issued_=true;return true;
 }
 bool ConsumerSubmitted(ID3D12CommandQueue* q,ID3D12GraphicsCommandList* l,ID3D12Fence* f,UINT64 value,HRESULT hr){
   if(phase_!=Phase::ProducerSubmitted||!issued_)return false;
   if(!SameReceipt(q,l,f,consumer_.Get())||value!=last_||FAILED(hr)||FAILED(device_->GetDeviceRemovedReason()))return Fault();
   phase_=Phase::ConsumerSubmitted;return true;
 }
 bool Retire(){
   if(phase_!=Phase::ConsumerSubmitted)return false;
   const auto completed=fence_->GetCompletedValue();
   if(completed==UINT64_MAX||FAILED(device_->GetDeviceRemovedReason()))return Fault();
   if(completed<last_)return false;
   phase_=Phase::Retired;original_={};source_.Reset();corrected_.Reset();depth_.Reset();motion_.Reset();output_.Reset();
   producer_.Reset();consumer_.Reset();fence_.Reset();queue_.Reset();device_.Reset();
   return true;
 }
 bool Pending() const noexcept {return phase_!=Phase::Empty&&phase_!=Phase::Retired;}
};
}
