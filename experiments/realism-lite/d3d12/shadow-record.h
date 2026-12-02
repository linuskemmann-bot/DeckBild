#pragma once
// Diagnostic compute only: copy from a verified PRESENT-state texture to an
// owned texture, then run area + inference. Never write the original or expose
// the result as a scene correction. No geometry/HUD/native-frame claims.
// The host must own the queue ordering and keep the source alive until its
// submission fence completes. No CPU readback or per-frame waits here.
#include "pipeline-factory.h"
namespace realism {
class ShadowRecord {
    ComPtr<ID3D12Device> device_;
    Pipelines p_;
    ComPtr<ID3D12Resource> staging_,low_,raw_,preview_;
    ComPtr<ID3D12DescriptorHeap> heap_;
    D3D12_RESOURCE_DESC sourceDesc_{};
    UINT lw_=0,lh_=0,step_=0;
    bool recorded_=false, first_=true, scrgb_=false,pq_=false,rgbDetail_=false;
    UINT64 retiredValue_=0;
    ComPtr<ID3D12Fence> retirementFence_;
    ComPtr<ID3D12Resource> texture(D3D12_RESOURCE_DESC d,D3D12_RESOURCE_STATES state){
        D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_DEFAULT;heap.CreationNodeMask=heap.VisibleNodeMask=1;
        ComPtr<ID3D12Resource> r;Check(device_->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,state,nullptr,IID_PPV_ARGS(&r)));return r;
    }
    D3D12_CPU_DESCRIPTOR_HANDLE cpu(UINT i)const{auto h=heap_->GetCPUDescriptorHandleForHeapStart();h.ptr+=SIZE_T(i)*step_;return h;}
    D3D12_GPU_DESCRIPTOR_HANDLE gpu(UINT i)const{auto h=heap_->GetGPUDescriptorHandleForHeapStart();h.ptr+=UINT64(i)*step_;return h;}
    void srv(ID3D12Resource* r,UINT i){
        D3D12_SHADER_RESOURCE_VIEW_DESC d{};d.Format=r->GetDesc().Format;d.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;d.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;d.Texture2D.MipLevels=1;
        device_->CreateShaderResourceView(r,&d,cpu(i));
    }
    void uav(ID3D12Resource* r,UINT i){
        D3D12_UNORDERED_ACCESS_VIEW_DESC d{};d.Format=r->GetDesc().Format;d.ViewDimension=D3D12_UAV_DIMENSION_TEXTURE2D;
        device_->CreateUnorderedAccessView(r,nullptr,&d,cpu(i));
    }
    static void barrier(ID3D12GraphicsCommandList* l,ID3D12Resource* r,D3D12_RESOURCE_STATES a,D3D12_RESOURCE_STATES b){
        D3D12_RESOURCE_BARRIER v{};v.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;v.Transition.pResource=r;v.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;v.Transition.StateBefore=a;v.Transition.StateAfter=b;l->ResourceBarrier(1,&v);
    }
    bool sameDevice(ID3D12DeviceChild* r)const{
        if(!r)return false;ComPtr<ID3D12Device> d;ComPtr<IUnknown> a,b;
        return SUCCEEDED(r->GetDevice(IID_PPV_ARGS(&d)))&&SUCCEEDED(device_.As(&a))&&SUCCEEDED(d.As(&b))&&a.Get()==b.Get();
    }
    void dispatch(ID3D12GraphicsCommandList* l,ID3D12PipelineState* p,UINT offset){
        UINT args[8]={1,1,0,0,0x3f800000u,0,0,0};
        l->SetPipelineState(p);l->SetComputeRootDescriptorTable(0,gpu(offset));l->SetComputeRootDescriptorTable(1,gpu(offset+4));
        l->SetComputeRoot32BitConstants(2,8,args,0);l->Dispatch((lw_+7)/8,(lh_+7)/8,1);
    }
public:
    static bool Supported(const D3D12_RESOURCE_DESC& d){
        return d.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D&&d.Width>=4&&d.Width<=2560&&d.Height>=4&&d.Height<=1600&&
            d.DepthOrArraySize==1&&d.MipLevels==1&&d.SampleDesc.Count==1&&d.SampleDesc.Quality==0&&
            (d.Format==DXGI_FORMAT_R8G8B8A8_UNORM||d.Format==DXGI_FORMAT_B8G8R8A8_UNORM||
             d.Format==DXGI_FORMAT_R16G16B16A16_FLOAT||d.Format==DXGI_FORMAT_R32G32B32A32_FLOAT||d.Format==DXGI_FORMAT_R10G10B10A2_UNORM);
    }
    static bool RgbDetailSelected(const D3D12_RESOURCE_DESC& d,bool axial) noexcept {
#if defined(REALISM_RGB_DETAIL_RESEARCH)
        return axial&&d.Format==DXGI_FORMAT_R8G8B8A8_UNORM&&d.Width%2==0&&d.Height%2==0&&d.Width<=1920&&d.Height<=1080&&Supported(d);
#else
        (void)d;(void)axial;return false;
#endif
    }
    ShadowRecord(ID3D12Device* device,const D3D12_RESOURCE_DESC& d,bool nativeOutput=false,bool scRGB=false,bool pq=false,bool axialCandidate=false,bool hdrFixture=false,bool hdrDirect=false):device_(device),sourceDesc_(d),scrgb_(scRGB),pq_(pq){
        if(((scrgb_||pq_)&&!nativeOutput)||(scrgb_&&pq_)||(!pq_&&d.Format==DXGI_FORMAT_R10G10B10A2_UNORM))throw std::invalid_argument("invalid presentation encoding");
        if(!device||!Supported(d))throw std::invalid_argument("unsupported shadow texture");
        if(hdrDirect&&(!nativeOutput||axialCandidate||hdrFixture||!(scrgb_||pq_)))
            throw std::invalid_argument("HDR direct model requires exclusive HDR output");
#ifndef REALISM_INCLUDE_HDR_DIRECT
        if(hdrDirect)throw std::invalid_argument("HDR direct candidate not embedded");
#endif
        if(hdrFixture&&(!nativeOutput||axialCandidate||!(scrgb_||pq_)))
            throw std::invalid_argument("HDR fixture requires verified HDR native output");
#ifndef REALISM_INCLUDE_HDR_FIXTURE
        if(hdrFixture)throw std::invalid_argument("HDR fixture not embedded");
#endif
        if(axialCandidate&&(!nativeOutput||scrgb_||pq_||d.Format!=DXGI_FORMAT_R8G8B8A8_UNORM))
            throw std::invalid_argument("axial candidate requires SDR native output");
        rgbDetail_=RgbDetailSelected(d,axialCandidate);
#if defined(REALISM_RGB_DETAIL_RESEARCH)
        if(rgbDetail_)p_=CreateRgbDetailPresentationPipelines(device);
        else
#endif
        {
#ifdef REALISM_INCLUDE_HDR_DIRECT
        if(hdrDirect)p_=CreateHdrDirectPipelines(device,pq_);
        else
#endif
#ifdef REALISM_INCLUDE_HDR_FIXTURE
        if(hdrFixture)p_=CreateHdrFixturePipelines(device);
        else
#endif
#ifdef REALISM_INCLUDE_AXIAL_CANDIDATE
        if(axialCandidate)p_=CreateAxialPresentationPipelines(device);
        else
#endif
        {
#ifndef REALISM_INCLUDE_AXIAL_CANDIDATE
            if(axialCandidate)throw std::invalid_argument("axial candidate not embedded");
#endif
            p_=CreateEmbeddedPipelines(device);
        }
        } // non-RGB path remains unchanged
        D3D12_FEATURE_DATA_FORMAT_SUPPORT support{d.Format};
        Check(device->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)));
        if(!(support.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)||!(support.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD))throw std::runtime_error("shadow source format unsupported");
        auto copy=d;copy.Flags=D3D12_RESOURCE_FLAG_NONE;copy.Layout=D3D12_TEXTURE_LAYOUT_UNKNOWN;copy.Alignment=0;
        staging_=texture(copy,D3D12_RESOURCE_STATE_COPY_DEST);
        lw_=static_cast<UINT>(rgbDetail_?d.Width/2:(d.Width+3)/4);lh_=rgbDetail_?d.Height/2:(d.Height+3)/4;
        copy.Width=lw_;copy.Height=lh_;copy.Format=DXGI_FORMAT_R16G16B16A16_FLOAT;copy.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
        low_=texture(copy,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);raw_=texture(copy,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        copy.Width=d.Width;copy.Height=d.Height;
        if(nativeOutput){
            // Exact format SDR, scRGB or PQ. No typeless or BGRA reinterpretation.
            if(d.Format!=(pq_?DXGI_FORMAT_R10G10B10A2_UNORM:scrgb_?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R8G8B8A8_UNORM)||
               !(support.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE))
                throw std::invalid_argument("native output format unsupported");
            copy.Format=d.Format;
        }
        preview_=texture(copy,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        D3D12_DESCRIPTOR_HEAP_DESC heap{};heap.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;heap.NumDescriptors=15;heap.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
        Check(device->CreateDescriptorHeap(&heap,IID_PPV_ARGS(&heap_)));step_=device->GetDescriptorHandleIncrementSize(heap.Type);
        for(UINT i=0;i<4;i++)srv(staging_.Get(),i);
        uav(low_.Get(),4);srv(low_.Get(),5);srv(low_.Get(),7);srv(low_.Get(),8);uav(raw_.Get(),9);
        D3D12_SHADER_RESOURCE_VIEW_DESC weights{};weights.Format=DXGI_FORMAT_UNKNOWN;weights.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;
        weights.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;weights.Buffer.NumElements=rgbDetail_?388:375;weights.Buffer.StructureByteStride=4;
        device_->CreateShaderResourceView(p_.weights.Get(),&weights,cpu(6));
        srv(staging_.Get(),10);srv(low_.Get(),11);srv(raw_.Get(),12);srv(staging_.Get(),13);uav(preview_.Get(),14);
    }
    ShadowRecord(const ShadowRecord&)=delete;ShadowRecord& operator=(const ShadowRecord&)=delete;
    bool Record(ID3D12GraphicsCommandList* list,ID3D12Resource* source,bool presentStateVerified,bool sdrCodeVerified,float previewStrength=0,bool scrgbCodeVerified=false,bool pqCodeVerified=false,D3D12_RESOURCE_STATES sourceBefore=D3D12_RESOURCE_STATE_PRESENT){
        if(recorded_||!presentStateVerified||sdrCodeVerified!=(!scrgb_&&!pq_)||scrgbCodeVerified!=scrgb_||pqCodeVerified!=pq_||!sameDevice(list)||!sameDevice(source)||
            list->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT)return false;
        auto d=source->GetDesc();
        if(!Supported(d)||d.Width!=sourceDesc_.Width||d.Height!=sourceDesc_.Height||d.Format!=sourceDesc_.Format||
           (sourceBefore!=D3D12_RESOURCE_STATE_PRESENT&&sourceBefore!=D3D12_RESOURCE_STATE_UNORDERED_ACCESS)||
           (sourceBefore==D3D12_RESOURCE_STATE_UNORDERED_ACCESS&&!(d.Flags&D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS)))return false;
        recorded_=true;
        if(!first_){
            barrier(list,staging_.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);
            for(auto* r:{low_.Get(),raw_.Get(),preview_.Get()})
                barrier(list,r,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        }
        first_=false;
        barrier(list,source,sourceBefore,D3D12_RESOURCE_STATE_COPY_SOURCE);
        list->CopyResource(staging_.Get(),source);
        barrier(list,source,D3D12_RESOURCE_STATE_COPY_SOURCE,sourceBefore);
        barrier(list,staging_.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        ID3D12DescriptorHeap* heaps[]={heap_.Get()};list->SetDescriptorHeaps(1,heaps);list->SetComputeRootSignature(p_.root.Get());
        dispatch(list,pq_?p_.pqArea.Get():scrgb_?p_.hdrArea.Get():p_.area.Get(),0);
        barrier(list,low_.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        dispatch(list,p_.infer.Get(),5);
        barrier(list,raw_.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        UINT bits=0;std::memcpy(&bits,&previewStrength,4);
        UINT args[8]={1,1,pq_?4u:scrgb_?3u:0u,bits,0,0,0,0};
        list->SetPipelineState(pq_?p_.pqPresentation.Get():scrgb_?p_.scrgbPresentation.Get():p_.presentationPreview.Get());
        list->SetComputeRootDescriptorTable(0,gpu(10));list->SetComputeRootDescriptorTable(1,gpu(14));
        list->SetComputeRoot32BitConstants(2,8,args,0);
        list->Dispatch((static_cast<UINT>(d.Width)+7)/8,(d.Height+7)/8,1);
        barrier(list,preview_.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        return true;
    }
    // For an SDK-owned presentation command list. No submit, wait or fence
    // signal here; the SDK owner must retain the recorder until its actual
    // post-execution fence completes. Source must be in verified PRESENT.
    bool RecordCopyback(ID3D12GraphicsCommandList* list,ID3D12Resource* source,
                       bool stateVerified,bool sdr,float strength,bool scrgb=false,bool pq=false){
        if(!Record(list,source,stateVerified,sdr,strength,scrgb,pq))return false;
        barrier(list,preview_.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
        barrier(list,source,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
        list->CopyResource(source,preview_.Get());
        barrier(list,preview_.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        barrier(list,source,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
        return true;
    }
    // Record a correction into a distinct, owner-provided scene texture.
    // The source is never written. It must be verified PRESENT/COMMON or UAV;
    // the distinct corrected texture must be PRESENT/COMMON.
    // exact format/size, and retained by the caller through GPU completion.
    // This is a pre-UI presentation-color route, NOT pre-interpolation.
    bool RecordSceneCopy(ID3D12GraphicsCommandList* list,ID3D12Resource* source,
                         ID3D12Resource* corrected,bool stateVerified,bool sdr,float strength,
                         bool scrgb=false,bool pq=false,D3D12_RESOURCE_STATES sourceBefore=D3D12_RESOURCE_STATE_PRESENT){
        if(!source||!corrected||source==corrected||corrected==preview_.Get()||
           corrected==staging_.Get()||!sameDevice(corrected))return false;
        ComPtr<IUnknown> a,b;
        if(FAILED(source->QueryInterface(IID_PPV_ARGS(&a)))||
           FAILED(corrected->QueryInterface(IID_PPV_ARGS(&b)))||a.Get()==b.Get())return false;
        const auto d=corrected->GetDesc(),s=source->GetDesc();
        if(!Supported(d)||d.Format!=s.Format||d.Width!=s.Width||d.Height!=s.Height||
           preview_->GetDesc().Format!=d.Format)return false;
        if(!Record(list,source,stateVerified,sdr,strength,scrgb,pq,sourceBefore))return false;
        barrier(list,preview_.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
        barrier(list,corrected,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
        list->CopyResource(corrected,preview_.Get());
        barrier(list,corrected,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
        barrier(list,preview_.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        return true;
    }
    // Only the owning host may certify the fence was signaled after ALL uses
    // of this recorder, and that each owned texture is back in NPS state.
    // No reset on an incomplete fence, device removal or different fence.
    bool RecycleAfterCompletion(ID3D12Fence* fence,UINT64 value){
        if(!recorded_||!sameDevice(fence)||!value||value<=retiredValue_||value==UINT64_MAX||
           (retirementFence_&&retirementFence_.Get()!=fence)||
           FAILED(device_->GetDeviceRemovedReason()))return false;
        auto done=fence->GetCompletedValue();
        if(done==UINT64_MAX||done<value)return false;
        retirementFence_=fence;retiredValue_=value;recorded_=false;return true;
    }
    ID3D12Resource* Preview()const{return preview_.Get();}
    ID3D12Resource* Low()const{return low_.Get();}
    ID3D12Resource* Residual()const{return raw_.Get();}
};
}
