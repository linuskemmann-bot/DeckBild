#pragma once
// Shared presentation-output controller. No hooks, CPU readback or waits.
// Only invoke on explicitly authorized, verified SDR or FP16 scRGB presentation buffers.
// The caller serializes resize/present/queue access and retains this controller
// until Retire() succeeds. It must not be used on pre-UI scene textures.
#include "shadow-record.h"
#include <memory>
namespace realism {
enum class PresentationResult { Bypass, Busy, Submitted, Failed };
struct PresentationPermit {
    bool enabled=false, outputAuthorized=false, presentStateVerified=false,
         sdrCodeVerified=false, queueOrderVerified=false, hudPolicyAccepted=false,
         nativeFrameOrderVerified=false;
    float strength=0;
    bool scrgbCodeVerified=false,pqCodeVerified=false;
};
class PresentationQueue {
    ComPtr<ID3D12Device> device_;
    ComPtr<ID3D12CommandQueue> queue_;
    ComPtr<ID3D12CommandAllocator> allocator_;
    ComPtr<ID3D12GraphicsCommandList> list_;
    ComPtr<ID3D12Fence> fence_;
    ComPtr<ID3D12Resource> retained_;
    std::unique_ptr<ShadowRecord> recorder_;
    D3D12_RESOURCE_DESC format_{};
    UINT64 serial_=0;
    bool pending_=false,signaled_=false,failed_=false,scrgb_=false,pq_=false;
    static void barrier(ID3D12GraphicsCommandList* l,ID3D12Resource* r,D3D12_RESOURCE_STATES a,D3D12_RESOURCE_STATES b){
        D3D12_RESOURCE_BARRIER v{};v.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
        v.Transition.pResource=r;v.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
        v.Transition.StateBefore=a;v.Transition.StateAfter=b;l->ResourceBarrier(1,&v);
    }
    bool compatible(ID3D12Resource* r)const{
        if(!r)return false;auto d=r->GetDesc();
        if(!ShadowRecord::Supported(d)||d.Format!=format_.Format||d.Width!=format_.Width||d.Height!=format_.Height)return false;
        ComPtr<ID3D12Device> device;ComPtr<IUnknown> a,b;
        return SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&device)))&&SUCCEEDED(device.As(&a))&&
               SUCCEEDED(device_.As(&b))&&a.Get()==b.Get();
    }
public:
    PresentationQueue(ID3D12CommandQueue* queue,const D3D12_RESOURCE_DESC& format,bool scRGB=false,bool pq=false):queue_(queue),format_(format),scrgb_(scRGB),pq_(pq){
        if(!queue||queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||
           (scrgb_&&pq_)||format.Format!=(pq_?DXGI_FORMAT_R10G10B10A2_UNORM:scrgb_?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R8G8B8A8_UNORM)||!ShadowRecord::Supported(format))
            throw std::invalid_argument("unsupported presentation queue");
        Check(queue_->GetDevice(IID_PPV_ARGS(&device_)));
        Check(device_->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator_)));
        Check(device_->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator_.Get(),nullptr,IID_PPV_ARGS(&list_)));
        Check(list_->Close());
        Check(device_->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence_)));
        recorder_=std::make_unique<ShadowRecord>(device_.Get(),format,true,scrgb_,pq_);
    }
    PresentationQueue(const PresentationQueue&)=delete;PresentationQueue& operator=(const PresentationQueue&)=delete;
    // A signal error does not cancel already submitted commands. Keep all
    // resources, retry that private fence, and permanently disable new work.
    bool Retire() noexcept{
        if(!pending_)return true;
        if(FAILED(device_->GetDeviceRemovedReason())){
            failed_=true;pending_=false;retained_.Reset();return true;
        }
        if(!signaled_)signaled_=SUCCEEDED(queue_->Signal(fence_.Get(),serial_));
        auto done=fence_->GetCompletedValue();
        if(!signaled_||done==UINT64_MAX||done<serial_)return false;
        if(!recorder_->RecycleAfterCompletion(fence_.Get(),serial_))failed_=true;
        pending_=false;retained_.Reset();return true;
    }
    bool Failed()const noexcept{return failed_;}
    bool Pending()const noexcept{return pending_;}
    PresentationResult Submit(ID3D12Resource* source,const PresentationPermit& p) noexcept{
        bool ready=Retire();
        if(!p.enabled||!p.outputAuthorized||!p.presentStateVerified||p.sdrCodeVerified!=(!scrgb_&&!pq_)||p.scrgbCodeVerified!=scrgb_||p.pqCodeVerified!=pq_||
           !p.queueOrderVerified||!p.hudPolicyAccepted||!p.nativeFrameOrderVerified||
           !std::isfinite(p.strength)||p.strength<=0||p.strength>1)
            return PresentationResult::Bypass;
        if(failed_)return PresentationResult::Failed;
        if(!ready)return PresentationResult::Busy;
        if(!compatible(source))return PresentationResult::Bypass;
        if(serial_>=UINT64_MAX-1){failed_=true;return PresentationResult::Failed;}
        try{
            Check(allocator_->Reset());Check(list_->Reset(allocator_.Get(),nullptr));
            if(!recorder_->Record(list_.Get(),source,true,!scrgb_&&!pq_,p.strength,scrgb_,pq_)){
                list_->Close();failed_=true;return PresentationResult::Failed;
            }
            auto* preview=recorder_->Preview();
            barrier(list_.Get(),preview,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
            barrier(list_.Get(),source,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
            list_->CopyResource(source,preview);
            barrier(list_.Get(),preview,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            barrier(list_.Get(),source,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
            Check(list_->Close());
            retained_=source;pending_=true;++serial_;
            ID3D12CommandList* lists[]={list_.Get()};queue_->ExecuteCommandLists(1,lists);
            signaled_=SUCCEEDED(queue_->Signal(fence_.Get(),serial_));
            if(!signaled_)failed_=true;
            // Even when Signal fails, copyback may be queued. Report submitted,
            // retain all resources, never treat the frame as an exact bypass.
            return PresentationResult::Submitted;
        }catch(...){failed_=true;return PresentationResult::Failed;}
    }
};
}
