#pragma once
// Owner-bound research recorder: records only, never closes/submits/waits on a
// game command list. No hooks, no game enablement, no implicit state evidence.
// The owner must supply actual native/pre-UI/state/history and queue/fence proof.
// Before invoking FSR, the owner also has to guarantee restoration of host state.
#include "runway-ffx-input.h"
#include "runway-host-slot.h"
#include "runway-late-slot.h"
#include "runway-host-restore.h"
#include <d3dcompiler.h>
#include <cstring>
#include <stdexcept>
#include <vector>
#include <utility>
#include "deckbild-precompiled.h"
#include "deckbild-qualified-weights.h"

namespace realism::runway {
struct ModelCostReceipt {
 bool valid=false;
 UINT64 frame=0,generation=0,ticks=0,frequency=0;
 double Milliseconds()const noexcept{return valid&&frequency?1000.0*double(ticks)/double(frequency):0.0;}
};
class HostRecorder {
 using R=ComPtr<ID3D12Resource>;
 struct Pipe{ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> pso;};
 ComPtr<ID3D12Device> d_;
 Pipe pack_,cnn_,compose_;
 R weights_;
 HostSlot slot_;
 LateSlot late_;
 // Two private timestamp queries bracket only the model GPU commands.
 // Access to their readback follows the exact same reset/fence retirement.
 ComPtr<ID3D12QueryHeap> costQueries_;
 R costReadback_;
 bool costPending_=false,costFrequencyKnown_=false;
 UINT64 costFrame_=0,costGeneration_=0,costFrequency_=0,costSubmissions_=0;
 ModelCostReceipt costReceipt_{};
 void readCost()noexcept{
    costReceipt_={};
    if(costPending_&&costFrequencyKnown_&&costSubmissions_==1&&costReadback_&&
       SUCCEEDED(d_->GetDeviceRemovedReason())){
       void* p=nullptr;D3D12_RANGE read{0,16},none{0,0};
       if(SUCCEEDED(costReadback_->Map(0,&read,&p))&&p){
          UINT64 t[2]{};std::memcpy(t,p,sizeof(t));costReadback_->Unmap(0,&none);
          if(t[1]>t[0]&&costFrequency_)costReceipt_={true,costFrame_,costGeneration_,t[1]-t[0],costFrequency_};
       }
    }
    costPending_=false;costFrequencyKnown_=false;costFrequency_=costSubmissions_=0;
 }
 // Raw, private history snapshots, never references to reusable engine textures.
 // Only promote after the exact host submission fence has retired.
 struct Snapshot {
    R color,depth;
    ComPtr<ID3D12CommandQueue> queue;
    ffxDispatchDescUpscale descriptor{};
    UINT flags=0;UINT64 native=0;
 };
 Snapshot previous_,pending_,spare_;
 bool pooledPending_=false;
 UINT64 reusedScratch_=0,reusedHistory_=0;
 enum class Route {Unset,ExternalHistory,OwnedHistory,LateHistory};
 Route route_=Route::Unset;
 static constexpr UINT N=16,Ch=11,Count=1107;
 static_assert(sizeof(deckbild_qualified_weights)==Count*sizeof(float));
 static void Check(HRESULT hr){if(FAILED(hr))throw std::runtime_error("host recorder allocation failed");}
 R resource(D3D12_RESOURCE_DESC desc,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state){
    D3D12_HEAP_PROPERTIES h{};h.Type=type;h.CreationNodeMask=h.VisibleNodeMask=1;R r;
    Check(d_->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&r)));return r;
 }
 R buffer(UINT64 n,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state,bool uav){
    D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;desc.Width=n;
    desc.Height=1;desc.DepthOrArraySize=1;desc.MipLevels=1;desc.SampleDesc.Count=1;
    desc.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;desc.Flags=uav?D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS:D3D12_RESOURCE_FLAG_NONE;
    return resource(desc,type,state);
 }
 Pipe pipeline(UINT srvs,UINT uavs,UINT constants,D3D12_SHADER_BYTECODE sm51,D3D12_SHADER_BYTECODE sm50){
    D3D12_DESCRIPTOR_RANGE ranges[2]{};
    ranges[0].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;ranges[0].NumDescriptors=srvs;
    ranges[1].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV;ranges[1].NumDescriptors=uavs;
    D3D12_ROOT_PARAMETER p[3]{};
    for(int i=0;i<2;i++){p[i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;p[i].DescriptorTable.NumDescriptorRanges=1;p[i].DescriptorTable.pDescriptorRanges=&ranges[i];p[i].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;}
    p[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;p[2].Constants.Num32BitValues=constants;p[2].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
    D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=p;
    ComPtr<ID3DBlob> sig,err;Pipe result;
    Check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));
    Check(d_->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&result.root)));
    D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=result.root.Get();ps.CS=sm51;
    HRESULT hr=d_->CreateComputePipelineState(&ps,IID_PPV_ARGS(&result.pso));
    if(FAILED(hr)&&SUCCEEDED(d_->GetDeviceRemovedReason())){result.pso.Reset();ps.CS=sm50;hr=d_->CreateComputePipelineState(&ps,IID_PPV_ARGS(&result.pso));}
    Check(hr);return result;
 }
 static void transition(ID3D12GraphicsCommandList* l,ID3D12Resource* r,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after) noexcept{
    D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=r;
    b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;b.Transition.StateBefore=before;b.Transition.StateAfter=after;l->ResourceBarrier(1,&b);
 }
 Snapshot allocateHistory(const ffxDispatchDescUpscale& current,ID3D12CommandQueue* queue,UINT flags,UINT64 native,bool pool,bool& reused,bool planarDepth){
    Snapshot next;
    auto* c=static_cast<ID3D12Resource*>(current.color.resource);
    auto* z=static_cast<ID3D12Resource*>(current.depth.resource);
    auto cd=c->GetDesc(),zd=z->GetDesc();
    // Exact typed format, dimensions and samples; no inherited engine flags.
    cd.Flags=D3D12_RESOURCE_FLAG_NONE;
    zd.Flags=planarDepth?D3D12_RESOURCE_FLAG_ALLOW_DEPTH_STENCIL:D3D12_RESOURCE_FLAG_NONE;
    auto sameShape=[](ID3D12Resource* r,const D3D12_RESOURCE_DESC& d){
       if(!r)return false;const auto a=r->GetDesc();
       return a.Dimension==d.Dimension&&a.Width==d.Width&&a.Height==d.Height&&a.Format==d.Format&&
          a.MipLevels==d.MipLevels&&a.DepthOrArraySize==d.DepthOrArraySize&&a.SampleDesc.Count==d.SampleDesc.Count;
    };
    reused=pool&&sameShape(spare_.color.Get(),cd)&&sameShape(spare_.depth.Get(),zd);
    if(reused){next.color=spare_.color;next.depth=spare_.depth;}
    else{spare_=Snapshot{};
       const auto initial=pool?D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE:D3D12_RESOURCE_STATE_COPY_DEST;
       next.color=resource(cd,D3D12_HEAP_TYPE_DEFAULT,initial);
       next.depth=resource(zd,D3D12_HEAP_TYPE_DEFAULT,initial);}
    next.queue=queue;next.flags=flags;next.native=native;
    // Keep only owned resource handles and the scalar metadata consumed by Prepare.
    auto& d=next.descriptor;d.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;
    d.renderSize=current.renderSize;d.preExposure=current.preExposure;
    d.jitterOffset=current.jitterOffset;d.motionVectorScale=current.motionVectorScale;
    d.cameraNear=current.cameraNear;d.cameraFar=current.cameraFar;
    d.viewSpaceToMetersFactor=current.viewSpaceToMetersFactor;
    d.color=ffxApiGetResourceDX12(next.color.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
    d.depth=ffxApiGetResourceDX12(next.depth.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
    return next;
 }
 static void copyHistory(ID3D12GraphicsCommandList* l,const ffxDispatchDescUpscale& current,const Snapshot& next,bool cycleState,bool planarDepth) noexcept{
    auto copy=[&](ID3D12Resource* src,ID3D12Resource* dst,D3D12_RESOURCE_STATES sourceState){
       if(cycleState)transition(l,dst,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);
       transition(l,src,sourceState,D3D12_RESOURCE_STATE_COPY_SOURCE);
       l->CopyResource(dst,src);
       transition(l,src,D3D12_RESOURCE_STATE_COPY_SOURCE,sourceState);
       transition(l,dst,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    };
    copy(static_cast<ID3D12Resource*>(current.color.resource),next.color.Get(),NativeModelReadState(current.color.state));
    auto* depth=static_cast<ID3D12Resource*>(current.depth.resource);
    const auto depthState=NativeModelReadState(current.depth.state);
    if(!planarDepth){copy(depth,next.depth.Get(),depthState);return;}
    // Only the depth plane has owner-proven shader-read state. Do not copy
    // the stencil plane or transition ALL_SUBRESOURCES. The complete plane
    // is copied, never a partial depth/stencil box.
    auto plane=[&](ID3D12Resource* r,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after){
       D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
       b.Transition.pResource=r;b.Transition.Subresource=0;
       b.Transition.StateBefore=before;b.Transition.StateAfter=after;l->ResourceBarrier(1,&b);
    };
    if(cycleState)plane(next.depth.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);
    plane(depth,depthState,D3D12_RESOURCE_STATE_COPY_SOURCE);
    D3D12_TEXTURE_COPY_LOCATION a{},b{};
    a.pResource=next.depth.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;a.SubresourceIndex=0;
    b.pResource=depth;b.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;b.SubresourceIndex=0;
    l->CopyTextureRegion(&a,0,0,0,&b,nullptr);
    plane(depth,D3D12_RESOURCE_STATE_COPY_SOURCE,depthState);
    plane(next.depth.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 }
 static void sync(ID3D12GraphicsCommandList* l,ID3D12Resource* r) noexcept{
    D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV;b.UAV.pResource=r;l->ResourceBarrier(1,&b);
 }
 struct Scratch {
    R packed,work,result,color;
    ComPtr<ID3D12DescriptorHeap> heap;
    UINT stride=0;
    D3D12_CPU_DESCRIPTOR_HANDLE cpu(UINT n)const noexcept{auto p=heap->GetCPUDescriptorHandleForHeapStart();p.ptr+=SIZE_T(n)*stride;return p;}
    D3D12_GPU_DESCRIPTOR_HANDLE gpu(UINT n)const noexcept{auto p=heap->GetGPUDescriptorHandleForHeapStart();p.ptr+=UINT64(n)*stride;return p;}
 };
 // Only model-private buffers and descriptor heap are cached, never the color
 // resource passed to FSR. Reuse is possible only after full slot retirement.
 Scratch cached_;
 UINT cachedW_=0,cachedH_=0;
 void srvTex(const Scratch& s,ID3D12Resource* r,UINT n){
    D3D12_SHADER_RESOURCE_VIEW_DESC v{};v.Format=r->GetDesc().Format;v.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;v.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;v.Texture2D.MipLevels=1;
    if(v.Format==DXGI_FORMAT_R32G8X24_TYPELESS){v.Format=DXGI_FORMAT_R32_FLOAT_X8X24_TYPELESS;v.Texture2D.PlaneSlice=0;}
    d_->CreateShaderResourceView(r,&v,s.cpu(n));
 }
 void srvBuf(const Scratch& s,ID3D12Resource* r,UINT n){
    D3D12_SHADER_RESOURCE_VIEW_DESC v{};v.Format=DXGI_FORMAT_UNKNOWN;v.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;v.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;v.Buffer.NumElements=UINT(r->GetDesc().Width/4);v.Buffer.StructureByteStride=4;
    d_->CreateShaderResourceView(r,&v,s.cpu(n));
 }
 void uav(const Scratch& s,ID3D12Resource* r,UINT n){
    D3D12_UNORDERED_ACCESS_VIEW_DESC v{};v.Format=DXGI_FORMAT_UNKNOWN;v.ViewDimension=D3D12_UAV_DIMENSION_BUFFER;v.Buffer.NumElements=UINT(r->GetDesc().Width/4);v.Buffer.StructureByteStride=4;
    d_->CreateUnorderedAccessView(r,nullptr,&v,s.cpu(n));
 }
 static void bind(ID3D12GraphicsCommandList* l,const Scratch& s,const Pipe& p,UINT a,UINT b) noexcept{
    ID3D12DescriptorHeap* heaps[]={s.heap.Get()};l->SetDescriptorHeaps(1,heaps);l->SetComputeRootSignature(p.root.Get());l->SetPipelineState(p.pso.Get());l->SetComputeRootDescriptorTable(0,s.gpu(a));l->SetComputeRootDescriptorTable(1,s.gpu(b));
 }
 // From here no allocations, exceptions, queue calls, or fallible setup.
 // The returned descriptor changes exactly one field, the scene color.
 void record(ID3D12GraphicsCommandList* l,const Scratch& s,Parameters params,bool enabled,bool cycleState) noexcept{
    if(cycleState){
       transition(l,s.packed.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
       transition(l,s.result.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
       transition(l,s.color.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
       sync(l,s.work.Get());
    }
    const UINT W=params.width,H=params.height,pixels=W*H,lp=(W/2)*(H/2),size=lp*N;
    UINT c[20];std::memcpy(c,&params,sizeof(c));float guard=1.f;std::memcpy(&c[18],&guard,4);
    bind(l,s,pack_,0,5);l->SetComputeRoot32BitConstants(2,20,c,0);l->Dispatch((W+15)/16,(H+15)/16,1);
    transition(l,s.packed.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    bind(l,s,cnn_,6,8);
    auto dispatch=[&](UINT m,UINT src,UINT aux,UINT dst,UINT off,UINT n){
       UINT v[]={m,W,H,Ch,N,2,src,aux,dst,off,1,2};
       l->SetComputeRoot32BitConstants(2,12,v,0);l->Dispatch((n+127)/128,1,1);
    };
    UINT off=0,dep=size;dispatch(0,0,0,0,off,size);sync(l,s.work.Get());off+=N*Ch+N;
    for(UINT b=0;b<2;b++){dispatch(1,0,b==0?1:4,dep,off,size);sync(l,s.work.Get());off+=N*9+N;dispatch(2,0,dep,0,off,size);sync(l,s.work.Get());off+=N*N+N;}
    dispatch(3,0,0,dep,off,lp*3);sync(l,s.work.Get());dispatch(4,dep,1,0,0,pixels*3);
    transition(l,s.result.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    struct Compose{UINT width,height,sourceOffset,enabled;float exposure;} v{W,H,lp*Ch,enabled?1u:0u,params.exposure};
    bind(l,s,compose_,10,13);l->SetComputeRoot32BitConstants(2,5,&v,0);l->Dispatch((W+7)/8,(H+7)/8,1);
    transition(l,s.color.Get(),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 }
public:
 HostRecorder()=default;
 HostRecorder(const HostRecorder&)=delete;HostRecorder& operator=(const HostRecorder&)=delete;
 bool Ready()const noexcept{return d_&&weights_&&pack_.pso&&cnn_.pso&&compose_.pso;}
 // Do not retry allocation on an uncertain or already initialized instance.
 bool Init(ID3D12Device* device) noexcept{
    if(d_||!device||FAILED(device->GetDeviceRemovedReason()))return false;
    try{
       d_=device;
       D3D12_FEATURE_DATA_FORMAT_SUPPORT support{DXGI_FORMAT_R32G32B32A32_FLOAT};
       Check(d_->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)));
       if(!(support.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)||!(support.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD)||!(support.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE))return false;
       #define BC(id,profile) D3D12_SHADER_BYTECODE{deckbild_##id##profile,sizeof(deckbild_##id##profile)}
       pack_=pipeline(5,1,20,BC(pack,51),BC(pack,50));cnn_=pipeline(2,2,12,BC(cnn,51),BC(cnn,50));compose_=pipeline(3,1,5,BC(compose,51),BC(compose,50));
       #undef BC
       weights_=buffer(Count*4,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ,false);
       void* p=nullptr;D3D12_RANGE no{0,0};Check(weights_->Map(0,&no,&p));
       std::memcpy(p,deckbild_qualified_weights,Count*4);weights_->Unmap(0,nullptr);
       return true;
    }catch(...){return false;}
 }
 // ownerRestoreProof is NOT a game-derived flag. A real host adapter must prove
 // its upstream state restoration and submission contract before passing it.
 // corrected=false is solely the fixture equivalence control, not live bypass.
 // On a denied call, candidate and the command list remain untouched.
private:
 bool TryRecordImpl(const ffxDispatchDescUpscale& current,const ffxDispatchDescUpscale& suppliedHistory,
    ID3D12GraphicsCommandList* list,ID3D12CommandQueue* queue,ID3D12Fence* fence,
    UINT64 generation,UINT64 nativeFrame,UINT64 signal,const Evidence& evidence,
    UINT flags,UINT previousFlags,float scaleX,float scaleY,float jitterX,float jitterY,
    bool ownerRestoreProof,bool typedHalf,bool corrected,ffxDispatchDescUpscale& candidate,
    bool ownedHistory,bool exactComputeRead,bool lateBound=false,
    const HostRestore* restore=nullptr,const std::vector<ComPtr<IUnknown>>* hostDependencies=nullptr,
    bool privateRecovery=false,bool extendedRender=false,bool poolPrivate=false,bool typedHalfMotion=false,bool planarDepth=false,bool measureCost=false,bool fsr316Motion=false,bool combinedRead=false) noexcept{
    const Route selected=lateBound?Route::LateHistory:ownedHistory?Route::OwnedHistory:Route::ExternalHistory;
    if(!Ready()||Busy()||!ownerRestoreProof||!list||(!lateBound&&(!queue||!fence))||
       (route_!=Route::Unset&&route_!=selected))return false;
    try{
       // Additional state support is restricted to the explicit, restorable owner path.
       if(combinedRead&&(!ownedHistory||!lateBound||!restore||!exactComputeRead||!planarDepth))return false;
       if(restore&&(!lateBound||!restore->Ready(list,generation)||!hostDependencies||hostDependencies->empty()||hostDependencies->size()>24))return false;
       // This path requires an exact owner-proven plane-zero compute-read
       // state (not simply a declared FFX read state). Reject external history
       // because its plane lifetime and copy provenance are not owned here.
       if(planarDepth){
          if(!ownedHistory||!exactComputeRead||!typedHalfMotion||!typedHalf)return false;
          D3D12_FEATURE_DATA_FORMAT_SUPPORT halfOutput{DXGI_FORMAT_R16G16B16A16_FLOAT};
          if(FAILED(d_->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&halfOutput,sizeof(halfOutput)))||
             !(halfOutput.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)||
             !(halfOutput.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD)||
             !(halfOutput.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE))return false;
          D3D12_FEATURE_DATA_FORMAT_SUPPORT depthView{DXGI_FORMAT_R32_FLOAT_X8X24_TYPELESS};
          if(FAILED(d_->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&depthView,sizeof(depthView)))||
             !(depthView.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)||
             !(depthView.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD))return false;
       }
       if(measureCost){
          if(!lateBound)return false;
          if(!costQueries_){
             D3D12_QUERY_HEAP_DESC q{};q.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP;q.Count=2;
             Check(d_->CreateQueryHeap(&q,IID_PPV_ARGS(&costQueries_)));
          }
          if(!costReadback_)costReadback_=buffer(16,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST,false);
       }
       Evidence proof=evidence;
       Snapshot capture;
       bool historyReused=false;
       auto modelCurrent=current; // Never change the FSR reset or original input descriptor.
       const ffxDispatchDescUpscale* prior=&suppliedHistory;
       if(ownedHistory){
          // The caller must positively establish exact source states (not merely
          // FFX descriptor declarations). Copy barriers restore both originals.
          if(!exactComputeRead||!proof.states||!proof.ownership||!proof.native||!proof.preUI||
             !proof.encoding||!proof.projection||!proof.motion||!proof.externalFGOff||
             (!lateBound&&(!Device(d_.Get(),queue)||!Device(d_.Get(),fence)))||!Device(d_.Get(),list)||
             current.commandList!=list)return false;
          const UINT w=current.renderSize.width,h=current.renderSize.height;
          RenderPlan plan{};
          if(!PlanRender(w,h,plan)||!PlanOutput(plan,current.upscaleSize.width,current.upscaleSize.height)||
             (!extendedRender&&(w>1280||h>800||w%2||h%2))||
             !ColorTexture(d_.Get(),current.color,w,h,typedHalf,combinedRead)||
             !DepthTexture(d_.Get(),current.depth,w,h,planarDepth,combinedRead))return false;
          const bool havePrevious=previous_.color&&previous_.depth;
          const bool compatible=havePrevious&&(lateBound||Same(previous_.queue.Get(),queue))&&
             ColorTexture(d_.Get(),previous_.descriptor.color,w,h,typedHalf)&&
             DepthTexture(d_.Get(),previous_.descriptor.depth,w,h,planarDepth);
          auto action=PrivateHistory(havePrevious,compatible,previous_.native,nativeFrame,current.reset!=0,privateRecovery);
          if(action==HistoryAction::Deny)return false;
          capture=allocateHistory(current,queue,flags,nativeFrame,poolPrivate,historyReused,planarDepth);
          // Model-local reset on first use, lost history, or resolution change.
          // FSR receives current.reset unchanged. Copy initializes the private
          // snapshot before the shader reads it; never sample stale history.
          modelCurrent.reset=action==HistoryAction::Restart;
          prior=modelCurrent.reset?&capture.descriptor:&previous_.descriptor;
          previousFlags=modelCurrent.reset?flags:previous_.flags;
          proof.history=true;
       }
       if(!proof.history)return false;
       const auto& history=*prior;
       if(fsr316Motion&&(!ownedHistory||!Fsr316RawHistoryMotion(modelCurrent,history,flags,previousFlags,scaleX,scaleY,jitterX,jitterY)))return false;
       Parameters params{};
       if(!Prepare(d_.Get(),modelCurrent,history,list,proof,flags,previousFlags,true,scaleX,scaleY,jitterX,jitterY,params,typedHalf,true,extendedRender,typedHalfMotion,planarDepth,combinedRead))return false;
       const UINT W=params.width,H=params.height,pixels=W*H,lp=(W/2)*(H/2),size=lp*N;
       RenderPlan plan{};
       if(!PlanRender(W,H,plan)||!PlanOutput(plan,current.upscaleSize.width,current.upscaleSize.height)||(!extendedRender&&(W%2||H%2)))return false;
       auto* output=static_cast<ID3D12Resource*>(current.output.resource);
       if(!Device(d_.Get(),output)||(current.output.state!=FFX_API_RESOURCE_STATE_UNORDERED_ACCESS&&
          !(combinedRead&&current.output.state==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)))return false;
       const auto outputDesc=output->GetDesc();
       if(outputDesc.Dimension!=D3D12_RESOURCE_DIMENSION_TEXTURE2D||outputDesc.Width!=current.upscaleSize.width||outputDesc.Height!=current.upscaleSize.height||outputDesc.SampleDesc.Count!=1)return false;
       auto* color=static_cast<ID3D12Resource*>(current.color.resource);auto* depth=static_cast<ID3D12Resource*>(current.depth.resource);auto* motion=static_cast<ID3D12Resource*>(current.motionVectors.resource);
       auto* oldColor=static_cast<ID3D12Resource*>(history.color.resource);auto* oldDepth=static_cast<ID3D12Resource*>(history.depth.resource);
       const bool scratchReused=poolPrivate&&cached_.heap&&cachedW_==W&&cachedH_==H;
       Scratch s;
       if(scratchReused)s=cached_;
       else{
          cached_=Scratch{};cachedW_=cachedH_=0;
          const auto initial=poolPrivate?D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE:D3D12_RESOURCE_STATE_UNORDERED_ACCESS;
          s.packed=buffer((UINT64(lp)*Ch+UINT64(pixels)*4)*4,D3D12_HEAP_TYPE_DEFAULT,initial,true);
          s.work=buffer(UINT64(size)*2*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
          s.result=buffer(UINT64(pixels)*3*4,D3D12_HEAP_TYPE_DEFAULT,initial,true);
          D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;hd.NumDescriptors=14;hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
          Check(d_->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&s.heap)));s.stride=d_->GetDescriptorHandleIncrementSize(hd.Type);
       }
       D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;desc.Width=W;desc.Height=H;desc.DepthOrArraySize=1;desc.MipLevels=1;
       desc.Format=planarDepth?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R32G32B32A32_FLOAT;desc.SampleDesc.Count=1;desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
       s.color=resource(desc,D3D12_HEAP_TYPE_DEFAULT,poolPrivate?D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE:D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
       srvTex(s,color,0);srvTex(s,depth,1);srvTex(s,motion,2);srvTex(s,oldColor,3);srvTex(s,oldDepth,4);uav(s,s.packed.Get(),5);
       srvBuf(s,s.packed.Get(),6);srvBuf(s,weights_.Get(),7);uav(s,s.work.Get(),8);uav(s,s.result.Get(),9);
       srvTex(s,color,10);srvBuf(s,s.packed.Get(),11);srvBuf(s,s.result.Get(),12);
       D3D12_UNORDERED_ACCESS_VIEW_DESC u{};u.Format=desc.Format;u.ViewDimension=D3D12_UAV_DIMENSION_TEXTURE2D;d_->CreateUnorderedAccessView(s.color.Get(),nullptr,&u,s.cpu(13));
       auto next=current;next.color=ffxApiGetResourceDX12(s.color.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
       if(next.color.resource!=s.color.Get()||next.color.description.width!=W||next.color.description.height!=H||next.color.description.format!=(planarDepth?FFX_API_SURFACE_FORMAT_R16G16B16A16_FLOAT:FFX_API_SURFACE_FORMAT_R32G32B32A32_FLOAT))return false;
       std::vector<ComPtr<IUnknown>> deps;
       auto retain=[&](IUnknown* p){if(!p)throw std::runtime_error("missing dependency");ComPtr<IUnknown> ref=p;deps.push_back(ref);};
       for(auto* r:{color,depth,motion,oldColor,oldDepth,output,s.packed.Get(),s.work.Get(),s.result.Get(),s.color.Get(),weights_.Get()})retain(r);
       for(auto* r:{current.exposure.resource,current.reactive.resource,current.transparencyAndComposition.resource}){
          if(r){auto* resource=static_cast<ID3D12Resource*>(r);if(!Device(d_.Get(),resource))return false;retain(resource);}
       }
       retain(s.heap.Get());for(auto* p:{&pack_,&cnn_,&compose_}){retain(p->root.Get());retain(p->pso.Get());}
       if(ownedHistory){retain(capture.color.Get());retain(capture.depth.Get());}
       if(restore){
          for(const auto& r:*hostDependencies){if(!r)return false;retain(r.Get());}
          if(!restore->Retain(deps))return false;
       }
       if(measureCost){retain(costQueries_.Get());retain(costReadback_.Get());}
       // All fallible allocation and descriptor validation precede the first
       // GPU command. A denied reserve cannot partially modify the host list.
       if(lateBound){
          if(!late_.Reserve(d_.Get(),list,generation,nativeFrame,proof,deps))return false;
       }else if(!slot_.Reserve(d_.Get(),queue,list,fence,generation,nativeFrame,signal,proof,deps))return false;
       route_=selected;
       costReceipt_={};costPending_=measureCost;costFrequencyKnown_=false;
       costFrame_=nativeFrame;costGeneration_=generation;costFrequency_=costSubmissions_=0;
       if(measureCost)list->EndQuery(costQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0);
       if(ownedHistory){pending_=std::move(capture);spare_=Snapshot{};copyHistory(list,current,pending_,poolPrivate,planarDepth);}
       record(list,s,params,corrected,poolPrivate);
       if(measureCost){
          list->EndQuery(costQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);
          list->ResolveQueryData(costQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,2,costReadback_.Get(),0);
       }
       pooledPending_=poolPrivate;
       if(poolPrivate){cached_=s;cached_.color.Reset();cachedW_=W;cachedH_=H;}
       if(scratchReused)++reusedScratch_;
       if(historyReused)++reusedHistory_;
       candidate=next;return true;
    }catch(...){return false;}
 }
public:
 bool TryRecord(const ffxDispatchDescUpscale& current,const ffxDispatchDescUpscale& history,
    ID3D12GraphicsCommandList* list,ID3D12CommandQueue* queue,ID3D12Fence* fence,
    UINT64 generation,UINT64 nativeFrame,UINT64 signal,const Evidence& evidence,
    UINT flags,UINT previousFlags,float scaleX,float scaleY,float jitterX,float jitterY,
    bool ownerRestoreProof,bool typedHalf,bool corrected,ffxDispatchDescUpscale& candidate) noexcept{
    return TryRecordImpl(current,history,list,queue,fence,generation,nativeFrame,signal,evidence,flags,previousFlags,
      scaleX,scaleY,jitterX,jitterY,ownerRestoreProof,typedHalf,corrected,candidate,false,false);
 }
 bool TryRecordHistory(const ffxDispatchDescUpscale& current,
    ID3D12GraphicsCommandList* list,ID3D12CommandQueue* queue,ID3D12Fence* fence,
    UINT64 generation,UINT64 nativeFrame,UINT64 signal,const Evidence& evidence,
    UINT flags,float scaleX,float scaleY,float jitterX,float jitterY,
    bool ownerRestoreProof,bool exactComputeRead,bool typedHalf,bool corrected,ffxDispatchDescUpscale& candidate) noexcept{
    ffxDispatchDescUpscale empty{};
    return TryRecordImpl(current,empty,list,queue,fence,generation,nativeFrame,signal,evidence,flags,flags,
      scaleX,scaleY,jitterX,jitterY,ownerRestoreProof,typedHalf,corrected,candidate,true,exactComputeRead);
 }
 // Late-bound path: no queue/fence guess before recording. Completed
 // history is immutable and only promoted after Reset and actual queue fence.
 bool TryRecordHistoryLate(const ffxDispatchDescUpscale& current,
    ID3D12GraphicsCommandList* list,UINT64 generation,UINT64 nativeFrame,const Evidence& evidence,
    UINT flags,float scaleX,float scaleY,float jitterX,float jitterY,
    bool ownerRestoreProof,bool exactComputeRead,bool typedHalf,bool corrected,ffxDispatchDescUpscale& candidate) noexcept{
    ffxDispatchDescUpscale empty{};
    return TryRecordImpl(current,empty,list,nullptr,nullptr,generation,nativeFrame,0,evidence,flags,flags,
      scaleX,scaleY,jitterX,jitterY,ownerRestoreProof,typedHalf,corrected,candidate,true,exactComputeRead,true);
 }
 // Actual owner supplies a sealed state snapshot and all resources referenced
 // by its descriptor tables and root GPU addresses. The owner calls Replay
 // after FSR, before resuming its own commands; never claim automatic rollback.
 bool TryRecordHistoryLateRestorable(const ffxDispatchDescUpscale& current,
    ID3D12GraphicsCommandList* list,UINT64 generation,UINT64 nativeFrame,const Evidence& evidence,
    UINT flags,float scaleX,float scaleY,float jitterX,float jitterY,
    const HostRestore& restore,const std::vector<ComPtr<IUnknown>>& hostDependencies,
    bool exactComputeRead,bool typedHalf,bool corrected,ffxDispatchDescUpscale& candidate,
    bool privateRecovery=false,bool extendedRender=false,bool poolPrivate=false,bool typedHalfMotion=false,bool planarDepth=false,bool measureCost=false,bool fsr316Motion=false,bool combinedRead=false) noexcept{
    ffxDispatchDescUpscale empty{};
    return TryRecordImpl(current,empty,list,nullptr,nullptr,generation,nativeFrame,0,evidence,flags,flags,
      scaleX,scaleY,jitterX,jitterY,restore.Ready(list,generation),typedHalf,corrected,candidate,true,exactComputeRead,true,&restore,&hostDependencies,privateRecovery,extendedRender,poolPrivate,typedHalfMotion,planarDepth,measureCost,fsr316Motion,combinedRead);
 }
 bool LateClosed(ID3D12GraphicsCommandList* l,UINT64 generation,HRESULT hr) noexcept{return route_==Route::LateHistory&&late_.Closed(l,generation,hr);}
 bool LateExecuted(ID3D12CommandQueue* q,UINT count,ID3D12CommandList* const* batch,UINT64 generation) noexcept{
    if(route_!=Route::LateHistory||!late_.AfterExecute(q,count,batch,generation))return false;
    if(costPending_){
       UINT64 frequency=0;++costSubmissions_;
       costFrequencyKnown_=costSubmissions_==1&&q&&SUCCEEDED(q->GetTimestampFrequency(&frequency))&&frequency>0;
       costFrequency_=costFrequencyKnown_?frequency:0;
    }
    return true;
 }
 bool LateReset(ID3D12GraphicsCommandList* l,UINT64 generation,HRESULT hr) noexcept{return route_==Route::LateHistory&&late_.ResetObserved(l,generation,hr);}
 // Test/owner readiness only; no raw texture pointer escapes the recorder.
 bool HistoryReady(UINT64 native)const noexcept{return previous_.color&&previous_.depth&&previous_.native==native;}
 bool Submitted(ID3D12CommandQueue* q,ID3D12GraphicsCommandList* l,ID3D12Fence* f,UINT64 generation,UINT64 value,HRESULT hr){return slot_.Submitted(q,l,f,generation,value,hr);}
 bool Retire(){
    if(route_==Route::LateHistory){if(!late_.Retire())return false;}
    else if(!slot_.Retire())return false;
    if(costPending_)readCost();
    if(route_==Route::OwnedHistory||route_==Route::LateHistory){
       if(pooledPending_)spare_=std::move(previous_);else spare_=Snapshot{};
       previous_=std::move(pending_);pending_=Snapshot{};
    }
    return true;
 }
 ModelCostReceipt LastCost()const noexcept{return Busy()?ModelCostReceipt{}:costReceipt_;}
 UINT64 ReusedScratch()const noexcept{return reusedScratch_;}
 UINT64 ReusedHistory()const noexcept{return reusedHistory_;}
 bool Busy()const noexcept{return slot_.Busy()||late_.Busy();}
};
}
