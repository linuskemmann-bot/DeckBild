#pragma once
// Source-level AMD SDK experiment, NOT a hook for an installed provider.
// Only the exact SDK2 default compositor and actual provider-owned queue/fence
// are eligible. The SDK owner must call Complete AFTER executing the list and
// signaling its composition fence. No additional GPU submissions or waits.
#include <ffx_framegeneration.h>
#include "shadow-record.h"
#include <mutex>
#include <memory>
#include <limits>
namespace realism {
class FfxProviderScene {
    struct Slot {
        std::unique_ptr<ShadowRecord> recorder;
        ComPtr<ID3D12Resource> corrected,source,ui,output;
        ComPtr<ID3D12GraphicsCommandList> list;
        UINT64 ticket=0,value=0;
        bool pending=false,submitted=false;
    };
    Slot slots_[2];
    std::mutex lock_;
    ComPtr<ID3D12Device> device_;
    ComPtr<ID3D12CommandQueue> queue_;
    ComPtr<ID3D12Fence> fence_;
    D3D12_RESOURCE_DESC format_{};
    OutputEncoding encoding_=OutputEncoding::Unknown;
    bool stopped_=false,group_=false,fenceEpochInvalid_=false;
    UINT64 lastIndex_=0,lastTicket_=0,base_=0;
    unsigned planMask_=0,seenMask_=0;
    FfxApiResource planned_[2]{};
    static bool ExactFlag(const char* name,const char* expected) noexcept {
        char v[32]{};auto n=GetEnvironmentVariableA(name,v,sizeof(v));
        return n&&n<sizeof(v)&&std::strcmp(v,expected)==0;
    }
    static bool Enabled() noexcept {
        return ExactFlag("DECKBILD_REALISM_FFX_SOURCE_EXPERIMENT","1")&&ExactFlag("SteamAppId","292030");
    }
    const bool enabled_=Enabled();
    static bool sameObject(IUnknown* a,IUnknown* b) noexcept {
        if(!a||!b)return false;
        if(a==b)return true;
        ComPtr<IUnknown>x,y;
        return SUCCEEDED(a->QueryInterface(IID_PPV_ARGS(&x)))&&SUCCEEDED(b->QueryInterface(IID_PPV_ARGS(&y)))&&x.Get()==y.Get();
    }
    bool sameDevice(ID3D12DeviceChild* r)const noexcept {
        ComPtr<ID3D12Device>d;return r&&SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&d)))&&sameObject(d.Get(),device_.Get());
    }
    static DXGI_FORMAT Format(OutputEncoding e) noexcept {
        return e==OutputEncoding::SDR?DXGI_FORMAT_R8G8B8A8_UNORM:e==OutputEncoding::ScRGB?DXGI_FORMAT_R16G16B16A16_FLOAT:
            e==OutputEncoding::PQ?DXGI_FORMAT_R10G10B10A2_UNORM:DXGI_FORMAT_UNKNOWN;
    }
    static UINT ApiFormat(OutputEncoding e) noexcept{
        return e==OutputEncoding::SDR?FFX_API_SURFACE_FORMAT_R8G8B8A8_UNORM:
            e==OutputEncoding::ScRGB?FFX_API_SURFACE_FORMAT_R16G16B16A16_FLOAT:
            FFX_API_SURFACE_FORMAT_R10G10B10A2_UNORM;
    }
    static bool Matches(const D3D12_RESOURCE_DESC& a,const D3D12_RESOURCE_DESC& b) noexcept {
        return ShadowRecord::Supported(a)&&a.Width==b.Width&&a.Height==b.Height&&a.Format==b.Format;
    }
    bool RetireLocked() noexcept {
        bool all=true;
        for(auto& s:slots_){
            if(!s.pending)continue;
            if(!s.submitted||!fence_||!s.value){all=false;continue;}
            if(FAILED(device_->GetDeviceRemovedReason())){stopped_=true;all=false;continue;}
            auto done=fence_->GetCompletedValue();
            if(done==UINT64_MAX||done<s.value){all=false;continue;}
            if(!s.recorder->RecycleAfterCompletion(fence_.Get(),s.value)){stopped_=true;all=false;continue;}
            s.pending=false;s.submitted=false;s.source.Reset();s.ui.Reset();s.output.Reset();s.list.Reset();
        }
        return all;
    }
    bool ValidScene(const FfxApiResource& r,bool generated)const noexcept {
        auto* p=static_cast<ID3D12Resource*>(r.resource);
        if(!sameDevice(p)||r.description.format!=ApiFormat(encoding_))return false;
        const auto d=p->GetDesc();
        return Matches(d,format_)&&
          r.state==(generated?FFX_API_RESOURCE_STATE_UNORDERED_ACCESS:FFX_API_RESOURCE_STATE_PRESENT)&&
          (!generated||(d.Flags&D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS));
    }
    bool Initialize(ID3D12Device* d,ID3D12CommandQueue* q,ID3D12Fence* f,const D3D12_RESOURCE_DESC& fmt) {
        if(!d||!q||!f||q->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||
           !ShadowRecord::Supported(fmt)||fmt.Format!=Format(encoding_)||fmt.Width>1920||fmt.Height>1080)return false;
        const auto model=SelectOutputModel(true,encoding_,true,HasAxialModel(),HasDirectHdrModel());
        if(model==OutputModel::Bypass)return false;
        const UINT64 pixelBytes=fmt.Format==DXGI_FORMAT_R16G16B16A16_FLOAT?8:4;
        const UINT64 low=((fmt.Width+3)/4)*((fmt.Height+3)/4);
        // Two independent scene-copy recorders, estimated allocation cap only.
        if(2*(3*fmt.Width*fmt.Height*pixelBytes+16*low+8ull*1024*1024)>128ull*1024*1024)return false;
        device_=d;queue_=q;fence_=f;format_=fmt;
        if(!sameDevice(q)||!sameDevice(f))return false;
        D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_DEFAULT;heap.CreationNodeMask=heap.VisibleNodeMask=1;
        auto copy=fmt;copy.Flags=D3D12_RESOURCE_FLAG_NONE;copy.Layout=D3D12_TEXTURE_LAYOUT_UNKNOWN;copy.Alignment=0;
        const bool sc=encoding_==OutputEncoding::ScRGB,pq=encoding_==OutputEncoding::PQ;
        for(auto& s:slots_){
            s.recorder=std::make_unique<ShadowRecord>(d,fmt,true,sc,pq,model==OutputModel::AxialSDR,false,model==OutputModel::DirectHDR);
            Check(d->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&copy,D3D12_RESOURCE_STATE_PRESENT,nullptr,IID_PPV_ARGS(&s.corrected)));
        }
        return true;
    }
    void StopLocked() noexcept {stopped_=true;RetireLocked();}
