// SPDX-License-Identifier: GPL-3.0-or-later
// Independent scene and presentation observation routes in one OptiScaler host.
// No GPU dispatch, readback, resource retention or native-frame assertion.
#pragma once
#include "RealismInput.h"
#include "realism-kernel/pipeline-factory.h"
#include "realism-kernel/shadow-job.h"
#include "realism-kernel/presentation-queue.h"
#include "realism-kernel/startup-guard.h"
#include <mutex>
#include <cstdio>
#include <NVNGX_Parameter.h>
#include <d3d11.h>
#include <dxgi1_4.h>
#include <wrl/client.h>
namespace RealismHost {
using PreviewOutputController=realism::PresentationRing;
using Microsoft::WRL::ComPtr;
inline std::atomic<unsigned long long> lastPresent{0},lastScene{0},sceneCount{0};
inline bool Due(std::atomic<unsigned long long>& clock) noexcept {
    const auto now=GetTickCount64();auto old=clock.load(std::memory_order_relaxed);
    return now-old>=5000&&clock.compare_exchange_strong(old,now,std::memory_order_relaxed);
}
// Explicit one-shot diagnostic only. No queue work or persistent allocations.
inline std::atomic<bool> kernelAttempted{false};
template<class Log>
void CheckKernel(ID3D12Device* device,Log log) noexcept {
    char flag[8]={};
    if(!device||GetEnvironmentVariableA("DECKBILD_REALISM_KERNEL_CHECK",flag,8)!=1||flag[0]!='1')return;
    if(kernelAttempted.exchange(true))return;
    try {
        auto prepared=realism::CreateEmbeddedPipelines(device);
        log("kernel=initialized shaders=9 weights=375 status=diagnostic_only");
    } catch(...) {
        try{log("kernel=initialization_failed status=bypass");}catch(...){}
    }
}
// Experimental visible color-only preview. Explicit launch opt-in means
// SDR, external FG OFF, acceptance of possible HUD color changes. This is
// NOT a verified pre-UI scene or the complete Realism model.
inline bool AxialRequested() noexcept {
    char f[8]{};return GetEnvironmentVariableA("DECKBILD_REALISM_AXIAL_SDR",f,8)==1&&f[0]=='1';
}
inline bool DualRequested() noexcept {
    char f[8]{};return GetEnvironmentVariableA("DECKBILD_REALISM_AUTO_MODEL",f,8)==1&&f[0]=='1';
}
inline bool PreviewOptIn() noexcept {
    if(DualRequested()){
        char f[8]{},native[8]{};
        return realism::HasAxialModel()&&realism::HasDirectHdrModel()&&RealismInput::Enabled()&&!AxialRequested()&&
            GetEnvironmentVariableA("DECKBILD_REALISM_PREVIEW_SDR",f,8)==0&&
            GetEnvironmentVariableA("DECKBILD_REALISM_NATIVE_PROBE",native,8)==0;
    }
#ifndef REALISM_INCLUDE_AXIAL_CANDIDATE
    if(AxialRequested())return false;
#endif
    char f[8]={};
    return RealismInput::Enabled()&&GetEnvironmentVariableA("DECKBILD_REALISM_PREVIEW_SDR",f,8)==1&&f[0]=='1';
}
inline bool MeasureGpu() noexcept {
    static const bool enabled=[](){char f[8]{};return GetEnvironmentVariableA("DECKBILD_REALISM_GPU_TIMING",f,8)==1&&f[0]=='1';}();
    return enabled;
}
struct PreviewState {
    std::mutex lock;
    bool stopped=false;
    IDXGISwapChain* owner=nullptr;
    ID3D12CommandQueue* queue=nullptr;
    IDXGISwapChain* colorOwner=nullptr;
    IDXGISwapChain* resizeOwner=nullptr;
    realism::OutputEncoding encoding=realism::OutputEncoding::Unknown;
    unsigned submitted=0,busy=0;
    realism::StartupGuard guard;
    realism::MemoryGuard memory;
    ULONGLONG memoryChecked=0;
    bool memorySampled=false;
    realism::GpuTimingStats timing;
    ULONGLONG lastTimingReport=0,lastStatusReport=0;
    std::unique_ptr<PreviewOutputController> output;
};
inline PreviewState& Preview(){static auto* state=new PreviewState;return *state;}
inline void ConfirmColorSpace(IDXGISwapChain* sc,DXGI_COLOR_SPACE_TYPE color,HRESULT result) noexcept {
    if(!PreviewOptIn())return;
    auto& p=Preview();std::scoped_lock lock(p.lock);
    if(!sc||FAILED(result)||p.resizeOwner)return;
    if(p.owner&&p.owner!=sc)return;
    const auto next=color==DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709?realism::OutputEncoding::SDR:
        color==DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709?realism::OutputEncoding::ScRGB:
        color==DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020?realism::OutputEncoding::PQ:realism::OutputEncoding::Unknown;
    if(p.owner&&p.output&&next!=p.encoding)p.stopped=true;
    p.colorOwner=sc;p.encoding=next;
}
// Disable the experimental session BEFORE upstream resize or release starts.
// Any pending reference is kept until its private GPU fence completes.
// Never wait inside the presentation hook.
inline void StopPreview(IDXGISwapChain* sc) noexcept {
    if(!PreviewOptIn())return;
    auto& p=Preview();std::scoped_lock lock(p.lock);
    if(p.resizeOwner==sc)p.resizeOwner=nullptr;
    if(p.colorOwner==sc){p.colorOwner=nullptr;p.encoding=realism::OutputEncoding::Unknown;}
    if(p.owner!=sc||!p.owner)return;
    p.stopped=true;p.guard.Stop();
    if(p.output&&p.output->Retire())p.output.reset();
}
inline void RetirePreviewLocked(PreviewState& p) noexcept {
    if(!p.output||!p.output->Retire())return;
    if(p.output->Failed()){p.resizeOwner=nullptr;p.stopped=true;}
    if(p.stopped)p.output.reset();
}
inline void BeginPreviewResize(IDXGISwapChain* sc,bool sameQueue) noexcept {
    if(!PreviewOptIn())return;
    if(!DualRequested()||!sameQueue){StopPreview(sc);return;}
    auto& p=Preview();std::scoped_lock lock(p.lock);
    if(!sc||(p.owner&&p.owner!=sc)||(!p.owner&&p.colorOwner&&p.colorOwner!=sc))return;
    p.colorOwner=nullptr;p.encoding=realism::OutputEncoding::Unknown;
    if(p.stopped)return;
    p.resizeOwner=sc;p.stopped=true;
    RetirePreviewLocked(p);
}
inline void FinishPreviewResize(IDXGISwapChain* sc,HRESULT result) noexcept {
    if(!PreviewOptIn())return;
    auto& p=Preview();std::scoped_lock lock(p.lock);
    if(!sc||p.resizeOwner!=sc)return;
    p.resizeOwner=nullptr;
    if(SUCCEEDED(result)&&!p.output&&!p.guard.Stopped()&&!p.memory.Stopped()){
        p.stopped=false;p.guard=realism::StartupGuard{};p.timing=realism::GpuTimingStats{};
        p.lastTimingReport=0;p.submitted=0;p.busy=0;
    }
    // Keep old owner/queue identities. Require fresh SetColorSpace1 evidence.
}
inline void RetirePreview() noexcept {
    if(!PreviewOptIn())return;
    auto& p=Preview();std::scoped_lock lock(p.lock);
    RetirePreviewLocked(p);
}
template<class Log>
void ManagedStatus(PreviewState& p,const char* reason,Log log) noexcept {
    const auto now=GetTickCount64();
    if(p.lastStatusReport&&now-p.lastStatusReport<5000)return;
    p.lastStatusReport=now;
    char msg[128]{};
    snprintf(msg,sizeof(msg),"managed_status reason=%s",reason);
    try{log(msg);}catch(...){}
}
template<class Log>
void PresentPreview(IDXGISwapChain* sc,ID3D12CommandQueue* queue,bool eligible,UINT flags,Log log) noexcept {
    if(!PreviewOptIn())return;
    auto& p=Preview();std::unique_lock<std::mutex> lock(p.lock,std::try_to_lock);
    if(!lock.owns_lock())return;
    RetirePreviewLocked(p);
    if(flags&DXGI_PRESENT_TEST)return;
    if(!eligible||!sc||!queue||(flags&~DXGI_PRESENT_ALLOW_TEARING)!=0){
        if(p.output){p.stopped=true;p.guard.Stop();RetirePreviewLocked(p);}
        return;
    }
    if(p.output){
        UINT64 serial=0;double ms=0;
        if(p.output->LastGpuTime(serial,ms))p.guard.Sample(serial,ms);
        if(p.guard.Stopped()){
            p.stopped=true;RetirePreviewLocked(p);
            try{log("managed_preview=stopped reason=gpu_budget");}catch(...){}return;
        }
    }
    if(p.stopped){ManagedStatus(p,"output_stopped",log);return;}
    if(p.encoding==realism::OutputEncoding::Unknown||p.colorOwner!=sc){ManagedStatus(p,"color_not_observed",log);return;}
    const auto now=GetTickCount64();
    p.guard.PresentClock(now);
    if(!p.guard.Pending(p.output&&p.output->Pending(),now)){
        p.stopped=true;RetirePreviewLocked(p);
        try{log("managed_preview=stopped reason=gpu_budget");}catch(...){}return;
    }
    if(!p.memorySampled||now<p.memoryChecked||now-p.memoryChecked>=realism::StartupGuard::MemorySampleMs){
        MEMORYSTATUSEX m{};m.dwLength=sizeof(m);
        const bool valid=GlobalMemoryStatusEx(&m)!=FALSE;
        p.memorySampled=true;p.memoryChecked=now;
        if(!p.memory.Sample(valid,m.ullAvailPhys,m.ullTotalPhys)){
            p.stopped=true;p.guard.Stop();RetirePreviewLocked(p);
            try{log("managed_preview=stopped reason=low_memory");}catch(...){}return;
        }
    }
    if(!p.guard.Ready(sc,queue)){ManagedStatus(p,"warmup",log);return;}
    if(p.output&&p.output->Pending()){ManagedStatus(p,"gpu_busy",log);return;}
    const bool scrgb=p.encoding==realism::OutputEncoding::ScRGB,pq=p.encoding==realism::OutputEncoding::PQ;
    if((scrgb||pq)&&!DualRequested())return;
    const DXGI_FORMAT expected=pq?DXGI_FORMAT_R10G10B10A2_UNORM:scrgb?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R8G8B8A8_UNORM;
    if(p.owner&&(p.owner!=sc||p.queue!=queue)){p.stopped=true;return;}
    ComPtr<IDXGISwapChain3> sc3;
    if(FAILED(sc->QueryInterface(IID_PPV_ARGS(&sc3))))return;
    DXGI_SWAP_CHAIN_DESC1 sd{};
    if(FAILED(sc3->GetDesc1(&sd))||sd.Format!=expected||sd.Stereo||sd.SampleDesc.Count!=1||
        sd.SwapEffect!=DXGI_SWAP_EFFECT_FLIP_DISCARD||sd.BufferCount<2||sd.BufferCount>4||
        (sd.Flags&(DXGI_SWAP_CHAIN_FLAG_HW_PROTECTED|DXGI_SWAP_CHAIN_FLAG_RESTRICTED_CONTENT))||
        queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT)return;
    ComPtr<ID3D12Resource> buffer;
    const auto index=sc3->GetCurrentBackBufferIndex();
    if(index>=sd.BufferCount||FAILED(sc3->GetBuffer(index,IID_PPV_ARGS(&buffer))))return;
    if(!realism::ShadowRecord::Supported(buffer->GetDesc())||buffer->GetDesc().Format!=expected)return;
    ComPtr<ID3D12Device> qdev,bdev;ComPtr<IUnknown> a,b;
    if(FAILED(queue->GetDevice(IID_PPV_ARGS(&qdev)))||FAILED(buffer->GetDevice(IID_PPV_ARGS(&bdev)))||
        FAILED(qdev.As(&a))||FAILED(bdev.As(&b))||a.Get()!=b.Get())return;
    const auto model=DualRequested()?realism::SelectOutputModel(true,p.encoding,true,realism::HasAxialModel(),realism::HasDirectHdrModel()):realism::OutputModel::Bypass;
    if(DualRequested()&&model==realism::OutputModel::Bypass)return;
    try{
        if(!p.output){
            p.output=std::make_unique<PreviewOutputController>(queue,buffer->GetDesc(),scrgb,pq,true,AxialRequested()||model==realism::OutputModel::AxialSDR,false,model==realism::OutputModel::DirectHDR,false);
            if(!p.output->TimingAvailable()){p.output.reset();p.stopped=true;p.guard.Stop();log("managed_preview=stopped reason=timing_unavailable");return;}
            p.owner=sc;p.queue=queue;
        }
        // DXGI requires PRESENT at this actual ordinary Present boundary.
        // Eligibility comes from original wrapped creation/queue, confirmed
        // SDR color space, no host FG, plus explicit test-profile consent
        // to color-only HUD changes and no external FG. No scene claims.
        realism::PresentationPermit permit{true,true,true,!scrgb&&!pq,true,true,true,1.f};
        permit.scrgbCodeVerified=scrgb;permit.pqCodeVerified=pq;
        auto result=p.output->Submit(buffer.Get(),permit);
        {
            UINT64 serial=0;double ms=0;
            if(p.output->LastGpuTime(serial,ms)&&p.timing.Add(serial,ms)){
                const auto now=GetTickCount64();
                if(now-p.lastTimingReport>=5000){
                    char msg[256]{};
                    snprintf(msg,sizeof(msg),"managed_gpu_timing samples=%llu mean_ms=%.4f min_ms=%.4f max_ms=%.4f correction_only=1",
                        static_cast<unsigned long long>(p.timing.count),p.timing.mean,p.timing.minimum,p.timing.maximum);
                    try{log(msg);}catch(...){}
                    p.timing.ClearWindow();p.lastTimingReport=now;
                }
            }
        }
        if(result==realism::PresentationResult::Submitted){
            ++p.submitted;
            if(p.submitted==1)log(model==realism::OutputModel::DirectHDR?(pq?"managed_preview=submitted model=direct_hdr PQ=1":"managed_preview=submitted model=direct_hdr scRGB=1"):(AxialRequested()||model==realism::OutputModel::AxialSDR)?"managed_preview=submitted model=axial_sdr color_only=1 strength=1 SDR=1":"managed_preview=submitted color_only=1 strength=1 SDR=1");
        }else if(result==realism::PresentationResult::Busy){
            ++p.busy;
            // A busy slot is a skipped correction, never a game failure.
        }else {p.stopped=true;log("managed_preview=stopped reason=unsupported_or_failed");}
        if(p.output->Failed()){p.stopped=true;p.guard.Stop();}
        if(p.stopped)RetirePreviewLocked(p);
    }catch(...){p.stopped=true;p.guard.Stop();RetirePreviewLocked(p);try{log("managed_preview=stopped reason=allocation_failed");}catch(...){}}
}
inline void AfterPreviewPresent(IDXGISwapChain* sc,ID3D12CommandQueue* queue,bool eligible,UINT flags,HRESULT hr) noexcept {
    if(!PreviewOptIn()||(flags&DXGI_PRESENT_TEST))return;
    auto& p=Preview();std::scoped_lock lock(p.lock);
    RetirePreviewLocked(p);
    if(p.stopped)return;
    if(FAILED(hr)&&p.owner==sc){p.guard.Stop();p.stopped=true;RetirePreviewLocked(p);return;}
    p.guard.Presented(sc,queue,hr==S_OK&&eligible,(flags&~DXGI_PRESENT_ALLOW_TEARING)==0);
}
// One explicitly authorized SDR diagnostic per process. No game output is
// replaced. No native-frame or HUD assertions are inferred from Present.
// Lifetime is deliberately process-bound; pending work is never destructed
// on a signal failure. This exceptional state disables further attempts.
struct ShadowState {
    std::mutex lock;
    bool attempted=false;
    IDXGISwapChain* owner=nullptr; // identity only; never dereferenced
    std::unique_ptr<realism::ShadowJob> job;
};
inline ShadowState& Shadow(){static auto* state=new ShadowState;return *state;}
inline bool ShadowOptIn() noexcept {
    char f[8]={};
    return RealismInput::Enabled()&&GetEnvironmentVariableA("DECKBILD_REALISM_SHADOW_SDR",f,8)==1&&f[0]=='1';
}
inline bool RetireShadow() noexcept {
    auto& s=Shadow();std::scoped_lock lock(s.lock);
    if(!s.job)return true;
    if(!s.job->Poll())return false;
    s.job.reset();s.owner=nullptr;return true;
}
template<class Log>
void TryShadow(IDXGISwapChain* sc,ID3D12CommandQueue* queue,ID3D12Resource* buffer,
               bool hdr,bool fgConfigured,bool fgActive,bool partial,UINT flags,Log log) noexcept {
    if(!ShadowOptIn()||PreviewOptIn()||!sc||!queue||!buffer||hdr||fgConfigured||fgActive||partial||flags!=0)return;
    auto d=buffer->GetDesc();
    // Explicit user SDR confirmation is required in addition to UNORM and
    // absence of declared HDR. This is diagnostic only, never scene eligibility.
    if(d.Format!=DXGI_FORMAT_R8G8B8A8_UNORM&&d.Format!=DXGI_FORMAT_B8G8R8A8_UNORM)return;
    if(!realism::ShadowRecord::Supported(d))return;
    auto& s=Shadow();std::unique_lock<std::mutex> lock(s.lock,std::try_to_lock);
    if(!lock.owns_lock()||s.attempted)return;
    s.attempted=true;s.owner=sc;
    try{
        s.job=std::make_unique<realism::ShadowJob>(queue,buffer);
        // DXGI requires the current backbuffer in PRESENT before ordinary
        // Present; original queue and source must have already been checked.
        if(!s.job->Submit(true,true)){s.job.reset();s.owner=nullptr;log("shadow=rejected");return;}
        log(s.job->Signaled()?"shadow=submitted output=unchanged":"shadow=signal_failed output=unchanged");
    }catch(...){
        if(s.job&&!s.job->Submitted()){s.job.reset();s.owner=nullptr;}
        try{log("shadow=failed output=unchanged");}catch(...){}
    }
}
template<class Log>
void PollShadow(Log log) noexcept {
    auto& s=Shadow();std::unique_lock<std::mutex> lock(s.lock,std::try_to_lock);
    if(!lock.owns_lock()||!s.job||!s.job->Poll())return;
    bool ok=s.job->CompletedNormally();s.job.reset();s.owner=nullptr;
    try{log(ok?"shadow=completed output=unchanged":"shadow=device_removed");}catch(...){}
}
template<class Params,class Log>
void ObserveScene(Params* parameters,Log log) noexcept {
    if(!RealismInput::Enabled()||!parameters)return;
    ++sceneCount;
    if(!Due(lastScene))return;
    ID3D12Resource* color=nullptr;ID3D12Resource* depth=nullptr;ID3D12Resource* motion=nullptr;
    auto get=[&](const char* name,ID3D12Resource** res){
        if(parameters->Get(name,res)!=NVSDK_NGX_Result_Success){
            *res=nullptr;
            parameters->Get(name,reinterpret_cast<void**>(res));
        }
    };
    get(NVSDK_NGX_Parameter_Color,&color);
    get(NVSDK_NGX_Parameter_Depth,&depth);
    get(NVSDK_NGX_Parameter_MotionVectors,&motion);
    auto c=RealismInput::Describe(color),d=RealismInput::Describe(depth),m=RealismInput::Describe(motion);
    char out[640]={};
    int n=snprintf(out,sizeof(out),
        "route=common_scene color=%ux%u dxgi=%u depth=%ux%u dxgi=%u motion=%ux%u dxgi=%u scene_calls=%llu semantics=unknown status=metadata_only",
        c.width,c.height,c.format,d.width,d.height,d.format,m.width,m.height,m.format,sceneCount.load());
    if(n>0&&n<static_cast<int>(sizeof(out)))try{log(out);}catch(...){}
}
template<class Log>
void ObservePresent(IDXGISwapChain* sc,ID3D12CommandQueue* queue,ID3D11Device* dx11,
                    bool hdrDeclared,bool fgConfigured,bool fgActive,bool partial,UINT flags,Log log) noexcept {
    if(!RealismInput::Enabled()||!sc||(flags&DXGI_PRESENT_TEST))return;
    if(ShadowOptIn())PollShadow(log);
    if(!Due(lastPresent))return;
    ComPtr<IDXGISwapChain3> sc3;
    if(FAILED(sc->QueryInterface(IID_PPV_ARGS(&sc3))))return;
    const UINT index=sc3->GetCurrentBackBufferIndex();
    UINT width=0,height=0,format=0,samples=0;
    bool sameDevice=false,directQueue=false;
    const char* api="unknown";
    if(queue){
        api="d3d12";
        ComPtr<ID3D12Resource> buffer;
        if(FAILED(sc->GetBuffer(index,IID_PPV_ARGS(&buffer))))return;
        auto t=RealismInput::Describe(buffer.Get());
        width=t.width;height=t.height;format=t.format;samples=t.samples;
        directQueue=queue->GetDesc().Type==D3D12_COMMAND_LIST_TYPE_DIRECT;
        ComPtr<ID3D12Device> qdev,bdev;ComPtr<IUnknown> a,b;
        sameDevice=SUCCEEDED(queue->GetDevice(IID_PPV_ARGS(&qdev)))&&
                   SUCCEEDED(buffer->GetDevice(IID_PPV_ARGS(&bdev)))&&
                   SUCCEEDED(qdev.As(&a))&&SUCCEEDED(bdev.As(&b))&&a.Get()==b.Get();
        if(sameDevice&&directQueue){
            CheckKernel(qdev.Get(),log);
            TryShadow(sc,queue,buffer.Get(),hdrDeclared,fgConfigured,fgActive,partial,flags,log);
        }
    }else if(dx11){
        api="d3d11";
        ComPtr<ID3D11Texture2D> buffer;
        if(FAILED(sc->GetBuffer(index,IID_PPV_ARGS(&buffer))))return;
        D3D11_TEXTURE2D_DESC d{};buffer->GetDesc(&d);
        width=d.Width;height=d.Height;format=static_cast<UINT>(d.Format);samples=d.SampleDesc.Count;
        ComPtr<ID3D11Device> dev;buffer->GetDevice(&dev);
        ComPtr<IUnknown> a,b;
        sameDevice=SUCCEEDED(dx11->QueryInterface(IID_PPV_ARGS(&a)))&&dev&&SUCCEEDED(dev.As(&b))&&a.Get()==b.Get();
    }else return;
    if(!width||!height||width>16384||height>16384)return;
    // No observed scene call proves neither native rendering nor absence of FG.
    char out[768]={};
    int n=snprintf(out,sizeof(out),
        "route=presentation api=%s buffer=%ux%u dxgi=%u samples=%u queue_direct=%u same_device=%u hdr_declared=%u fg_configured=%u fg_active=%u partial=%u scene_calls=%llu frame_kind=unknown pre_ui=unknown status=metadata_only",
        api,width,height,format,samples,unsigned(directQueue),unsigned(sameDevice),
        unsigned(hdrDeclared),unsigned(fgConfigured),unsigned(fgActive),unsigned(partial),sceneCount.load());
    if(n>0&&n<static_cast<int>(sizeof(out)))try{log(out);}catch(...){}
}
}
