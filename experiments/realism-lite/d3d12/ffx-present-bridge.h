#pragma once
// Isolated SDK callback fixture. NOT registered by OptiScaler.
// A real provider must expose its exact post-execute completion fence,
// callback coverage and original UI composition implementation.
// The callback's frameID and isGeneratedFrame alone do not prove these.
#include <ffx_framegeneration.h>
#include "shadow-record.h"
#include <memory>
namespace realism {
struct FfxPresentEvidence {
    uint64_t epoch=0;
    unsigned expectedMask=0; // 1=rendered, 2=generated; never inferred from arrival
    bool callbackCoverageVerified=false,originalCompositionVerified=false,
         postExecuteFenceVerified=false,encodingVerified=false,hudAccepted=false;
};
class FfxPresentBridge {
    struct Slot {
        std::unique_ptr<ShadowRecord> recorder;
        ComPtr<ID3D12Resource> retained;
        ComPtr<ID3D12GraphicsCommandList> recordedList;
        uint64_t ticket=0;
        ComPtr<ID3D12Fence> fence;
        UINT64 value=0;
        bool pending=false,submitted=false;
    };
    ComPtr<ID3D12Device> device_;
    D3D12_RESOURCE_DESC format_{};
    OutputEncoding encoding_;
    Slot slots_[2];
    bool stopped_=false,seen_=false;
    uint64_t epoch_=0,frame_=0,nextTicket_=0,lastSubmit_=0;
    ComPtr<ID3D12Fence> completionFence_;
    OutputModel model_=OutputModel::Bypass;
    unsigned expected_=0,seenMask_=0;
    bool sameDevice(ID3D12DeviceChild* r)const noexcept{
        if(!r)return false;ComPtr<ID3D12Device> d;ComPtr<IUnknown>a,b;
        return SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&d)))&&SUCCEEDED(d.As(&a))&&SUCCEEDED(device_.As(&b))&&a.Get()==b.Get();
    }
    bool admit(const ffxCallbackDescFrameGenerationPresent& p,const FfxPresentEvidence& e){
        if(stopped_||!e.epoch||e.epoch!=epoch_||!(e.expectedMask&1)||e.expectedMask>3||
           !e.callbackCoverageVerified||!e.originalCompositionVerified||!e.postExecuteFenceVerified||
           !e.encodingVerified||!e.hudAccepted)return false;
        const unsigned bit=p.isGeneratedFrame?2:1;
        if(!(e.expectedMask&bit))return false;
        if(!seen_){seen_=true;frame_=p.frameID;expected_=e.expectedMask;seenMask_=0;}
        else if(p.frameID!=frame_){
            if(seenMask_!=expected_||frame_==UINT64_MAX||p.frameID!=frame_+1)return false;
            frame_=p.frameID;expected_=e.expectedMask;seenMask_=0;
        }
        if(e.expectedMask!=expected_||(seenMask_&bit))return false;
        seenMask_|=bit;return true;
    }
