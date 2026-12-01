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
// Accumulate completed, unique timestamp samples. A reporting window contains
// only observed correction work, never fabricated frame pacing or FPS.
struct GpuTimingStats {
    UINT64 lastSerial=0,count=0;
    double mean=0,minimum=0,maximum=0;
    bool Add(UINT64 serial,double ms) noexcept {
        if(!serial||serial<=lastSerial||!std::isfinite(ms)||ms<0)return false;
        lastSerial=serial;++count;
        if(count==1)minimum=maximum=ms;
        else {if(ms<minimum)minimum=ms;if(ms>maximum)maximum=ms;}
        mean+=(ms-mean)/double(count);
        return true;
    }
    void ClearWindow() noexcept {count=0;mean=minimum=maximum=0;}
};
class PresentationQueue {
    ComPtr<ID3D12Device> device_;
    ComPtr<ID3D12CommandQueue> queue_;
    ComPtr<ID3D12CommandAllocator> allocator_;
    ComPtr<ID3D12GraphicsCommandList> list_;
    ComPtr<ID3D12Fence> fence_;
    ComPtr<ID3D12Resource> retained_;
    ComPtr<ID3D12QueryHeap> timingQueries_;
    ComPtr<ID3D12Resource> timingReadback_;
    UINT64 timingFrequency_=0,timingSerial_=0;
    double timingMs_=0;
    std::unique_ptr<ShadowRecord> recorder_;
    D3D12_RESOURCE_DESC format_{};
    UINT64 serial_=0;
    bool pending_=false,signaled_=false,failed_=false,scrgb_=false,pq_=false;
    // Optional diagnostic: unsupported timestamps never disable rendering.
    void PrepareTiming() noexcept {
        if(FAILED(queue_->GetTimestampFrequency(&timingFrequency_))||!timingFrequency_)return;
        D3D12_QUERY_HEAP_DESC q{};q.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP;q.Count=2;
        if(FAILED(device_->CreateQueryHeap(&q,IID_PPV_ARGS(&timingQueries_))))return;
        D3D12_HEAP_PROPERTIES h{};h.Type=D3D12_HEAP_TYPE_READBACK;h.CreationNodeMask=h.VisibleNodeMask=1;
        D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=16;
        d.Height=1;d.DepthOrArraySize=1;d.MipLevels=1;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
        if(FAILED(device_->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&d,
           D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&timingReadback_))))timingQueries_.Reset();
    }
    void ReadTiming() noexcept {
        if(!timingReadback_||!timingQueries_||!timingFrequency_)return;
        void* data=nullptr;D3D12_RANGE read{0,16},none{0,0};
        if(FAILED(timingReadback_->Map(0,&read,&data)))return;
        UINT64 ticks[2]{};if(data)std::memcpy(ticks,data,sizeof(ticks));
        timingReadback_->Unmap(0,&none);
        if(data&&ticks[1]>=ticks[0]){
            const double ms=double(ticks[1]-ticks[0])*1000.0/double(timingFrequency_);
            if(std::isfinite(ms)){timingMs_=ms;timingSerial_=serial_;}
        }
    }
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
    PresentationQueue(ID3D12CommandQueue* queue,const D3D12_RESOURCE_DESC& format,bool scRGB=false,bool pq=false,bool measureGpu=false,bool axialCandidate=false,bool hdrFixture=false,bool hdrDirect=false):queue_(queue),format_(format),scrgb_(scRGB),pq_(pq){
        if(!queue||queue->GetDesc().Type!=D3D12_COMMAND_LIST_TYPE_DIRECT||
           (scrgb_&&pq_)||format.Format!=(pq_?DXGI_FORMAT_R10G10B10A2_UNORM:scrgb_?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R8G8B8A8_UNORM)||!ShadowRecord::Supported(format))
            throw std::invalid_argument("unsupported presentation queue");
        Check(queue_->GetDevice(IID_PPV_ARGS(&device_)));
        Check(device_->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator_)));
        Check(device_->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator_.Get(),nullptr,IID_PPV_ARGS(&list_)));
        Check(list_->Close());
        Check(device_->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence_)));
        recorder_=std::make_unique<ShadowRecord>(device_.Get(),format,true,scrgb_,pq_,axialCandidate,hdrFixture,hdrDirect);
        if(measureGpu)PrepareTiming();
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
        ReadTiming();
        if(!recorder_->RecycleAfterCompletion(fence_.Get(),serial_))failed_=true;
        pending_=false;retained_.Reset();return true;
    }
    bool Failed()const noexcept{return failed_;}
    bool Pending()const noexcept{return pending_;}
    bool TimingAvailable()const noexcept{return timingQueries_&&timingReadback_&&timingFrequency_;}
    bool LastGpuTime(UINT64& serial,double& ms)const noexcept{
        if(!timingSerial_)return false;serial=timingSerial_;ms=timingMs_;return true;
    }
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
            if(TimingAvailable())list_->EndQuery(timingQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0);
            if(!recorder_->Record(list_.Get(),source,true,!scrgb_&&!pq_,p.strength,scrgb_,pq_)){
                list_->Close();failed_=true;return PresentationResult::Failed;
            }
            auto* preview=recorder_->Preview();
            barrier(list_.Get(),preview,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
            barrier(list_.Get(),source,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
            list_->CopyResource(source,preview);
            barrier(list_.Get(),preview,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
            barrier(list_.Get(),source,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
            if(TimingAvailable()){
                list_->EndQuery(timingQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);
                list_->ResolveQueryData(timingQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,2,timingReadback_.Get(),0);
            }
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
