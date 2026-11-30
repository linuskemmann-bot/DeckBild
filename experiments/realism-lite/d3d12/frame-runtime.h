#pragma once
// Reusable D3D12 spatial Realism recorder. No queue submission, wait, injection,
// CPU pixel readback, or mutation of game-owned input resources.
// Caller must supply a dedicated open DIRECT/COMPUTE list, verified source/mask
// semantics and states, same device/queue, and retain this object until its
// last submission completes. Never append to an arbitrary game's list:
// compute pipeline and descriptor heap bindings are changed by Record().
#include <d3d12.h>
#include <wrl/client.h>
#include <cmath>
#include <cstring>
#include <stdexcept>
#include <cstdint>
namespace realism {
using Microsoft::WRL::ComPtr;
inline void Check(HRESULT hr){if(FAILED(hr))throw std::runtime_error("Realism D3D12 preparation failed");}
enum class Encoding { Unknown, SdrCode, SceneLinear709PreExposed };
struct InputContract {
    Encoding encoding=Encoding::Unknown;
    bool enabled=false, nativeFrame=false, preUI=false, binaryMask=false, resourcesReadable=false;
    float exposure=1, strength=0;
};
struct Pipelines {
    ComPtr<ID3D12RootSignature> root;
    ComPtr<ID3D12PipelineState> area,infer,composite,hdrArea,hdrComposite;
    ComPtr<ID3D12Resource> weights; // immutable 375 floats, readable on GPU
};
inline bool Eligible(const InputContract& c){
    return c.enabled&&c.nativeFrame&&c.preUI&&c.binaryMask&&c.resourcesReadable&&
      (c.encoding==Encoding::SdrCode||(c.encoding==Encoding::SceneLinear709PreExposed&&
        std::isfinite(c.exposure)&&c.exposure>=1.f/1024&&c.exposure<=1024))&&
      std::isfinite(c.strength)&&c.strength>0&&c.strength<=1;
}
class FrameSlot {
    ComPtr<ID3D12Device> device_;
    Pipelines p_;
    ComPtr<ID3D12Resource> source_,mask_,low_,raw_,out_;
    ComPtr<ID3D12DescriptorHeap> heap_;
    ComPtr<ID3D12Fence> fence_;
    UINT w_,h_,lw_,lh_,step_;
    UINT64 value_=0;
    enum class State { Ready, Recorded, Submitted };
    State state_=State::Ready;
    bool first_=true;
    ComPtr<ID3D12GraphicsCommandList> recordedList_;
    static bool sameDevice(ID3D12Device* device,ID3D12DeviceChild* r){
        if(!device||!r)return false;
        ComPtr<ID3D12Device> d; if(FAILED(r->GetDevice(IID_PPV_ARGS(&d))))return false;
        ComPtr<IUnknown> a,b;
        return SUCCEEDED(device->QueryInterface(IID_PPV_ARGS(&a)))&&SUCCEEDED(d.As(&b))&&a.Get()==b.Get();
    }
    static bool readableTexture(ID3D12Resource* r,UINT w,UINT h){
        if(!r)return false;
        auto d=r->GetDesc();
        return d.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D&&d.Width==w&&d.Height==h&&
          d.MipLevels==1&&d.DepthOrArraySize==1&&d.SampleDesc.Count==1&&
          !(d.Flags&D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE)&&
          (d.Format==DXGI_FORMAT_R16G16B16A16_FLOAT||d.Format==DXGI_FORMAT_R32G32B32A32_FLOAT);
    }
    ComPtr<ID3D12Resource> texture(UINT w,UINT h){
        D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_DEFAULT;heap.CreationNodeMask=heap.VisibleNodeMask=1;
        D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;d.Width=w;d.Height=h;
        d.DepthOrArraySize=1;d.MipLevels=1;d.Format=DXGI_FORMAT_R16G16B16A16_FLOAT;d.SampleDesc.Count=1;
        d.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;d.Layout=D3D12_TEXTURE_LAYOUT_UNKNOWN;
        ComPtr<ID3D12Resource> r;Check(device_->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,
          D3D12_RESOURCE_STATE_UNORDERED_ACCESS,nullptr,IID_PPV_ARGS(&r)));return r;
    }
    D3D12_CPU_DESCRIPTOR_HANDLE cpu(UINT i)const{auto h=heap_->GetCPUDescriptorHandleForHeapStart();h.ptr+=SIZE_T(i)*step_;return h;}
    D3D12_GPU_DESCRIPTOR_HANDLE gpu(UINT i)const{auto h=heap_->GetGPUDescriptorHandleForHeapStart();h.ptr+=UINT64(i)*step_;return h;}
    void srv(ID3D12Resource* r,UINT i){
        D3D12_SHADER_RESOURCE_VIEW_DESC d{};d.Format=r->GetDesc().Format;d.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;
        d.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;d.Texture2D.MipLevels=1;
        device_->CreateShaderResourceView(r,&d,cpu(i));
    }
    void weights(UINT i){
        D3D12_SHADER_RESOURCE_VIEW_DESC d{};d.Format=DXGI_FORMAT_UNKNOWN;d.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;
        d.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;d.Buffer.NumElements=375;d.Buffer.StructureByteStride=4;
        device_->CreateShaderResourceView(p_.weights.Get(),&d,cpu(i));
    }
    void uav(ID3D12Resource* r,UINT i){
        D3D12_UNORDERED_ACCESS_VIEW_DESC d{};d.Format=r->GetDesc().Format;d.ViewDimension=D3D12_UAV_DIMENSION_TEXTURE2D;
        device_->CreateUnorderedAccessView(r,nullptr,&d,cpu(i));
    }
    static void barrier(ID3D12GraphicsCommandList* list,ID3D12Resource* r,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after){
        D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=r;
        b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;b.Transition.StateBefore=before;b.Transition.StateAfter=after;
        list->ResourceBarrier(1,&b);
    }
    void dispatch(ID3D12GraphicsCommandList* l,ID3D12PipelineState* p,UINT n,UINT w,UINT h,UINT mode,float strength,float exposure){
        UINT bits=0,e=0;std::memcpy(&bits,&strength,4);std::memcpy(&e,&exposure,4);
        UINT args[]={1,1,mode,bits,e,0,0,0};
        l->SetPipelineState(p);l->SetComputeRootDescriptorTable(0,gpu(n));l->SetComputeRootDescriptorTable(1,gpu(n+4));
        l->SetComputeRoot32BitConstants(2,8,args,0);l->Dispatch((w+7)/8,(h+7)/8,1);
    }
public:
    FrameSlot(ID3D12Device* device,const Pipelines& p,ID3D12Resource* src,ID3D12Resource* mask,
              UINT w,UINT h,UINT lw,UINT lh):device_(device),p_(p),source_(src),mask_(mask),w_(w),h_(h),lw_(lw),lh_(lh),step_(0){
        if(!device||!w||!h||w>16384||h>16384||!lw||!lh||lw>w||lh>h||w>lw*4||h>lh*4||
           src==mask||!readableTexture(src,w,h)||!readableTexture(mask,w,h)||
           !sameDevice(device,src)||!sameDevice(device,mask)||!sameDevice(device,p.root.Get())||
           !sameDevice(device,p.area.Get())||!sameDevice(device,p.infer.Get())||!sameDevice(device,p.composite.Get())||
           !sameDevice(device,p.hdrArea.Get())||!sameDevice(device,p.hdrComposite.Get())||!sameDevice(device,p.weights.Get()))
            throw std::invalid_argument("Realism incompatible resources");
        auto wd=p.weights->GetDesc();
        if(wd.Dimension!=D3D12_RESOURCE_DIMENSION_BUFFER||wd.Width!=1500||(wd.Flags&D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE))
            throw std::invalid_argument("Realism incompatible weights");
        low_=texture(lw,lh);raw_=texture(lw,lh);out_=texture(w,h);
        D3D12_DESCRIPTOR_HEAP_DESC d{};d.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;d.NumDescriptors=15;d.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
        Check(device_->CreateDescriptorHeap(&d,IID_PPV_ARGS(&heap_)));step_=device_->GetDescriptorHandleIncrementSize(d.Type);
        srv(src,0);weights(1);srv(src,2);srv(src,3);uav(low_.Get(),4);
        srv(low_.Get(),5);weights(6);srv(low_.Get(),7);srv(low_.Get(),8);uav(raw_.Get(),9);
        srv(src,10);srv(low_.Get(),11);srv(raw_.Get(),12);srv(mask,13);uav(out_.Get(),14);
    }
    FrameSlot(const FrameSlot&)=delete;FrameSlot& operator=(const FrameSlot&)=delete;
    bool Ready(){
        if(state_==State::Submitted&&fence_){
            auto done=fence_->GetCompletedValue();
            if(done!=UINT64_MAX&&done>=value_){state_=State::Ready;fence_.Reset();}
        }
        return state_==State::Ready;
    }
    // False means no commands were recorded. On success inputs remain NPS-readable,
    // all three owned images finish NPS-readable. Consumer must restore that state.
    bool Record(ID3D12GraphicsCommandList* list,const InputContract& c){
        if(!Eligible(c)||!Ready()||!sameDevice(device_.Get(),list)||
          (list->GetType()!=D3D12_COMMAND_LIST_TYPE_DIRECT&&list->GetType()!=D3D12_COMMAND_LIST_TYPE_COMPUTE))return false;
        state_=State::Recorded;recordedList_=list;
        if(!first_){
            for(auto* r:{low_.Get(),raw_.Get(),out_.Get()})barrier(list,r,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
        }
        first_=false;
        ID3D12DescriptorHeap* heaps[]={heap_.Get()};list->SetDescriptorHeaps(1,heaps);list->SetComputeRootSignature(p_.root.Get());
        bool hdr=c.encoding==Encoding::SceneLinear709PreExposed;
        dispatch(list,hdr?p_.hdrArea.Get():p_.area.Get(),0,lw_,lh_,0,0,c.exposure);
        barrier(list,low_.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        dispatch(list,p_.infer.Get(),5,lw_,lh_,0,0,1);
        barrier(list,raw_.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        dispatch(list,hdr?p_.hdrComposite.Get():p_.composite.Get(),10,w_,h_,2,c.strength,c.exposure);
        barrier(list,out_.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        return true;
    }
    // Host must signal this same-device fence AFTER the actual list submission,
    // with an exclusive monotonically increasing value. Never signal here.
    bool MarkSubmitted(ID3D12Fence* fence,UINT64 value){
        if(state_!=State::Recorded||!sameDevice(device_.Get(),fence)||!value||value<=value_||value==UINT64_MAX)return false;
        fence_=fence;value_=value;state_=State::Submitted;recordedList_.Reset();return true;
    }
    // No implicit lifetime transfer. Selection valid only on the same recorded
    // command list, before submission, and for this slot's original input.
    ID3D12Resource* CorrectedFor(ID3D12GraphicsCommandList* list,ID3D12Resource* source)const{
        if(state_!=State::Recorded||list!=recordedList_.Get()||source!=source_.Get())return nullptr;
        return out_.Get();
    }
    ID3D12Resource* Low()const{return low_.Get();}
    ID3D12Resource* Residual()const{return raw_.Get();}
    ID3D12Resource* Output()const{return out_.Get();}
};
}
