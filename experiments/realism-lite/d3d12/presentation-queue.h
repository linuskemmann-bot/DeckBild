#pragma once
// Shared presentation-output controller. No hooks, CPU readback or waits.
// Only invoke on explicitly authorized, verified SDR or FP16 scRGB presentation buffers.
// The caller serializes resize/present/queue access and retains this controller
// until Retire() succeeds. It must not be used on pre-UI scene textures.
#include "shadow-record.h"
#include <memory>
#include <limits>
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
    UINT64 serial_=0,retiredSerial_=0;
    bool deviceLost_=false;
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
        // A retired submission without a valid sample must not silently
        // authorize unmeasured correction. Publish the exact completed serial.
        timingSerial_=serial_;timingMs_=std::numeric_limits<double>::quiet_NaN();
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
            deviceLost_=true;failed_=true;pending_=false;retained_.Reset();return true;
        }
        if(!signaled_)signaled_=SUCCEEDED(queue_->Signal(fence_.Get(),serial_));
        auto done=fence_->GetCompletedValue();
        if(done==UINT64_MAX){deviceLost_=true;return false;}
        if(!signaled_||done<serial_)return false;
        ReadTiming();
        if(!recorder_->RecycleAfterCompletion(fence_.Get(),serial_))failed_=true;
        retiredSerial_=serial_;pending_=false;retained_.Reset();return true;
    }
    // Scalar receipt for this live slot only; not a transferable GPU handle.
    // Read under the same serialized owner as Submit/Retire, after polling Retire.
    struct Receipt {
        const void* slot=nullptr;
        UINT64 submitted=0,retired=0,timing=0;
        double gpuMs=0;
        bool pending=false,signaled=false,retained=false,faulted=false,deviceLost=false;
    };
    Receipt Evidence()const noexcept{
        return {this,serial_,retiredSerial_,timingSerial_,timingMs_,pending_,signaled_,bool(retained_),failed_,deviceLost_};
    }
    bool Failed()const noexcept{return failed_;}
    bool Pending()const noexcept{return pending_;}
    bool Retains(ID3D12Resource* source)const noexcept{
        if(!pending_||!retained_||!source)return false;
        if(retained_.Get()==source)return true;
        ComPtr<IUnknown> a,b;
        return SUCCEEDED(retained_.As(&a))&&SUCCEEDED(source->QueryInterface(IID_PPV_ARGS(&b)))&&a.Get()==b.Get();
    }
    bool Accepts(const PresentationPermit& p)const noexcept{
        return p.enabled&&p.outputAuthorized&&p.presentStateVerified&&p.sdrCodeVerified==(!scrgb_&&!pq_)&&p.scrgbCodeVerified==scrgb_&&p.pqCodeVerified==pq_&&
            p.queueOrderVerified&&p.hudPolicyAccepted&&p.nativeFrameOrderVerified&&std::isfinite(p.strength)&&p.strength>0&&p.strength<=1;
    }
    bool TimingAvailable()const noexcept{return timingQueries_&&timingReadback_&&timingFrequency_;}
    bool LastGpuTime(UINT64& serial,double& ms)const noexcept{
        if(!timingSerial_)return false;serial=timingSerial_;ms=timingMs_;return true;
    }
    PresentationResult Submit(ID3D12Resource* source,const PresentationPermit& p) noexcept{
        bool ready=Retire();
        if(!Accepts(p))return PresentationResult::Bypass;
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
// Bounded pipeline for the new dual-model path only. Two independent lists,
// allocators, descriptors and textures on the SAME original direct queue.
// No wait, no new queue, no overwriting live GPU data. Existing stable profile
// keeps its original one-slot behavior. A sustained backlog still fails closed.
class PresentationRing {
    struct Slot {
        std::unique_ptr<PresentationQueue> output;
        UINT64 submission=0,localSample=0;
    };
    Slot slots_[2];
    unsigned count_=1,next_=0;
    UINT64 serial_=0,timingSerial_=0;
    double timingMs_=0;
    bool failed_=false;
public:
    static constexpr UINT64 ExtraBudgetBytes=48ull*1024*1024;
    static bool TwoSlotsAllowed(const D3D12_RESOURCE_DESC& d) noexcept {
        if(!ShadowRecord::Supported(d)||d.Width>1920||d.Height>1080)return false;
        const UINT64 pixels=d.Width*d.Height;
        const UINT64 bytesPerPixel=d.Format==DXGI_FORMAT_R16G16B16A16_FLOAT?8:4;
        // Conservative bound for one additional recorder's unpadded textures
        // plus heap/alignment/PSO reserve; not a measured VRAM allocation.
        const UINT64 lowPixels=((d.Width+3)/4)*((d.Height+3)/4);
        return 2*pixels*bytesPerPixel+16*lowPixels+8ull*1024*1024<=ExtraBudgetBytes;
    }
    PresentationRing(ID3D12CommandQueue* queue,const D3D12_RESOURCE_DESC& d,bool sc=false,bool pq=false,
        bool timing=false,bool axial=false,bool fixture=false,bool hdr=false,bool buffered=false){
        slots_[0].output=std::make_unique<PresentationQueue>(queue,d,sc,pq,timing,axial,fixture,hdr);
        // Half-resolution RGB has four times the low-grid texels of the
        // quarter-resolution route; keep it single-slot during qualification.
        if(buffered&&!ShadowRecord::RgbDetailSelected(d,axial)&&TwoSlotsAllowed(d)){
            // If additional allocation fails, retain the functional single slot.
            try{
                slots_[1].output=std::make_unique<PresentationQueue>(queue,d,sc,pq,timing,axial,fixture,hdr);
                count_=2;
            }catch(...){}
        }
    }
    PresentationRing(const PresentationRing&)=delete;
    PresentationRing& operator=(const PresentationRing&)=delete;
    unsigned SlotCount()const noexcept{return count_;}
    bool TimingAvailable()const noexcept{for(unsigned i=0;i<count_;i++)if(!slots_[i].output->TimingAvailable())return false;return true;}
    bool Retire() noexcept{
        bool idle=true;
        for(unsigned i=0;i<count_;i++){
            auto& s=slots_[i];
            if(!s.output->Retire())idle=false;
            if(s.output->Failed())failed_=true;
            UINT64 local=0;double ms=0;
            if(s.output->LastGpuTime(local,ms)&&local>s.localSample){
                s.localSample=local;
                if(s.submission>timingSerial_){timingSerial_=s.submission;timingMs_=ms;}
            }
        }
        return idle;
    }
    bool Failed()const noexcept{return failed_;}
    bool Pending()const noexcept{
        for(unsigned i=0;i<count_;i++)if(slots_[i].output->Pending())return true;return false;
    }
    bool LastGpuTime(UINT64& serial,double& ms)const noexcept{
        if(!timingSerial_)return false;serial=timingSerial_;ms=timingMs_;return true;
    }
    PresentationResult Submit(ID3D12Resource* source,const PresentationPermit& p) noexcept{
        Retire();
        if(!slots_[0].output->Accepts(p))return PresentationResult::Bypass;
        if(failed_)return PresentationResult::Failed;
        if(!source)return PresentationResult::Bypass;
        // An identical resource (even via another COM interface) must not
        // receive a second correction before the first copyback retires.
        for(unsigned i=0;i<count_;i++)if(slots_[i].output->Retains(source))return PresentationResult::Busy;
        if(serial_>=UINT64_MAX-1){failed_=true;return PresentationResult::Failed;}
        for(unsigned i=0;i<count_;i++){
            const unsigned index=(next_+i)%count_;auto& s=slots_[index];
            if(s.output->Pending())continue;
            const auto result=s.output->Submit(source,p);
            if(result==PresentationResult::Submitted){s.submission=++serial_;next_=(index+1)%count_;}
            if(s.output->Failed())failed_=true;
            return result;
        }
        // Keep the original permit semantics even when the ring is full.
        // If a fence completes between polling and this call, associate the
        // newly submitted frame with its own global serial.
        auto& s=slots_[next_];
        const auto result=s.output->Submit(source,p);
        if(result==PresentationResult::Submitted){
            // Submit internally retired an older local sample before reuse.
            UINT64 local=0;double ms=0;
            if(s.output->LastGpuTime(local,ms)&&local>s.localSample){
                s.localSample=local;if(s.submission>timingSerial_){timingSerial_=s.submission;timingMs_=ms;}
            }
            s.submission=++serial_;next_=(next_+1)%count_;
        }
        if(s.output->Failed())failed_=true;
        return result;
    }
};

}
