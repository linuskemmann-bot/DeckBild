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
    bool measureGpu_=false,axialCandidate_=false,dualCandidate_=false;
    UINT64 timingSerial_=0;
    double timingMs_=0;
public:
    explicit NativeOutput(bool measureGpu=false,bool axialCandidate=false,bool dualCandidate=false):measureGpu_(measureGpu),axialCandidate_(axialCandidate),dualCandidate_(dualCandidate){}
    bool LastGpuTime(UINT64& serial,double& ms)const noexcept {
        if(!timingSerial_)return false;serial=timingSerial_;ms=timingMs_;return true;
    }
    void Color(IDXGISwapChain* sc,DXGI_COLOR_SPACE_TYPE color,HRESULT hr) noexcept {
        if(!sc||FAILED(hr))return;
        if(owner_&&owner_!=sc)return;
        const bool nextSDR=color==DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709;
        const bool nextScRGB=color==DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709;
        const bool nextPQ=color==DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020;
        // Never reinterpret a previously allocated controller after a color-space switch.
        if(owner_&&(nextSDR!=sdr_||nextScRGB!=scrgb_||nextPQ!=pq_))stopped_=true;
        colorOwner_=sc;sdr_=nextSDR;scrgb_=nextScRGB;pq_=nextPQ;
    }
    bool Retire() noexcept {
        if(!output_)return true;
        if(!output_->Retire())return false;
        output_->LastGpuTime(timingSerial_,timingMs_);
        if(stopped_)output_.reset();
        return true;
    }
    // Before changing buffer ownership: stop new writes, retire only our fence.
    // Wait is bounded and occurs ONLY on explicit lifecycle changes, not Present.
    bool Transition(IDXGISwapChain* sc,DWORD timeout=250) noexcept {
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
    bool Stopped()const noexcept{return stopped_;}
    // Explicit auto-color consent, never infer encoding from format or HDR toggle.
    PresentationResult PresentAuto(IDXGISwapChain* sc,ID3D12CommandQueue* queue,UINT flags,
        bool autoColorAuthorized,bool originalQueueVerified) noexcept {
        return Present(sc,queue,flags,autoColorAuthorized,originalQueueVerified,scrgb_,pq_);
    }
    PresentationResult Present(IDXGISwapChain* sc,ID3D12CommandQueue* queue,
        UINT flags,bool explicitlyAuthorized,bool originalQueueVerified,bool hdrScRGBAuthorized=false,bool hdrPQAuthorized=false) noexcept {
        Retire();
        if(!explicitlyAuthorized||!originalQueueVerified||stopped_||!sc||!queue||
           (flags&~DXGI_PRESENT_ALLOW_TEARING)||colorOwner_!=sc||
           (hdrScRGBAuthorized&&hdrPQAuthorized)||(axialCandidate_&&(dualCandidate_||hdrScRGBAuthorized||hdrPQAuthorized))||
           (hdrPQAuthorized?!pq_:hdrScRGBAuthorized?!scrgb_:!sdr_))
            return PresentationResult::Bypass;
        if(owner_&&(owner_!=sc||queue_!=queue)){stopped_=true;return PresentationResult::Bypass;}
        ComPtr<IDXGISwapChain3> sc3;
        if(FAILED(sc->QueryInterface(IID_PPV_ARGS(&sc3))))return PresentationResult::Bypass;
        DXGI_SWAP_CHAIN_DESC1 sd{};
        if(FAILED(sc3->GetDesc1(&sd))||sd.Format!=(hdrPQAuthorized?DXGI_FORMAT_R10G10B10A2_UNORM:hdrScRGBAuthorized?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R8G8B8A8_UNORM)||
           sd.SwapEffect!=DXGI_SWAP_EFFECT_FLIP_DISCARD||sd.BufferCount<2||sd.BufferCount>4||
           sd.Stereo||sd.SampleDesc.Count!=1||
           (sd.Flags&(DXGI_SWAP_CHAIN_FLAG_HW_PROTECTED|DXGI_SWAP_CHAIN_FLAG_RESTRICTED_CONTENT))||
           queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT)return PresentationResult::Bypass;
        auto index=sc3->GetCurrentBackBufferIndex();
        if(index>=sd.BufferCount)return PresentationResult::Bypass;
        ComPtr<ID3D12Resource> bb;
        if(FAILED(sc3->GetBuffer(index,IID_PPV_ARGS(&bb)))||!ShadowRecord::Supported(bb->GetDesc()))
            return PresentationResult::Bypass;
        ComPtr<ID3D12Device> qdev,bdev;ComPtr<IUnknown> a,b;
        const bool sameDevice=SUCCEEDED(queue->GetDevice(IID_PPV_ARGS(&qdev)))&&
            SUCCEEDED(bb->GetDevice(IID_PPV_ARGS(&bdev)))&&SUCCEEDED(qdev.As(&a))&&
            SUCCEEDED(bdev.As(&b))&&a.Get()==b.Get();
        if(!sameDevice)return PresentationResult::Bypass;
        const auto model=dualCandidate_?SelectOutputModel(true,hdrPQAuthorized?OutputEncoding::PQ:hdrScRGBAuthorized?OutputEncoding::ScRGB:OutputEncoding::SDR,
            true,HasAxialModel(),HasDirectHdrModel()):OutputModel::Bypass;
        if(dualCandidate_&&model==OutputModel::Bypass)return PresentationResult::Bypass;
        try {
            if(!output_){
                output_=std::make_unique<PresentationRing>(queue,bb->GetDesc(),hdrScRGBAuthorized,hdrPQAuthorized,measureGpu_,axialCandidate_||model==OutputModel::AxialSDR,false,model==OutputModel::DirectHDR,dualCandidate_);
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
            if(r!=PresentationResult::Submitted||output_->Failed())stopped_=true;
            return r;
        }catch(...){stopped_=true;return PresentationResult::Failed;}
    }
};
}
