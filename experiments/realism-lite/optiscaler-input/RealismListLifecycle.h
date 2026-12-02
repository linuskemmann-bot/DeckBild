// SPDX-License-Identifier: GPL-3.0-or-later
// Passive, bounded actual Reset -> FSR -> Close -> Execute -> Reset journal.
// This is evidence for an observed generation, not a future owner permit.
// No texture retention, fence, GPU command, or active renderer.
#pragma once
#include "RealismSubmitObserve.h"
#include <array>
#include <climits>
namespace RealismListLifecycle {
using RealismSubmitObserve::Identity;
using Microsoft::WRL::ComPtr;
enum class Kind {None,FirstSubmit,RepeatSubmit,ResetAfterSubmit,Rejected};
struct Receipt {Kind kind=Kind::None;UINT64 generation=0,frame=0;UINT submissions=0;};
class Journal {
    enum class Phase {Empty,Open,Armed,Closed,Submitted,Invalid};
    struct Entry {
        ComPtr<IUnknown> list,queue;
        UINT64 generation=0,frame=0,last=0;
        UINT submissions=0;
        Phase phase=Phase::Empty;
    };
    std::mutex mutex_;
    std::array<Entry,16> entries_{};
    UINT64 serial_=0,lastSample_=0;
    static constexpr UINT64 TTL=10000,Interval=5000;
    void expire(UINT64 now) noexcept {
        for(auto& e:entries_)if(e.phase!=Phase::Empty&&(now<e.last||now-e.last>TTL))e=Entry{};
    }
    Entry* find(IUnknown* id) noexcept {
        if(id)for(auto& e:entries_)if(e.list.Get()==id)return &e;
        return nullptr;
    }
    Receipt reject(Entry& e) noexcept {
        e.phase=Phase::Invalid;return {Kind::Rejected,e.generation,e.frame,e.submissions};
    }
public:
    Receipt Reset(ID3D12GraphicsCommandList* l,HRESULT hr,UINT64 now) noexcept {
        if(!l||l->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT)return {};
        auto id=Identity(l);if(!id)return {};
        std::scoped_lock lock(mutex_);expire(now);
        auto* e=find(id.Get());Receipt receipt{};
        if(FAILED(hr)){if(e)return reject(*e);return {};}
        if(e&&e->phase==Phase::Submitted)
            receipt={Kind::ResetAfterSubmit,e->generation,e->frame,e->submissions};
        else if(e&&(e->phase==Phase::Armed||e->phase==Phase::Closed))receipt=reject(*e);
        if(!e)for(auto& x:entries_)if(x.phase==Phase::Empty){e=&x;break;}
        if(!e||serial_==UINT64_MAX)return receipt;
        *e=Entry{};e->list=id;e->generation=++serial_;e->last=now;e->phase=Phase::Open;
        return receipt;
    }
    bool Arm(ID3D12GraphicsCommandList* l,UINT64 frame,UINT64 now) noexcept {
        auto id=Identity(l);if(!id)return false;
        std::scoped_lock lock(mutex_);expire(now);auto* e=find(id.Get());
        if(!e)return false;
        if(e->phase!=Phase::Open){reject(*e);return false;}
        if(lastSample_&&(now<lastSample_||now-lastSample_<Interval))return false;
        e->phase=Phase::Armed;e->frame=frame;e->last=now;lastSample_=now;return true;
    }
    void Close(ID3D12GraphicsCommandList* l,HRESULT hr,UINT64 now) noexcept {
        auto id=Identity(l);if(!id)return;
        std::scoped_lock lock(mutex_);expire(now);auto* e=find(id.Get());if(!e)return;
        if(FAILED(hr)){reject(*e);return;}
        if(e->phase==Phase::Armed){e->phase=Phase::Closed;e->last=now;}
        else if(e->phase==Phase::Open)e->phase=Phase::Invalid;
        // Chained existing Close detours can observe the same success twice.
        else if(e->phase!=Phase::Closed&&e->phase!=Phase::Invalid)reject(*e);
    }
    std::array<Receipt,16> Execute(ID3D12CommandQueue* q,UINT count,ID3D12CommandList* const* batch,UINT64 now) noexcept {
        std::array<Receipt,16> out{};
        std::scoped_lock lock(mutex_);expire(now);
        if(!q||!batch||!count||count>256){
            for(auto& e:entries_)if(e.phase==Phase::Armed||e.phase==Phase::Closed||e.phase==Phase::Submitted)reject(e);
            return out;
        }
        // Check canonical identities once per batch, no heap allocations.
        std::array<ComPtr<IUnknown>,256> ids{};
        for(UINT i=0;i<count;i++)ids[i]=Identity(batch[i]);
        auto qi=Identity(q);ComPtr<ID3D12Device> qd;
        bool direct=qi&&q->GetDesc().Type==D3D12_COMMAND_LIST_TYPE_DIRECT&&SUCCEEDED(q->GetDevice(IID_PPV_ARGS(&qd)))&&qd&&SUCCEEDED(qd->GetDeviceRemovedReason());
        auto qdi=Identity(qd.Get());
        for(size_t j=0;j<entries_.size();j++){
            auto& e=entries_[j];if(e.phase==Phase::Empty||e.phase==Phase::Invalid)continue;
            UINT matches=0,index=0;for(UINT i=0;i<count;i++)if(ids[i]&&ids[i].Get()==e.list.Get()){++matches;index=i;}
            if(!matches)continue;
            if(e.phase==Phase::Open){reject(e);continue;}
            ComPtr<ID3D12Device> ld;
            bool same=direct&&qdi&&SUCCEEDED(batch[index]->GetDevice(IID_PPV_ARGS(&ld)))&&Identity(ld.Get()).Get()==qdi.Get();
            if(matches!=1||(e.phase!=Phase::Closed&&e.phase!=Phase::Submitted)||!same||
               (e.queue&&e.queue.Get()!=qi.Get())||e.submissions==UINT_MAX){out[j]=reject(e);continue;}
            const bool repeat=e.phase==Phase::Submitted;e.queue=qi;e.phase=Phase::Submitted;e.last=now;++e.submissions;
            out[j]={repeat?Kind::RepeatSubmit:Kind::FirstSubmit,e.generation,e.frame,e.submissions};
        }
        return out;
    }
    void Invalidate() noexcept {std::scoped_lock lock(mutex_);for(auto& e:entries_)e=Entry{};}
};
inline Journal& State(){static auto* j=new Journal;return *j;}
template<class Log>void Report(const Receipt& r,Log log) noexcept {
    if(r.kind==Kind::None)return;
    const char* event=r.kind==Kind::FirstSubmit?"first_submit":r.kind==Kind::RepeatSubmit?"repeat_submit":r.kind==Kind::ResetAfterSubmit?"reset_after_submit":"rejected";
    char line[384]{};
    auto n=snprintf(line,sizeof(line),"stage=fsr_list_lifecycle event=%s generation=%llu feature_frame=%llu submissions=%u observed_only=1 future_queue_verified=0 fence_verified=0 native_id_verified=0 execution=0",event,static_cast<unsigned long long>(r.generation),static_cast<unsigned long long>(r.frame),r.submissions);
    if(n>0&&n<static_cast<int>(sizeof(line)))try{log(line);}catch(...){}
}
inline void Arm(ID3D12GraphicsCommandList* l,UINT64 frame) noexcept {
    if(RealismSubmitObserve::Enabled())try{State().Arm(l,frame,GetTickCount64());}catch(...){}
}
inline void Close(ID3D12GraphicsCommandList* l,HRESULT hr) noexcept {
    if(RealismSubmitObserve::Enabled())try{State().Close(l,hr,GetTickCount64());}catch(...){}
}
template<class Log>void Reset(ID3D12GraphicsCommandList* l,HRESULT hr,Log log) noexcept {
    if(RealismSubmitObserve::Enabled())try{Report(State().Reset(l,hr,GetTickCount64()),log);}catch(...){}
}
template<class Log>void Execute(ID3D12CommandQueue* q,UINT count,ID3D12CommandList* const* batch,Log log) noexcept {
    if(RealismSubmitObserve::Enabled())try{for(const auto& r:State().Execute(q,count,batch,GetTickCount64()))Report(r,log);}catch(...){}
}
inline void Invalidate() noexcept {if(RealismSubmitObserve::Enabled())try{State().Invalidate();}catch(...){}}
}