public:
    struct Result {ffxReturnCode_t originalResult=FFX_API_RETURN_ERROR_PARAMETER;UINT64 ticket=0;};
    FfxProviderScene()=default;
    FfxProviderScene(const FfxProviderScene&)=delete;
    FfxProviderScene& operator=(const FfxProviderScene&)=delete;
    ~FfxProviderScene(){
        // If a provider violates its drain/fence contract, intentionally keep
        // live allocations for process lifetime rather than free them early.
        if(RetireLocked())return;
        for(auto& s:slots_)if(s.pending){
            (void)s.recorder.release();(void)s.corrected.Detach();(void)s.source.Detach();
            (void)s.ui.Detach();(void)s.output.Detach();(void)s.list.Detach();
        }
        (void)fence_.Detach();(void)queue_.Detach();(void)device_.Detach();
    }
    void Color(DXGI_COLOR_SPACE_TYPE c,HRESULT hr) noexcept {
        if(!enabled_)return;
        std::scoped_lock l(lock_);
        if(FAILED(hr))return;
        const auto next=c==DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709?OutputEncoding::SDR:
            c==DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709?OutputEncoding::ScRGB:
            c==DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020?OutputEncoding::PQ:OutputEncoding::Unknown;
        if(device_&&next!=encoding_)StopLocked();
        encoding_=next;
    }
    void Stop() noexcept {if(!enabled_)return;std::scoped_lock l(lock_);StopLocked();}
    // Called after the provider's actual wait-for-presents and thread join,
    // before it resets counters/fences. This experiment never re-arms a used
    // session after a lifecycle change; the original provider still proceeds.
    bool DrainBeforeFenceReset() noexcept {
        if(!enabled_)return true;std::scoped_lock l(lock_);stopped_=true;
        if(RetireLocked()){
            for(auto& s:slots_){s.recorder.reset();s.corrected.Reset();}
            return true;
        }
        // Never allow reset fence values to be mistaken for old completion.
        fenceEpochInvalid_=true;
        for(auto& s:slots_)if(s.pending)s.submitted=false;
        return false;
    }
    Result Compose(ffxCallbackDescFrameGenerationPresent* p,FfxApiPresentCallbackFunc original,void* context,
                   ID3D12CommandQueue* q,ID3D12Fence* completion,UINT64 base,UINT64 index,
                   unsigned mask,const FfxApiResource& real,const FfxApiResource& generated,
                   bool eligible) noexcept {
        Result r{};
        if(!original)return r;
        // Never hold the experimental mutex across an arbitrary original
        // callback. The exact default compositor is selected by the source
        // overlay, but custom callbacks always execute unmodified.
        if(!enabled_){try{r.originalResult=original(p,context);}catch(...){}return r;}
        std::unique_lock<std::mutex> l(lock_);
        auto invoke=[&](ffxCallbackDescFrameGenerationPresent* v){
            if(l.owns_lock())l.unlock();
            try{r.originalResult=original(v,context);}catch(...){}
            return r;
        };
        if(stopped_)return invoke(p);
        if(!device_&&(encoding_==OutputEncoding::Unknown||!eligible))
            return invoke(p); // wait for positive evidence before arming
        try{
            RetireLocked();
            if(stopped_||!eligible||!p||encoding_==OutputEncoding::Unknown||
               p->header.type!=FFX_API_CALLBACK_DESC_TYPE_FRAMEGENERATION_PRESENT||
               !p->currentUI.resource||!p->outputSwapChainBuffer.resource||
               p->outputSwapChainBuffer.state!=FFX_API_RESOURCE_STATE_PRESENT||
               (mask!=1&&mask!=3)||base>UINT64_MAX-2||index<=base||
               index!=base+(p->isGeneratedFrame?1u:(mask==3?2u:1u))){
                StopLocked();return invoke(p);
            }
            auto* output=static_cast<ID3D12Resource*>(p->outputSwapChainBuffer.resource);
            auto* source=static_cast<ID3D12Resource*>(p->currentBackBuffer.resource);
            auto* ui=static_cast<ID3D12Resource*>(p->currentUI.resource);
            auto* list=static_cast<ID3D12GraphicsCommandList*>(p->commandList);
            auto* device=static_cast<ID3D12Device*>(p->device);
            if(!device_&&!Initialize(device,q,completion,output->GetDesc())){
                StopLocked();return invoke(p);
            }
            if(!sameObject(device,device_.Get())||!sameObject(q,queue_.Get())||!sameObject(completion,fence_.Get())||
               !sameDevice(output)||!sameDevice(ui)||!sameDevice(list)||list->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT||
               !Matches(output->GetDesc(),format_)||ui->GetDesc().Width!=format_.Width||ui->GetDesc().Height!=format_.Height||
               sameObject(source,output)||sameObject(source,ui)||sameObject(output,ui)||
               !ValidScene(real,false)||(mask==3&&(!ValidScene(generated,true)||sameObject(
                   static_cast<ID3D12Resource*>(real.resource),static_cast<ID3D12Resource*>(generated.resource))))){
                StopLocked();return invoke(p);
            }
            const auto& expected=p->isGeneratedFrame?generated:real;
            if(!sameObject(source,static_cast<ID3D12Resource*>(expected.resource))||
               p->currentBackBuffer.state!=expected.state||!ValidScene(p->currentBackBuffer,p->isGeneratedFrame)){
                StopLocked();return invoke(p);
            }
            const unsigned bit=p->isGeneratedFrame?2:1;
            if(!group_||base!=base_){
                if((group_&&(seenMask_!=planMask_||base!=lastIndex_))||index!=base+1){
                    StopLocked();return invoke(p);
                }
                unsigned free=0;for(auto& s:slots_)if(!s.pending)++free;
                if(free<(mask==3?2u:1u)){StopLocked();return invoke(p);}
                group_=true;base_=base;planMask_=mask;seenMask_=0;planned_[0]=real;planned_[1]=generated;
            }
            if(mask!=planMask_||(seenMask_&bit)||!(mask&bit)||
               !sameObject(static_cast<ID3D12Resource*>(real.resource),static_cast<ID3D12Resource*>(planned_[0].resource))||
               (mask==3&&!sameObject(static_cast<ID3D12Resource*>(generated.resource),static_cast<ID3D12Resource*>(planned_[1].resource)))||
               (lastIndex_&&index!=lastIndex_+1)||lastTicket_>=UINT64_MAX-1){
                StopLocked();return invoke(p);
            }
            Slot* slot=nullptr;
            for(auto& s:slots_){
                if(s.pending&&(sameObject(s.source.Get(),source)||sameObject(s.output.Get(),output))){
                    StopLocked();return invoke(p);
                }
                if(!s.pending&&!slot)slot=&s;
            }
            if(!slot){StopLocked();return invoke(p);}
            const bool sc=encoding_==OutputEncoding::ScRGB,pq=encoding_==OutputEncoding::PQ;
            const auto state=p->isGeneratedFrame?D3D12_RESOURCE_STATE_UNORDERED_ACCESS:D3D12_RESOURCE_STATE_PRESENT;
            if(!slot->recorder->RecordSceneCopy(list,source,slot->corrected.Get(),true,!sc&&!pq,1.f,sc,pq,state)){
                StopLocked();return invoke(p);
            }
            slot->pending=true;slot->submitted=false;slot->ticket=++lastTicket_;slot->value=index;
            slot->source=source;slot->ui=ui;slot->output=output;slot->list=list;
            seenMask_|=bit;lastIndex_=index;r.ticket=slot->ticket;
            auto forwarded=*p;
            forwarded.currentBackBuffer.resource=slot->corrected.Get();
            forwarded.currentBackBuffer.state=FFX_API_RESOURCE_STATE_PRESENT;
            // Exact default SDK compositor only reads the surface format,
            // resource pointer and state. No third-party callback receives
            // this substituted descriptor or an invented resource identity.
            auto completed=invoke(&forwarded);
            if(completed.originalResult!=FFX_API_RETURN_OK){std::scoped_lock relock(lock_);StopLocked();}
            return completed;
        }catch(...){
            StopLocked();
            if(r.ticket)return r; // commands may already be recorded, don't compose twice
            return invoke(p);
        }
    }
    // Must be called after actual SDK ExecuteCommandLists and successful Signal.
    // Even an original compositor error does not cancel recorded commands.
    bool Complete(UINT64 ticket,ID3D12Fence* fence,UINT64 index,HRESULT signal) noexcept {
        if(!ticket)return true;
        std::scoped_lock l(lock_);
        if(fenceEpochInvalid_)return false;
        for(auto& s:slots_)if(s.pending&&s.ticket==ticket){
            if(s.submitted||!sameObject(fence,fence_.Get())||index!=s.value||FAILED(signal)){
                StopLocked();return false;
            }
            s.submitted=true;return true;
        }
        StopLocked();return false;
    }
};
}
