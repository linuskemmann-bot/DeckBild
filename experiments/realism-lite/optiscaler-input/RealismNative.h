#pragma once
// Experimental stock presentation observation only. No upscaler replacement,
// hardware spoofing or FG. The separate SDR output opt-in permits only
// the shared presentation color correction, never pre-UI scene changes.
// Mode is set once during DXGI-proxy startup and is never enabled in releases.
#include <windows.h>
#include <dxgi1_6.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <atomic>
#include <new>
#include <mutex>
#include <cstdio>
#include "realism-kernel/native-output.h"
#include "realism-kernel/startup-guard.h"
#include "realism-kernel/dxgi-observe-v1.h"
namespace RealismNative {
inline bool active=false;
inline bool nativeQueueChanged=false;
inline std::atomic<bool> observed{false},stopped{false};
inline bool Requested() noexcept {
    char flag[8]{},app[16]{};
    return GetEnvironmentVariableA("DECKBILD_REALISM_NATIVE_PROBE",flag,8)==1&&flag[0]=='1'&&
           GetEnvironmentVariableA("SteamAppId",app,16)==6&&
           lstrcmpA(app,"292030")==0;
}
inline bool Active() noexcept {return active;}
enum class Stage { Proxy, Observe, Effect };
// Exact executable basename; a Steam AppID alone also identifies launchers.
// Fail closed for truncated paths, unknown stages and launch-option mistakes.
inline Stage RequestedStage() noexcept {
    wchar_t exe[32768]{};
    const DWORD len=GetModuleFileNameW(nullptr,exe,32768);
    if(!len||len>=32768)return Stage::Proxy;
    const wchar_t* name=exe;
    for(DWORD j=0;j<len;j++)if(exe[j]==L'\\'||exe[j]==L'/')name=exe+j+1;
    if(lstrcmpiW(name,L"witcher3.exe")!=0)return Stage::Proxy;
    char stage[16]{};
    const DWORD size=GetEnvironmentVariableA("DECKBILD_REALISM_NATIVE_STAGE",stage,16);
    if(!size||size>=16)return Stage::Proxy;
    if(lstrcmpA(stage,"observe")==0)return Stage::Observe;
    if(lstrcmpA(stage,"effect")==0)return Stage::Effect;
    return Stage::Proxy;
}
inline Stage NativeStage() noexcept {static const Stage stage=RequestedStage();return stage;}
inline bool WrapRequested() noexcept {return Active()&&NativeStage()!=Stage::Proxy;}
// No visible changes for the original diagnostic-only mode.
inline bool ExactFlag(const char* name) noexcept {
    char f[8]{};
    return GetEnvironmentVariableA(name,f,8)==1&&f[0]=='1';
}
inline bool ManagedEvidenceRequested() noexcept {
    char app[16]{};wchar_t exe[32768]{};
    const DWORD len=GetModuleFileNameW(nullptr,exe,32768);
    if(!len||len>=32768||GetEnvironmentVariableA("SteamAppId",app,16)!=6||lstrcmpA(app,"292030"))return false;
    const wchar_t* name=exe;
    for(DWORD j=0;j<len;j++)if(exe[j]==L'\\'||exe[j]==L'/')name=exe+j+1;
    return lstrcmpiW(name,L"witcher3.exe")==0&&ExactFlag("DECKBILD_REALISM_INSPECT")&&
        ExactFlag("DECKBILD_REALISM_AUTO_MODEL")&&!ExactFlag("DECKBILD_REALISM_NATIVE_PROBE");
}
inline bool AxialRequested() noexcept {return ExactFlag("DECKBILD_REALISM_AXIAL_SDR");}
inline bool AxialAvailable() noexcept {
#ifdef REALISM_INCLUDE_AXIAL_CANDIDATE
    return true;
#else
    return false;
#endif
}
inline bool DualRequested() noexcept {return ExactFlag("DECKBILD_REALISM_AUTO_MODEL");}
inline bool DualAvailable() noexcept {return realism::HasAxialModel()&&realism::HasDirectHdrModel();}
inline bool AutoColorRequested() noexcept {
    return Active()&&ExactFlag("DECKBILD_REALISM_NATIVE_PREVIEW_AUTO_COLOR")&&
           !ExactFlag("DECKBILD_REALISM_NATIVE_PREVIEW_SDR");
}
inline bool OutputRequested() noexcept {
    if(!WrapRequested()||NativeStage()!=Stage::Effect)return false;
    // Mutually exclusive modes; ambiguous launch flags fail closed.
    if(DualRequested()&&(!DualAvailable()||AxialRequested()||!AutoColorRequested()||ExactFlag("DECKBILD_REALISM_PREVIEW_SDR")))return false;
    if(AxialRequested()&&(!AxialAvailable()||!ExactFlag("DECKBILD_REALISM_NATIVE_PREVIEW_SDR")||ExactFlag("DECKBILD_REALISM_NATIVE_PREVIEW_AUTO_COLOR")))return false;
    return Active()&&(ExactFlag("DECKBILD_REALISM_NATIVE_PREVIEW_SDR")!=
                     ExactFlag("DECKBILD_REALISM_NATIVE_PREVIEW_AUTO_COLOR"));
}
inline std::recursive_mutex& Gate(){static auto* lock=new std::recursive_mutex;return *lock;}
inline bool MeasureGpu() noexcept {static const bool enabled=ExactFlag("DECKBILD_REALISM_GPU_TIMING")||NativeStage()==Stage::Effect;return enabled;}
inline realism::NativeOutput& Output(){static auto* output=new realism::NativeOutput(MeasureGpu(),AxialRequested(),DualRequested(),true);return *output;}
inline realism::StartupGuard& Warmup(){static auto* state=new realism::StartupGuard;return *state;}
inline realism::MemoryGuard& Memory(){static auto* state=new realism::MemoryGuard;return *state;}
inline void AfterPresent(IDXGISwapChain* sc,IUnknown* queue,UINT flags,HRESULT hr) noexcept {
    if(!OutputRequested()||(flags&~DXGI_PRESENT_ALLOW_TEARING)!=0)return;
    Warmup().Presented(sc,queue,hr==S_OK,true);
    if(FAILED(hr)){Warmup().Stop();Output().Transition(sc,0);}
}
inline bool BeforeTransition(IDXGISwapChain* sc) noexcept {
    if(OutputRequested())Warmup().Reset(sc);
    return !OutputRequested()||Output().Transition(sc);
}
inline bool BeforeResize(IDXGISwapChain* sc,bool sameQueue) noexcept {
    if(OutputRequested())Warmup().Reset(sc);
    return !OutputRequested()||Output().BeginResize(sc,sameQueue&&!nativeQueueChanged);
}
inline void AfterResize(IDXGISwapChain* sc,HRESULT result) noexcept {
    if(OutputRequested())Output().FinishResize(sc,result);
}
// Bounded diagnostic heartbeat, independent of successful correction.
template<class Log>
void Reason(const char* reason,Log log) noexcept {
    static ULONGLONG last=0;
    static const char* previous=nullptr;
    auto now=GetTickCount64();
    if(previous==reason&&now-last<5000)return;
    if(last&&now-last<1000)return;
    previous=reason;last=now;
    char msg[128]{};
    snprintf(msg,sizeof(msg),"native_status reason=%s",reason);
    try{log(msg);}catch(...){}
}
template<class Log>
void Correct(IDXGISwapChain* sc,IUnknown* creationQueue,bool originalOwner,UINT flags,Log log) noexcept {
    if(!OutputRequested()){Reason("effect_not_authorized",log);return;}
    // Always drain earlier submissions, including on an ineligible present.
    // A changed queue or probe must not strand retained GPU resources.
    Output().Retire();
    // DXGI_PRESENT_TEST is a probe, not a rendered frame or effect failure.
    if(flags&DXGI_PRESENT_TEST)return;
    if(nativeQueueChanged){Warmup().Stop();Output().Transition(sc,0);Reason("queue_changed",log);return;}
    if(!originalOwner||!creationQueue){Warmup().Stop();Output().Transition(sc,0);Reason("owner_mismatch",log);return;}
    if((flags&~DXGI_PRESENT_ALLOW_TEARING)!=0){if(Output().HasOutputResources()){Warmup().Stop();Output().Transition(sc,0);}Reason("present_flags",log);return;}
    UINT64 completed=0;double correctionMs=0;
    if(Output().LastGpuTime(completed,correctionMs)){
        const bool wasStopped=Warmup().Stopped();Warmup().Sample(completed,correctionMs);
        if(!wasStopped&&Warmup().Stopped()){
            Output().Transition(sc,0);
            try{log("native_preview=stopped reason=gpu_budget");}catch(...){}
        }
    }
    if(Memory().Stopped()){Reason("low_memory",log);return;}
    auto now=GetTickCount64();
    Warmup().PresentClock(now);
    // Inspect an in-flight correction even during renewed warmup.
    if(!Warmup().Pending(Output().Pending(),now)){
        Output().Transition(sc,0);try{log("native_preview=stopped reason=gpu_budget");}catch(...){}return;
    }
    static ULONGLONG checked=0;static bool sampled=false;
    if(!sampled||now<checked||now-checked>=realism::StartupGuard::MemorySampleMs){
        MEMORYSTATUSEX m{};m.dwLength=sizeof(m);
        bool valid=GlobalMemoryStatusEx(&m)!=FALSE;
        sampled=true;checked=now;
        if(!Memory().Sample(valid,m.ullAvailPhys,m.ullTotalPhys)){
            Warmup().Stop();Output().Transition(sc,0);
            try{log("native_preview=stopped reason=low_memory");}catch(...){}
            return;
        }
    }
    if(!Warmup().Ready(sc,creationQueue)){Reason(Warmup().Stopped()?"guard_stopped":"warmup",log);return;}
    // Never queue a second correction while a previous one retains resources.
    if(Output().Pending()){Reason("gpu_busy",log);return;}
    Microsoft::WRL::ComPtr<ID3D12CommandQueue> queue;
    if(FAILED(creationQueue->QueryInterface(IID_PPV_ARGS(&queue)))){Reason("queue_interface",log);return;}
    static bool logged=false;
    const auto result=AutoColorRequested()?Output().PresentAuto(sc,queue.Get(),flags,true,originalOwner):
        Output().Present(sc,queue.Get(),flags,true,originalOwner);
    if(result!=realism::PresentationResult::Submitted)Reason(Output().Reason(),log);
    if(Output().Stopped()){Warmup().Stop();Output().Retire();}
    if(MeasureGpu()){
        static realism::GpuTimingStats stats;
        static ULONGLONG lastReport=0;
        UINT64 serial=0;double ms=0;
        if(Output().LastGpuTime(serial,ms)&&stats.Add(serial,ms)){
            const auto now=GetTickCount64();
            if(now-lastReport>=5000){
                char msg[256]{};
                snprintf(msg,sizeof(msg),"native_gpu_timing samples=%llu mean_ms=%.4f min_ms=%.4f max_ms=%.4f correction_only=1",
                    static_cast<unsigned long long>(stats.count),stats.mean,stats.minimum,stats.maximum);
                try{log(msg);}catch(...){}
                stats.ClearWindow();lastReport=now;
            }
        }
    }
    if(!logged&&(result==realism::PresentationResult::Submitted||result==realism::PresentationResult::Failed)){
        logged=true;
        try{log(result==realism::PresentationResult::Submitted?(DualRequested()?"native_preview=submitted model=confirmed_auto color_only=1":AxialRequested()?"native_preview=submitted model=axial_sdr color_only=1":"native_preview=submitted color_only=1"):"native_preview=stopped");}catch(...){}
    }
}
inline void StopObservation() noexcept {stopped=true;}
template<class Log>
void Observe(IDXGISwapChain* sc,IUnknown* creationQueue,UINT flags,Log log) noexcept {
    if(!WrapRequested()||stopped||observed||!sc||!creationQueue||(flags&DXGI_PRESENT_TEST))return;
    using Microsoft::WRL::ComPtr;
    ComPtr<ID3D12CommandQueue> queue;
    if(FAILED(creationQueue->QueryInterface(IID_PPV_ARGS(&queue)))||queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT)return;
    ComPtr<IDXGISwapChain3> sc3;
    if(FAILED(sc->QueryInterface(IID_PPV_ARGS(&sc3))))return;
    ComPtr<ID3D12Resource> buffer;
    if(FAILED(sc3->GetBuffer(sc3->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&buffer))))return;
    ComPtr<ID3D12Device> qdev,bdev;ComPtr<IUnknown> a,b;
    if(FAILED(queue->GetDevice(IID_PPV_ARGS(&qdev)))||FAILED(buffer->GetDevice(IID_PPV_ARGS(&bdev)))||
       FAILED(qdev.As(&a))||FAILED(bdev.As(&b))||a.Get()!=b.Get())return;
    auto d=buffer->GetDesc();
    if(d.Width<640||d.Height<360||d.Dimension!=D3D12_RESOURCE_DIMENSION_TEXTURE2D)return;
    if(observed.exchange(true))return;
    // The existing one-shot probe is one metadata sample, not a counted native
    // frame. Local IDs are valid only for this process-lifetime observation.
    const bool neutral=NativeStage()==Stage::Observe&&
        deckbild::neural::AcceptDxgiObservation({1,1,d.Width,d.Height,true,true,true});
    try{log(d.Width,d.Height,static_cast<UINT>(d.Format),neutral);}catch(...){}
}
}
