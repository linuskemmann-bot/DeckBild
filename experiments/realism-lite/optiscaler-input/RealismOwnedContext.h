// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Explicit owner lifecycle for a single verified FFX context epoch.
// Research only: no automatic registration, game identity inference, hook
// installation, or authorization from observer logs or profile variables.
// All calls must be serialized by the actual owner. The original host always
// controls its queue, lists, provider context and their destruction.
#include "RealismGameDispatch.h"
namespace RealismGameDispatch {
class OwnedContext {
    HostRecorder& recorder_;
    OwnerDispatchSession& session_;
    ComPtr<ID3D12Device> device_;
    ffxContext* context_=nullptr;
    UINT64 epoch_=0,pendingGeneration_=0;
    ComPtr<ID3D12GraphicsCommandList> pending_;
    BudgetKey pendingKey_{};
    BudgetSample sample_{};
    BudgetDecision lastBudget_=BudgetDecision::Unrestricted;
    bool probeUsed_=false;
    bool bound_=false,revoked_=false,faulted_=false,quarantined_=false;
    bool Contradiction() noexcept {
        faulted_=quarantined_=true;
        recorder_.QuarantineLate();
        return false;
    }
    bool notification(UINT64 epoch,ID3D12GraphicsCommandList* list,UINT64 generation) noexcept {
        if(!pending_||!Same(pending_.Get(),list))return false;
        if(epoch!=epoch_||generation!=pendingGeneration_){return Contradiction();}
        return true;
    }
public:
    OwnedContext(HostRecorder& recorder,OwnerDispatchSession& session) noexcept:recorder_(recorder),session_(session){}
    OwnedContext(const OwnedContext&)=delete;OwnedContext& operator=(const OwnedContext&)=delete;
    // Once per actual context creation epoch. Never rebind or reuse a revoked
    // owner object for a recreated context (including the same pointer value).
    bool Bind(ffxContext* context,ID3D12Device* device,UINT64 epoch,bool ownerContextVerified) noexcept {
        if(bound_||revoked_||faulted_||!context||!device||!epoch||!ownerContextVerified||recorder_.Ready()||recorder_.Busy())return false;
        if(!recorder_.Init(device)){faulted_=true;return false;}
        context_=context;device_=device;epoch_=epoch;bound_=true;return true;
    }
    void Revoke() noexcept {revoked_=true;}
    bool Faulted()const noexcept{return faulted_||session_.Faulted();}
    bool Pending()const noexcept{return recorder_.Busy();}
    BudgetDecision LastBudgetDecision()const noexcept{return lastBudget_;}
    BudgetSample LastBudgetSample()const noexcept{return sample_;}
    bool Quarantined()const noexcept{return quarantined_;}
    // This concerns the *owner's* resources only, not permission to delay or
    // intercept the game's actual context destruction.
    bool OwnerDrained()const noexcept{return revoked_&&!recorder_.Busy()&&!pending_;}
    template<class Provider>
    ffxReturnCode_t Dispatch(ffxContext* context,UINT64 epoch,const ffxDispatchDescUpscale& original,
                       ID3D12GraphicsCommandList* list,const OwnerDispatchFrame& frame,
                       const HostRestore& restore,const std::vector<ComPtr<IUnknown>>& dependencies,
                       bool finalBoundaryVerified,bool providerCannotThrow,Provider&& provider) {
        auto bypass=[&]() {
            if(frame.stateLedger)frame.stateLedger->Invalidate();
            return provider(context,&original.header);
        };
        if(!bound_||revoked_||Faulted()||context!=context_||epoch!=epoch_||
           recorder_.Busy()||pending_||!list||!Device(device_.Get(),list)||
           !finalBoundaryVerified||!providerCannotThrow)
            return bypass();
        if(!frame.stateLedger||!frame.stateLedger->Matches(original,list,frame.generation))
            return bypass();
        // Exact context epoch is already bound. Distinguish variants and
        // geometry; do not extrapolate timings to a different resolution.
        const BudgetKey key{original.renderSize.width,original.renderSize.height,
            original.upscaleSize.width,original.upscaleSize.height,frame.flags,
            UINT(frame.typedHalf)|(UINT(frame.typedHalfMotion)<<1)|(UINT(frame.poolPrivate)<<2)|
            (UINT(frame.corrected)<<3)|(UINT(frame.privateRecovery)<<4)|(UINT(frame.extendedRender)<<5)|(UINT(frame.typedDepthView)<<6)|(UINT(frame.sdkRawMotion)<<7)};
        lastBudget_=DecideBudget(frame.budget,key,frame.nativeFrame,sample_,probeUsed_);
        if(!Permitted(lastBudget_))return bypass();
        if(!frame.stateLedger->Consume(original,list,frame.generation))return bypass();
        auto prepared=frame;
        if(frame.budget.enabled)prepared.measureCost=true;
        OwnerCall call{recorder_,session_,prepared,restore,dependencies,finalBoundaryVerified,providerCannotThrow};
        auto rc=Invoke(context,original,list,&call,std::forward<Provider>(provider));
        // A busy recorder after a previously idle dispatch implies that it
        // reserved and recorded commands. Only now publish the pending identity.
        // Caller serialization forbids lifecycle callbacks inside this boundary.
        if(recorder_.Busy()){
            pending_=list;pendingGeneration_=frame.generation;pendingKey_=key;
            if(lastBudget_==BudgetDecision::Probe)probeUsed_=true;
        }
        if(session_.Faulted())faulted_=true;
        return rc;
    }
    bool Closed(UINT64 epoch,ID3D12GraphicsCommandList* list,UINT64 generation,HRESULT hr) noexcept {
        if(!notification(epoch,list,generation))return false;
        if(!recorder_.LateClosed(list,generation,hr)){return Contradiction();}
        return true;
    }
    bool AfterExecute(UINT64 epoch,ID3D12CommandQueue* queue,UINT count,ID3D12CommandList* const* batch,UINT64 generation) noexcept {
        if(!pending_)return false;
        if(!batch||!count||count>256){return Contradiction();}
        bool matched=false;
        for(UINT i=0;i<count;i++)if(Same(pending_.Get(),batch[i]))matched=true;
        if(!matched)return false;
        if(epoch!=epoch_||generation!=pendingGeneration_){return Contradiction();}
        if(!recorder_.LateExecuted(queue,count,batch,generation)){return Contradiction();}
        return true;
    }
    bool ResetObserved(UINT64 epoch,ID3D12GraphicsCommandList* list,UINT64 generation,HRESULT hr) noexcept {
        if(!notification(epoch,list,generation))return false;
        if(!recorder_.LateReset(list,generation,hr)){return Contradiction();}
        return true;
    }
    bool TryRetire() noexcept {
        // Even revoked/faulted owners must drain their known valid lifecycle.
        if(quarantined_||!pending_||!recorder_.Retire())return false;
        const auto cost=recorder_.LastCost();
        sample_=BudgetSample{};
        if(cost.valid)sample_={pendingKey_,cost.nativeFrame,cost.milliseconds,true};
        pending_.Reset();pendingGeneration_=0;pendingKey_=BudgetKey{};return true;
    }
};
}
