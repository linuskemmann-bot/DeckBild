#pragma once
// Research bridge for the already-qualified owner recorder. This file is NOT
// wired into OptiScaler game hooks. The owner must provide actual evidence,
// serialized list access, all dependencies and lifecycle receipts.
#include "runway-host-recorder.h"
#include "runway-dispatch-transaction.h"
#include "runway-model-budget.h"
#include "runway-state-ledger.h"
namespace realism::runway {
struct OwnerDispatchFrame {
 UINT64 generation=0,nativeFrame=0;
 UINT flags=0;
 float scaleX=0,scaleY=0,jitterX=0,jitterY=0;
 Evidence evidence{};
 ModelBudget budget{};
 StateLedger* stateLedger=nullptr;
 bool enabled=false,exactComputeRead=false,typedHalf=false,typedHalfMotion=false,typedDepthView=false,sdkRawMotion=false;
 bool corrected=true,privateRecovery=false,extendedRender=false,poolPrivate=false,measureCost=false;
};
class OwnerDispatchSession {
 bool faulted_=false;
public:
 bool Faulted()const noexcept{return faulted_;}
 // Must be called at the host's final FSR operation boundary, after owner
 // validation. dispatch performs the original provider call and any
 // owner-required post-dispatch operations before binding replay.
 // Do not call with a passive log or guessed owner evidence.
 template<class Dispatch>
 auto Invoke(HostRecorder& recorder, const ffxDispatchDescUpscale& original,
             ID3D12GraphicsCommandList* list,const OwnerDispatchFrame& frame,
             const HostRestore& restore,const std::vector<ComPtr<IUnknown>>& dependencies,
             Dispatch&& dispatch) noexcept {
   const bool admitted=frame.enabled&&!faulted_&&frame.generation&&
       list&&original.commandList==list&&restore.Ready(list,frame.generation)&&
       frame.exactComputeRead&&frame.evidence.states&&frame.evidence.ownership&&
       frame.evidence.native&&frame.evidence.preUI&&frame.evidence.encoding&&
       frame.evidence.projection&&frame.evidence.motion&&frame.evidence.externalFGOff;
   auto r=InvokeHostDispatch(original,admitted,
       [&](const auto& source,auto& candidate) noexcept {
           return recorder.TryRecordHistoryLateRestorable(source,list,frame.generation,frame.nativeFrame,
               frame.evidence,frame.flags,frame.scaleX,frame.scaleY,frame.jitterX,frame.jitterY,
               restore,dependencies,frame.exactComputeRead,frame.typedHalf,frame.corrected,candidate,
               frame.privateRecovery,frame.extendedRender,frame.poolPrivate,frame.typedHalfMotion,frame.measureCost,frame.typedDepthView,frame.sdkRawMotion);
       },std::forward<Dispatch>(dispatch),
       [&]() noexcept{return restore.Replay(list,frame.generation);});
   // Sticky failure for this adapter session. Keep the real API result and
   // outstanding recorder references; never submit or repeat the game list.
   if(r.disposition!=DispatchDisposition::Bypass&&
      (r.status!=FFX_API_RETURN_OK||r.disposition==DispatchDisposition::RecordedRestoreFailed))
       faulted_=true;
   return r;
 }
};
}
