#pragma once
// Stock DXGI presentation-only output. Shared by host and owned DXGI fixture.
// Caller serializes all operations through the original Present/resize calls.
#include "presentation-queue.h"
#include <dxgi1_4.h>
#include <windows.h>
namespace realism {
class NativeOutput {
    IDXGISwapChain* colorOwner_=nullptr;
    IDXGISwapChain* owner_=nullptr;
    ID3D12CommandQueue* queue_=nullptr;
    bool sdr_=false,scrgb_=false,pq_=false,stopped_=false;
    std::unique_ptr<PresentationRing> output_;
    bool measureGpu_=false,axialCandidate_=false,dualCandidate_=false,requireTiming_=false;
    IDXGISwapChain* resizeOwner_=nullptr;
    bool outputFault_=false;
    UINT64 timingSerial_=0,timingBase_=0;
    double timingMs_=0;
    const char* reason_="not_attempted";
public:
    explicit NativeOutput(bool measureGpu=false,bool axialCandidate=false,bool dualCandidate=false,bool requireTiming=false):measureGpu_(measureGpu),axialCandidate_(axialCandidate),dualCandidate_(dualCandidate),requireTiming_(requireTiming){}
    bool LastGpuTime(UINT64& serial,double& ms)const noexcept {
        if(!timingSerial_)return false;serial=timingSerial_;ms=timingMs_;return true;
    }
    void Color(IDXGISwapChain* sc,DXGI_COLOR_SPACE_TYPE color,HRESULT hr) noexcept {
        if(!sc||FAILED(hr)||resizeOwner_)return;
        if(owner_&&owner_!=sc)return;
        const bool nextSDR=color==DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709;
        const bool nextScRGB=color==DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709;
        const bool nextPQ=color==DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020;
        // Never reinterpret a previously allocated controller after a color-space switch.
        if(owner_&&output_&&(nextSDR!=sdr_||nextScRGB!=scrgb_||nextPQ!=pq_))stopped_=true;
        colorOwner_=sc;sdr_=nextSDR;scrgb_=nextScRGB;pq_=nextPQ;
    }
    bool Retire() noexcept {
        if(!output_)return true;
        if(!output_->Retire())return false;
        UINT64 sample=0;double ms=0;
        if(output_->LastGpuTime(sample,ms)&&sample<=UINT64_MAX-timingBase_&&timingBase_+sample>timingSerial_){
            timingSerial_=timingBase_+sample;timingMs_=ms;
        }
        if(output_->Failed()){stopped_=true;outputFault_=true;resizeOwner_=nullptr;}
        if(stopped_)output_.reset();
        return true;
    }
    // Before changing buffer ownership: stop new writes, retire only our fence.
    // Wait is bounded and occurs ONLY on explicit lifecycle changes, not Present.
    bool Transition(IDXGISwapChain* sc,DWORD timeout=250) noexcept {
        if(resizeOwner_==sc)resizeOwner_=nullptr;
        if(colorOwner_==sc){sdr_=false;scrgb_=false;pq_=false;colorOwner_=nullptr;}
        if(!owner_||owner_!=sc)return true;
        stopped_=true;
        auto start=GetTickCount64();
        do {
            if(Retire())return true;
            if(GetTickCount64()-start>=timeout)return false;
            Sleep(1);
        }while(true);
    }
    // Only the dual-model session may be rearmed after a successful ordinary
    // resize. An old fault, queue change, timeout or unrelated chain never
    // becomes a new authorization. The encoding must be observed again.
    bool BeginResize(IDXGISwapChain* sc,bool sameQueue,DWORD timeout=250) noexcept {
        if(!dualCandidate_||!sameQueue||stopped_||!sc||
           (owner_&&owner_!=sc)||(!owner_&&colorOwner_&&colorOwner_!=sc))
            return Transition(sc,timeout);
        if(!Transition(sc,timeout))return false;
        if(output_)return false;
        if(outputFault_)return true; // allow original resize, not correction
        timingBase_=timingSerial_;resizeOwner_=sc;stopped_=true;return true;
    }
    void FinishResize(IDXGISwapChain* sc,HRESULT hr) noexcept {
        if(!sc||resizeOwner_!=sc)return;
        resizeOwner_=nullptr;
        if(SUCCEEDED(hr)&&!output_&&!outputFault_)stopped_=false;
        // Keep old owner/queue identities; do not allow a queue migration.
        // Transition cleared all previous encoding evidence.
    }
    bool Stopped()const noexcept{return stopped_;}
    const char* Reason() const noexcept {return reason_;}
    bool Pending() const noexcept {return output_&&output_->Pending();}
    bool HasOutputResources() const noexcept {return bool(output_);}
    // Explicit auto-color consent, never infer encoding from format or HDR toggle.
    PresentationResult PresentAuto(IDXGISwapChain* sc,ID3D12CommandQueue* queue,UINT flags,
        bool autoColorAuthorized,bool originalQueueVerified) noexcept {
        return Present(sc,queue,flags,autoColorAuthorized,originalQueueVerified,scrgb_,pq_);
    }
    PresentationResult Present(IDXGISwapChain* sc,ID3D12CommandQueue* queue,
        UINT flags,bool explicitlyAuthorized,bool originalQueueVerified,bool hdrScRGBAuthorized=false,bool hdrPQAuthorized=false) noexcept {
        Retire();
        reason_="authorization";
        if(!explicitlyAuthorized||!originalQueueVerified||!sc||!queue||(flags&~DXGI_PRESENT_ALLOW_TEARING))return PresentationResult::Bypass;
        reason_="output_stopped";if(stopped_)return PresentationResult::Bypass;
        reason_="color_not_observed";if(colorOwner_!=sc)return PresentationResult::Bypass;
        reason_="color_unsupported";
        if((hdrPQAuthorized&&hdrScRGBAuthorized)||(axialCandidate_&&(dualCandidate_||hdrScRGBAuthorized||hdrPQAuthorized))||
           (hdrPQAuthorized?!pq_:hdrScRGBAuthorized?!scrgb_:!sdr_))return PresentationResult::Bypass;
        reason_="owner_mismatch";
        if(owner_&&(owner_!=sc||queue_!=queue)){stopped_=true;return PresentationResult::Bypass;}
        reason_="swapchain_interface";
        ComPtr<IDXGISwapChain3> sc3;
        if(FAILED(sc->QueryInterface(IID_PPV_ARGS(&sc3))))return PresentationResult::Bypass;
        reason_="swapchain_description";
        DXGI_SWAP_CHAIN_DESC1 sd{};
        if(FAILED(sc3->GetDesc1(&sd))||sd.Format!=(hdrPQAuthorized?DXGI_FORMAT_R10G10B10A2_UNORM:hdrScRGBAuthorized?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R8G8B8A8_UNORM)||
           sd.SwapEffect!=DXGI_SWAP_EFFECT_FLIP_DISCARD||sd.BufferCount<2||sd.BufferCount>4||
           sd.Stereo||sd.SampleDesc.Count!=1||
           (sd.Flags&(DXGI_SWAP_CHAIN_FLAG_HW_PROTECTED|DXGI_SWAP_CHAIN_FLAG_RESTRICTED_CONTENT))||
           queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT)return PresentationResult::Bypass;
        reason_="backbuffer_unsupported";
        auto index=sc3->GetCurrentBackBufferIndex();
        if(index>=sd.BufferCount)return PresentationResult::Bypass;
        ComPtr<ID3D12Resource> bb;
        if(FAILED(sc3->GetBuffer(index,IID_PPV_ARGS(&bb)))||!ShadowRecord::Supported(bb->GetDesc()))
            return PresentationResult::Bypass;
        ComPtr<ID3D12Device> qdev,bdev;ComPtr<IUnknown> a,b;
        const bool sameDevice=SUCCEEDED(queue->GetDevice(IID_PPV_ARGS(&qdev)))&&
            SUCCEEDED(bb->GetDevice(IID_PPV_ARGS(&bdev)))&&SUCCEEDED(qdev.As(&a))&&
            SUCCEEDED(bdev.As(&b))&&a.Get()==b.Get();
        reason_="device_mismatch";
        if(!sameDevice)return PresentationResult::Bypass;
        reason_="model_unavailable";
        const auto model=dualCandidate_?SelectOutputModel(true,hdrPQAuthorized?OutputEncoding::PQ:hdrScRGBAuthorized?OutputEncoding::ScRGB:OutputEncoding::SDR,
            true,HasAxialModel(),HasDirectHdrModel()):OutputModel::Bypass;
        if(dualCandidate_&&model==OutputModel::Bypass)return PresentationResult::Bypass;
        try {
            if(!output_){
                output_=std::make_unique<PresentationRing>(queue,bb->GetDesc(),hdrScRGBAuthorized,hdrPQAuthorized,measureGpu_,axialCandidate_||model==OutputModel::AxialSDR,false,model==OutputModel::DirectHDR,false); // native: one slot only
                if(requireTiming_&&!output_->TimingAvailable()){reason_="timing_unavailable";output_.reset();stopped_=true;return PresentationResult::Bypass;}
                owner_=sc;queue_=queue;
            }
            // Native host has no FG hooks. The caller separately attests
            // that game and external FG are OFF, and accepts HUD color change.
            // Not a verified pre-UI scene or engine-level native-frame marker.
            PresentationPermit permit{};
            permit.enabled=explicitlyAuthorized;permit.outputAuthorized=explicitlyAuthorized;
            permit.presentStateVerified=true; // ordinary DXGI Present boundary
            permit.sdrCodeVerified=sdr_;permit.scrgbCodeVerified=scrgb_;permit.pqCodeVerified=pq_;permit.queueOrderVerified=originalQueueVerified&&sameDevice;
            permit.hudPolicyAccepted=explicitlyAuthorized;
            permit.nativeFrameOrderVerified=explicitlyAuthorized; // test contract, not engine proof
            permit.strength=1.f;
            auto r=output_->Submit(bb.Get(),permit);
            reason_=r==PresentationResult::Submitted?"submitted":r==PresentationResult::Busy?"gpu_busy":"submission_failed";
            if((r!=PresentationResult::Submitted&&r!=PresentationResult::Busy)||output_->Failed()){stopped_=true;outputFault_=true;}
            return r;
        }catch(...){reason_="allocation_failed";stopped_=true;outputFault_=true;return PresentationResult::Failed;}
    }
};
}
