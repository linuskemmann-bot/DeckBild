#pragma once
// Owner-bound alpha bridge. Not a game hook. No inferred proof, no extra
// command-list submission, no retry of a provider call after recording.
// The actual renderer owner must serialize Dispatch/Close/Execute/Reset.
#include "runway-host-recorder.h"
namespace realism::runway {
enum class AlphaRoute { BypassDisabled, BypassUnproven, BypassBusy, BypassBudget,
 BypassUnsupported, BypassInitialization, BypassRecorder, Neural, Control };
struct AlphaFrame {
 const HostRestore* restore=nullptr;
 const std::vector<ComPtr<IUnknown>>* dependencies=nullptr;
 const std::vector<HostRestore::TableLifetime>* tableLifetimes=nullptr;
 const std::vector<HostRestore::BufferLifetime>* bufferLifetimes=nullptr;
 Evidence evidence{};
 UINT64 generation=0,frame=0;
 UINT flags=0;
 // Signed motion scale and raw-history jitter are derived in the recorder
 // from the exact current descriptor and retired owned history.
 // providerVerified must identify the actual pinned FSR 3.1.6 context,
 // not just an API name or the proxy's reported version.
 bool exactPlaneStates=false,serializedOwner=false,providerVerified=false,profileVerified=false;
 // Explicit owner declaration, not a permission derived from FFX metadata.
 // Exact per-plane states and descriptor lifetimes remain mandatory.
 bool ownerCombinedRead=false;
 // Probe and telemetry are supplied by the actual owner. No FPS estimate or
 // software-renderer result may be substituted for measured device cost.
 bool explicitProbe=false,loadTrusted=false;
 UINT64 loadFrame=0;
 double gpuPercent=0;
};
struct AlphaDecision {
 ffxReturnCode_t result=FFX_API_RETURN_NO_PROVIDER;
 AlphaRoute route=AlphaRoute::BypassDisabled;
 bool recorded=false,restored=false,fault=false;
};
// The only production alias has a 2 ms limit. The software renderer
// fixture can instantiate a deliberately larger compile-time limit,
// never a fabricated GPU cost receipt.
template<unsigned ModelBudgetUs=2000> class BasicAlphaSession {
 static_assert(ModelBudgetUs>0&&ModelBudgetUs<=10000000);
 HostRecorder recorder_;
 ComPtr<ID3D12Device> device_;
 ComPtr<ID3D12GraphicsCommandList> activeList_;
 ffxContext context_=nullptr;
 UINT64 generation_=0,lastRecorded_=0;
 bool optedIn_=false,probeUsed_=false,initAttempted_=false,fault_=false;
 static bool profile(const ffxDispatchDescUpscale& c)noexcept{
    const auto w=c.renderSize.width,h=c.renderSize.height,ow=c.upscaleSize.width,oh=c.upscaleSize.height;
    return (w==853&&h==533&&ow==1280&&oh==800)||
           (w==747&&h==720&&ow==1120&&oh==1080)||
           (w==1067&&h==600&&ow==1600&&oh==900);
 }
 bool budget(const AlphaFrame& f)const noexcept{
    if(f.explicitProbe&&!probeUsed_)return true;
    const auto cost=recorder_.LastCost();
    return probeUsed_&&cost.valid&&cost.frame==lastRecorded_&&cost.frame<f.frame&&f.frame-cost.frame<=120&&
      f.loadTrusted&&f.loadFrame==cost.frame&&std::isfinite(cost.Milliseconds())&&cost.Milliseconds()>0&&cost.Milliseconds()<=double(ModelBudgetUs)/1000.0&&
      std::isfinite(f.gpuPercent)&&f.gpuPercent>=0&&f.gpuPercent<=90.0;
 }
 bool supports(const ffxDispatchDescUpscale& c,const AlphaFrame& f)const noexcept{
    if(!profile(c)||f.flags!=41||c.header.pNext||c.flags!=0||
       c.exposure.resource||c.reactive.resource||c.transparencyAndComposition.resource||
       !std::isfinite(c.viewSpaceToMetersFactor)||c.viewSpaceToMetersFactor<0)return false;
    auto* out=static_cast<ID3D12Resource*>(c.output.resource);
    auto* motion=static_cast<ID3D12Resource*>(c.motionVectors.resource);
    if(!Device(device_.Get(),out)||!Device(device_.Get(),motion))return false;
    if(!ModelReadState(c.color.state,f.ownerCombinedRead)||!ModelReadState(c.depth.state,f.ownerCombinedRead)||
       !ModelReadState(c.motionVectors.state,f.ownerCombinedRead)||
       (c.output.state!=FFX_API_RESOURCE_STATE_UNORDERED_ACCESS&&
        !(f.ownerCombinedRead&&c.output.state==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)))return false;
    auto d=out->GetDesc(),m=motion->GetDesc();
    return d.Format==DXGI_FORMAT_R16G16B16A16_FLOAT&&UINT(m.Flags)==37;
 }
public:
 BasicAlphaSession(ID3D12Device* d,ffxContext context)noexcept:device_(d),context_(context){}
 BasicAlphaSession(const BasicAlphaSession&)=delete;BasicAlphaSession& operator=(const BasicAlphaSession&)=delete;
 void Enable(bool value)noexcept{optedIn_=value;}
 bool Faulted()const noexcept{return fault_;}
 bool InitializationAttempted()const noexcept{return initAttempted_;}
 bool Busy()const noexcept{return recorder_.Busy();}
 bool Retire()noexcept{
    if(!recorder_.Retire())return false;
    activeList_.Reset();generation_=0;return true;
 }
 bool Close(ID3D12GraphicsCommandList* l,HRESULT hr)noexcept{
    if(!activeList_||!Same(activeList_.Get(),l))return false;
    if(recorder_.LateClosed(l,generation_,hr))return true;
    fault_=true;return false;
 }
 bool AfterExecute(ID3D12CommandQueue* q,UINT count,ID3D12CommandList* const* lists)noexcept{
    if(!activeList_)return false;
    if(!lists||!count||count>256){fault_=true;return false;}
    bool found=false;for(UINT i=0;i<count;i++)if(Same(activeList_.Get(),lists[i]))found=true;
    if(!found)return false;
    if(recorder_.LateExecuted(q,count,lists,generation_))return true;
    fault_=true;return false;
 }
 bool Reset(ID3D12GraphicsCommandList* l,HRESULT hr)noexcept{
    if(!activeList_||!Same(activeList_.Get(),l))return false;
    if(recorder_.LateReset(l,generation_,hr))return true;
    fault_=true;return false;
 }
 ModelCostReceipt LastCost()const noexcept{return recorder_.LastCost();}
 UINT64 ReusedScratch()const noexcept{return recorder_.ReusedScratch();}
 UINT64 ReusedHistory()const noexcept{return recorder_.ReusedHistory();}
 bool HistoryReady(UINT64 frame)const noexcept{return recorder_.HistoryReady(frame);}
 // Production uses corrected=true. Control is for owner fixtures only.
 // BeforeProvider may insert a timestamp in an owner fixture; production
 // supplies a no-op. Exactly one original provider call on every path.
 template<class DispatchFn,class BeforeProvider>
 AlphaDecision Dispatch(ffxContext* context,const ffxDispatchDescHeader* desc,const AlphaFrame* f,
                        DispatchFn&& original,BeforeProvider&& beforeProvider,bool corrected=true)noexcept{
    AlphaDecision a{};
    auto bypass=[&](AlphaRoute r){a.route=r;beforeProvider();a.result=original(context,desc);return a;};
    if(!optedIn_||fault_)return bypass(AlphaRoute::BypassDisabled);
    if(!f||!context||!*context||*context!=context_||!desc||desc->type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE||
       !device_||!f->restore||!f->dependencies||!f->tableLifetimes||!f->bufferLifetimes||!f->serializedOwner||!f->providerVerified||!f->profileVerified||
       !f->exactPlaneStates||!f->evidence.preUI||!f->evidence.native||!f->evidence.encoding||
       !f->evidence.projection||!f->evidence.motion||!f->evidence.states||!f->evidence.ownership||
       !f->evidence.externalFGOff)return bypass(AlphaRoute::BypassUnproven);
    auto& c=*reinterpret_cast<const ffxDispatchDescUpscale*>(desc);
    auto* l=static_cast<ID3D12GraphicsCommandList*>(c.commandList);
    if(!l||!f->restore->VerifyAlphaLifetime(l,f->generation,*f->tableLifetimes,*f->bufferLifetimes,*f->dependencies))return bypass(AlphaRoute::BypassUnproven);
    if(Busy())Retire();
    if(Busy())return bypass(AlphaRoute::BypassBusy);
    if(!supports(c,*f))return bypass(AlphaRoute::BypassUnsupported);
    if(!budget(*f))return bypass(AlphaRoute::BypassBudget);
    if(!initAttempted_){initAttempted_=true;if(!recorder_.Init(device_.Get()))return bypass(AlphaRoute::BypassInitialization);}
    if(!recorder_.Ready())return bypass(AlphaRoute::BypassInitialization);
    // Pinned SDK 7539ae8b6568ad29ed78a753404351daf3b5cca7:
    // fsr3/internal/ffx_fsr3upscaler.cpp:961 sets viewSpaceToMetersFactor
    // to 1.0 when the supplied factor is not positive. Match that operational
    // convention ONLY for an explicitly verified FSR 3.1.6 context and
    // exactly zero. Negative/nonfinite values still fail closed.
    // This is not a measurement of the game's physical world units.
    auto modelInput=c;
    if(modelInput.viewSpaceToMetersFactor==0)modelInput.viewSpaceToMetersFactor=1.f;
    auto next=modelInput;
    if(!recorder_.TryRecordHistoryLateRestorable(modelInput,l,f->generation,f->frame,f->evidence,f->flags,
       0,0,0,0,*f->restore,*f->dependencies,true,true,corrected,next,true,true,true,true,true,true,true,f->ownerCombinedRead))
       return bypass(AlphaRoute::BypassRecorder);
    // Preserve the actual game's FSR descriptor, including its original zero.
    next.viewSpaceToMetersFactor=c.viewSpaceToMetersFactor;
    activeList_=l;generation_=f->generation;
    probeUsed_=true;lastRecorded_=f->frame;
    a.route=corrected?AlphaRoute::Neural:AlphaRoute::Control;a.recorded=true;
    beforeProvider();
    a.result=original(context,&next.header);
    a.restored=f->restore->Replay(l,f->generation);
    // Recording already occurred. Never claim rollback or dispatch original a
    // second time on provider failure. Preserve actual return and latch fault.
    if(a.result!=FFX_API_RETURN_OK||!a.restored){fault_=true;a.fault=true;}
    return a;
 }
};
using AlphaSession=BasicAlphaSession<2000>;
}
