#pragma once
// Owned-resource, same-command-list FG consumer contract.
// Does not attach to an actual FG SDK. Host must attest the native pre-FG
// scene, input coherence, and eventual consumer fence; no automatic inference.
#include "fg-admission.h"
#include "frame-runtime.h"
namespace realism {
class FGSceneHandoff {
    FGAdmission& gate_;
    FrameSlot& slot_;
    FGFrameEvidence evidence_{};
    ID3D12GraphicsCommandList* list_=nullptr;
    ID3D12Resource* source_=nullptr;
    ID3D12Resource* mask_=nullptr;
    bool recorded_=false,taken_=false;
    template<class T> static uint64_t token(T* p){return static_cast<uint64_t>(reinterpret_cast<uintptr_t>(p));}
public:
    FGSceneHandoff(FGAdmission& gate,FrameSlot& slot):gate_(gate),slot_(slot){}
    FGSceneHandoff(const FGSceneHandoff&)=delete;
    FGSceneHandoff& operator=(const FGSceneHandoff&)=delete;
    bool Record(ID3D12GraphicsCommandList* list,ID3D12Resource* source,ID3D12Resource* mask,
                ID3D12CommandQueue* queue,const FGFrameEvidence& e,const InputContract& c){
        if(recorded_||!list||!source||!mask||!queue||!Eligible(c)||
           !slot_.MatchesInputs(source,mask)||!slot_.Ready()||
           e.resource!=token(source)||e.queue!=token(queue)||
           list->GetType()!=queue->GetDesc().Type)return false;
        ComPtr<ID3D12Device> qdev,ldev;ComPtr<IUnknown> a,b;
        if(FAILED(queue->GetDevice(IID_PPV_ARGS(&qdev)))||
           FAILED(list->GetDevice(IID_PPV_ARGS(&ldev)))||
           FAILED(qdev.As(&a))||FAILED(ldev.As(&b))||a.Get()!=b.Get())return false;
        if(!gate_.Admit(e))return false;
        if(!slot_.Record(list,c))return false;
        evidence_=e;list_=list;source_=source;mask_=mask;recorded_=true;taken_=false;
        return true;
    }
    // A single corrected resource selection per admitted native frame.
    // The consumer must execute on this list, restore output NPS state,
    // and be included in the eventual fence. Never expose a stale texture.
    ID3D12Resource* Take(ID3D12GraphicsCommandList* list,ID3D12Resource* source,
                         ID3D12Resource* mask,ID3D12CommandQueue* queue,
                         const FGFrameEvidence& e){
        if(!recorded_||taken_||!gate_.IsCurrent(e)||list!=list_||source!=source_||mask!=mask_||
           e.kind!=FrameKind::Native||e.provider!=evidence_.provider||
           e.epoch!=evidence_.epoch||e.frame!=evidence_.frame||
           e.context!=evidence_.context||e.resource!=evidence_.resource||
           e.queue!=evidence_.queue||token(queue)!=evidence_.queue)return nullptr;
        auto* out=slot_.CorrectedFor(list,source);
        if(out)taken_=true;
        return out;
    }
    bool MarkSubmitted(ID3D12Fence* fence,UINT64 value){
        if(!recorded_||!slot_.MarkSubmitted(fence,value))return false;
        recorded_=false;taken_=false;list_=nullptr;source_=nullptr;mask_=nullptr;
        return true;
    }
};
}
