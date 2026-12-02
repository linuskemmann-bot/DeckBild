// SPDX-License-Identifier: GPL-3.0-or-later
// Passive evidence from upstream's actual FSR, Close and ExecuteCommandLists.
// This never establishes future ownership, a native-frame ID, or GPU retirement.
#pragma once
#include <windows.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <mutex>
#include <cstdio>
namespace RealismSubmitObserve {
using Microsoft::WRL::ComPtr;
inline bool Enabled() noexcept {
    static const bool enabled=[](){
        char app[32]{},opt[8]{},submit[8]{};
        return GetEnvironmentVariableA("SteamAppId",app,32)==6&&
            app[0]=='2'&&app[1]=='9'&&app[2]=='2'&&app[3]=='0'&&app[4]=='3'&&app[5]=='0'&&
            GetEnvironmentVariableA("DECKBILD_REALISM_INSPECT",opt,8)==1&&opt[0]=='1'&&
            GetEnvironmentVariableA("DECKBILD_REALISM_SUBMIT_OBSERVE",submit,8)==1&&submit[0]=='1';
    }();
    return enabled;
}
inline ComPtr<IUnknown> Identity(IUnknown* p) noexcept {
    ComPtr<IUnknown> id;if(p)p->QueryInterface(IID_PPV_ARGS(&id));return id;
}
enum class Result {Ignored,Matched,Denied};
struct Receipt {Result result=Result::Ignored;UINT64 featureFrame=0;UINT batch=0;bool direct=false,sameDevice=false;};
class Observer {
    enum class Phase {Empty,Armed,Closed};
    std::mutex lock_;
    Phase phase_=Phase::Empty;
    // At most one list identity is retained. No textures, queue or device refs
    // survive an observation. Identity prevents recycled-pointer matches.
    ComPtr<IUnknown> list_;
    UINT64 frame_=0,armed_=0,last_=0;
    static constexpr UINT64 Timeout=1000,Interval=5000;
    void clear() noexcept {phase_=Phase::Empty;list_.Reset();frame_=armed_=0;}
    void expire(UINT64 now) noexcept {if(phase_!=Phase::Empty&&(now<armed_||now-armed_>Timeout))clear();}
public:
    bool Arm(ID3D12GraphicsCommandList* l,UINT64 featureFrame,UINT64 now) noexcept {
        if(!l||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT)return false;
        auto id=Identity(l);if(!id)return false;
        std::scoped_lock lock(lock_);expire(now);
        // Any second FSR invocation on an outstanding list is ambiguous.
        if(phase_!=Phase::Empty){clear();return false;}
        if(last_&&(now<last_||now-last_<Interval))return false;
        list_=id;frame_=featureFrame;armed_=now;last_=now;phase_=Phase::Armed;return true;
    }
    void Close(ID3D12GraphicsCommandList* l,HRESULT hr,UINT64 now) noexcept {
        std::scoped_lock lock(lock_);expire(now);
        if(phase_==Phase::Empty||Identity(l).Get()!=list_.Get())return;
        if(FAILED(hr)){clear();return;}
        // Upstream may chain its two existing Close detours around one call.
        // Do not infer reset/list-generation evidence from this observation.
        phase_=Phase::Closed;
    }
    Receipt Execute(ID3D12CommandQueue* q,UINT count,ID3D12CommandList* const* lists,UINT64 now) noexcept {
        std::scoped_lock lock(lock_);expire(now);
        if(phase_==Phase::Empty)return {};
        if(!q||!lists||count==0||count>256){clear();return {Result::Denied};}
        UINT matches=0;ID3D12CommandList* matched=nullptr;
        for(UINT i=0;i<count;i++)if(Identity(lists[i]).Get()==list_.Get()){++matches;matched=lists[i];}
        if(!matches)return {};
        Receipt out{Result::Denied,frame_,count,false,false};
        if(matches==1&&phase_==Phase::Closed){
            out.direct=q->GetDesc().Type==D3D12_COMMAND_LIST_TYPE_DIRECT;
            ComPtr<ID3D12Device> qd,ld;
            if(SUCCEEDED(q->GetDevice(IID_PPV_ARGS(&qd)))&&SUCCEEDED(matched->GetDevice(IID_PPV_ARGS(&ld)))){
                auto a=Identity(qd.Get()),b=Identity(ld.Get());
                out.sameDevice=a&&b&&a.Get()==b.Get()&&SUCCEEDED(qd->GetDeviceRemovedReason());
            }
            if(out.direct&&out.sameDevice)out.result=Result::Matched;
        }
        clear();return out;
    }
    void Invalidate() noexcept {std::scoped_lock lock(lock_);clear();}
};
inline Observer& State(){static auto* observer=new Observer;return *observer;}
inline void Arm(ID3D12GraphicsCommandList* list,UINT64 frame) noexcept {
    if(!Enabled())return;
    try{State().Arm(list,frame,GetTickCount64());}catch(...){}
}
inline void Closed(ID3D12GraphicsCommandList* list,HRESULT result) noexcept {
    if(!Enabled())return;
    try{State().Close(list,result,GetTickCount64());}catch(...){}
}
template<class Log>
void Executed(ID3D12CommandQueue* q,UINT count,ID3D12CommandList* const* lists,Log log) noexcept {
    if(!Enabled())return;
    try{
        auto r=State().Execute(q,count,lists,GetTickCount64());
        if(r.result==Result::Ignored)return;
        char line[512]{};
        auto n=snprintf(line,sizeof(line),
           "stage=actual_fsr_submission feature_frame=%llu batch_lists=%u list_matched=%u direct_queue=%u same_device=%u close_observed=%u future_queue_verified=0 generation_verified=0 fence_verified=0 native_id_verified=0 execution=0",
           static_cast<unsigned long long>(r.featureFrame),r.batch,unsigned(r.result==Result::Matched),unsigned(r.direct),unsigned(r.sameDevice),unsigned(r.result==Result::Matched));
        if(n>0&&n<static_cast<int>(sizeof(line)))log(line);
    }catch(...){}
}
inline void Invalidate() noexcept {if(Enabled())try{State().Invalidate();}catch(...){}}
}
