#pragma once
// Experimental stock presentation observation only. No upscaler replacement,
// hardware spoofing, FG, shader dispatch, CPU readback or game pixel writes.
// Mode is set once during DXGI-proxy startup and is never enabled in releases.
#include <windows.h>
#include <dxgi1_6.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <atomic>
#include <new>
namespace RealismNative {
inline bool active=false;
inline std::atomic<bool> observed{false},stopped{false};
inline bool Requested() noexcept {
    char flag[8]{},app[16]{};
    return GetEnvironmentVariableA("DECKBILD_REALISM_NATIVE_PROBE",flag,8)==1&&flag[0]=='1'&&
           GetEnvironmentVariableA("SteamAppId",app,16)==6&&
           lstrcmpA(app,"292030")==0;
}
inline bool Active() noexcept {return active;}
inline void StopObservation() noexcept {stopped=true;}
template<class Log>
void Observe(IDXGISwapChain* sc,IUnknown* creationQueue,UINT flags,Log log) noexcept {
    if(!Active()||stopped||observed||!sc||!creationQueue||(flags&DXGI_PRESENT_TEST))return;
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
    try{log(d.Width,d.Height,static_cast<UINT>(d.Format));}catch(...){}
}
}
