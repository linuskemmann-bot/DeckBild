// SPDX-License-Identifier: GPL-3.0-or-later
// Independent scene and presentation observation routes in one OptiScaler host.
// No GPU dispatch, readback, resource retention or native-frame assertion.
#pragma once
#include "RealismInput.h"
#include "realism-kernel/pipeline-factory.h"
#include "realism-kernel/shadow-job.h"
#include "realism-kernel/presentation-queue.h"
#include <mutex>
#include <NVNGX_Parameter.h>
#include <d3d11.h>
#include <dxgi1_4.h>
#include <wrl/client.h>
namespace RealismHost {
// Compiled into the host, but no game-output activation until queue/resize,
// frame-generation order and UI policy are validated in the real host.
using PreviewOutputController=realism::PresentationQueue;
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
        log("kernel=initialized shaders=6 weights=375 status=diagnostic_only");
    } catch(...) {
        try{log("kernel=initialization_failed status=bypass");}catch(...){}
    }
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
    if(!ShadowOptIn()||!sc||!queue||!buffer||hdr||fgConfigured||fgActive||partial||flags!=0)return;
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