public:
    struct Result {ffxReturnCode_t originalResult=FFX_API_RETURN_ERROR_PARAMETER;int slot=-1;uint64_t ticket=0;};
    FfxPresentBridge(ID3D12Device* device,const D3D12_RESOURCE_DESC& format,OutputEncoding encoding,
        uint64_t epoch):device_(device),format_(format),encoding_(encoding),epoch_(epoch){
        if(!device||!epoch||encoding==OutputEncoding::Unknown||!ShadowRecord::Supported(format))
            throw std::invalid_argument("invalid FG presentation fixture");
        const auto expected=encoding==OutputEncoding::SDR?DXGI_FORMAT_R8G8B8A8_UNORM:
            encoding==OutputEncoding::ScRGB?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R10G10B10A2_UNORM;
        if(format.Format!=expected)throw std::invalid_argument("FG presentation encoding mismatch");
        model_=SelectOutputModel(true,encoding_,true,HasAxialModel(),HasDirectHdrModel());
        if(model_==OutputModel::Bypass)throw std::invalid_argument("FG candidate unavailable");
        // Both slots prepared outside the callback: no first-frame PSO or
        // texture allocations on the SDK presentation thread.
        for(auto& s:slots_){
            s.recorder=std::make_unique<ShadowRecord>(device_.Get(),format_,true,
                encoding_==OutputEncoding::ScRGB,encoding_==OutputEncoding::PQ,
                model_==OutputModel::AxialSDR,false,model_==OutputModel::DirectHDR);
        }
    }
    FfxPresentBridge(const FfxPresentBridge&)=delete;
    FfxPresentBridge& operator=(const FfxPresentBridge&)=delete;
    // Explicit owner lifetime contract: close only after all callback
    // submissions retire. Unexpected destruction cannot free GPU-live data.
    // Exceptional orphaning is process-bounded; never reuse an abandoned slot.
    ~FfxPresentBridge(){
        if(Retire())return;
        for(auto& s:slots_)if(s.pending){
            (void)s.recorder.release();(void)s.retained.Detach();
            (void)s.recordedList.Detach();(void)s.fence.Detach();
        }
    }
    bool Close() noexcept {stopped_=true;return Retire();}
    bool Stopped()const noexcept{return stopped_;}
    bool Retire() noexcept{
        bool idle=true;
        for(auto& s:slots_){
            if(!s.pending)continue;
            if(!s.submitted||!s.fence||!s.value){idle=false;continue;}
            if(FAILED(device_->GetDeviceRemovedReason())){stopped_=true;return false;}
            const auto done=s.fence->GetCompletedValue();
            if(done==UINT64_MAX||done<s.value){idle=false;continue;}
            if(!s.recorder->RecycleAfterCompletion(s.fence.Get(),s.value)){stopped_=true;return false;}
            s.pending=false;s.submitted=false;s.retained.Reset();s.recordedList.Reset();
        }
        return idle;
    }
    // The host calls this AFTER submitting the exact callback command list.
    // The fence must be the same device, monotonic, and ordered after all
    // callback commands; a provider lacking that evidence must never opt in.
    bool MarkSubmitted(const Result& result,ID3D12GraphicsCommandList* list,ID3D12Fence* fence,UINT64 value) noexcept{
        if(result.slot<0||result.slot>=2||!result.ticket||result.originalResult!=FFX_API_RETURN_OK||
            !sameDevice(fence)||!value||value==UINT64_MAX||value<=lastSubmit_||
            (completionFence_&&completionFence_.Get()!=fence))return false;
        auto& s=slots_[result.slot];
        if(!s.pending||s.submitted||s.ticket!=result.ticket||s.recordedList.Get()!=list||
           (s.fence&&s.fence.Get()!=fence)||value<=s.value)return false;
        completionFence_=fence;lastSubmit_=value;s.fence=fence;s.value=value;s.submitted=true;return true;
    }
    Result Invoke(ffxCallbackDescFrameGenerationPresent* params,FfxApiPresentCallbackFunc original,
        void* context,const FfxPresentEvidence& evidence) noexcept{
        if(!original)return {};
        // Preserve the exact existing callback, descriptor and extension chain.
        // Never replace a null/default compositor or synthesize UI composition.
        ffxCallbackDescFrameGenerationPresent before{};
        if(params)before=*params;
        Result result{};
        try{result.originalResult=original(params,context);}catch(...){stopped_=true;return result;}
        if(result.originalResult!=FFX_API_RETURN_OK||!params||stopped_)return result;
        Retire();
        if(stopped_)return result;
        // Calls must be serialized by the SDK owner, including submissions and retirement.
        const auto model=model_;
        auto* list=static_cast<ID3D12GraphicsCommandList*>(before.commandList);
        auto* output=static_cast<ID3D12Resource*>(before.outputSwapChainBuffer.resource);
        auto* input=static_cast<ID3D12Resource*>(before.currentBackBuffer.resource);
        if(model==OutputModel::Bypass||before.header.type!=FFX_API_CALLBACK_DESC_TYPE_FRAMEGENERATION_PRESENT||
           before.device!=device_.Get()||params->commandList!=before.commandList||
           params->outputSwapChainBuffer.resource!=before.outputSwapChainBuffer.resource||
           params->outputSwapChainBuffer.state!=before.outputSwapChainBuffer.state||
           before.outputSwapChainBuffer.state!=FFX_API_RESOURCE_STATE_PRESENT||
           !sameDevice(list)||!sameDevice(output)||!sameDevice(input)||output==input||
           before.currentUI.resource==output||list->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT){
            stopped_=true;return result;
        }
        const auto d=output->GetDesc();
        if(!ShadowRecord::Supported(d)||d.Format!=format_.Format||d.Width!=format_.Width||d.Height!=format_.Height||
           !admit(before,evidence)){stopped_=true;return result;}
        int slot=-1;unsigned free=0;for(int i=0;i<2;i++)if(!slots_[i].pending){if(slot<0)slot=i;++free;}
        // Before recording either member of a promised pair, require both slots.
        const bool firstOfPair=seenMask_==(before.isGeneratedFrame?2u:1u);
        if(slot<0||(firstOfPair&&expected_==3&&free<2)||nextTicket_>=UINT64_MAX-1){stopped_=true;return result;}
        auto& s=slots_[slot];
        try{
            const bool sc=encoding_==OutputEncoding::ScRGB,pq=encoding_==OutputEncoding::PQ;
            if(!s.recorder->RecordCopyback(list,output,true,!sc&&!pq,1.f,sc,pq)){stopped_=true;return result;}
            s.retained=output;s.recordedList=list;s.pending=true;s.ticket=++nextTicket_;
            // Keep the previous monotonic fence value, but do not mistake it
            // for the submission of this recording.
            s.submitted=false;
            result.slot=slot;result.ticket=s.ticket;
        }catch(...){stopped_=true;}
        return result;
    }
};
}
