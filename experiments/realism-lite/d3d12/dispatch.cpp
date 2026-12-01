// Standalone D3D12 compute verification. No injection or external game resources.
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_6.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <vector>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <cmath>
#include <limits>
#include <cstring>
#include <memory>
#include <algorithm>
#include "pipeline-factory.h"
#include "shadow-record.h"
#include "shadow-job.h"
#include "presentation-queue.h"
#ifdef REALISM_NATIVE_ONLY
#include "frame-runtime.h"
#include "fg-scene-handoff.h"
#else
#include "ffx-handoff.h"
#endif
#ifdef REALISM_FFX_PRESENT_FIXTURE
#include "ffx-present-bridge.h"
#endif
#ifdef REALISM_FFX_UI_FIXTURE
#include <ffx_framegeneration.h>
#include "FrameInterpolationSwapchainDX12_UiComposition.h"
#include "ffx-provider-scene.h"
#endif
using Microsoft::WRL::ComPtr;
static void check(HRESULT hr,const char* where){if(FAILED(hr))throw std::runtime_error(std::string(where)+" HRESULT "+std::to_string((unsigned)hr));}
#define OK(x) check((x),#x)
using Res=ComPtr<ID3D12Resource>;
struct Test{
 ComPtr<ID3D12Device> dev;ComPtr<ID3D12CommandQueue> queue;ComPtr<ID3D12CommandAllocator> alloc;
 ComPtr<ID3D12GraphicsCommandList> cmd;ComPtr<ID3D12Fence> fence;ComPtr<ID3D12RootSignature> root;
 ComPtr<ID3D12PipelineState> area,infer,composite,hdrArea,hdrComposite,consumer,scrgbPresentation;ComPtr<ID3D12DescriptorHeap> heap;
 UINT step=0;UINT64 signal=0;
 Test(){
  ComPtr<IDXGIFactory4> factory;OK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
  ComPtr<IDXGIAdapter> adapter;OK(factory->EnumWarpAdapter(IID_PPV_ARGS(&adapter)));
  OK(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&dev)));
  D3D12_COMMAND_QUEUE_DESC q{};q.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;OK(dev->CreateCommandQueue(&q,IID_PPV_ARGS(&queue)));
  OK(dev->CreateCommandAllocator(q.Type,IID_PPV_ARGS(&alloc)));
  OK(dev->CreateCommandList(0,q.Type,alloc.Get(),nullptr,IID_PPV_ARGS(&cmd)));OK(cmd->Close());
  OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
  D3D12_DESCRIPTOR_RANGE ranges[2]{};
  ranges[0].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;ranges[0].NumDescriptors=4;
  ranges[1].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV;ranges[1].NumDescriptors=1;
  D3D12_ROOT_PARAMETER params[3]{};
  for(int i=0;i<2;i++){params[i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;params[i].DescriptorTable.NumDescriptorRanges=1;params[i].DescriptorTable.pDescriptorRanges=&ranges[i];params[i].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;}
  params[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;params[2].Constants.Num32BitValues=8;params[2].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
  D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=params;
  ComPtr<ID3DBlob> sig,err;OK(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));OK(dev->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&root)));
  area=pipeline(L"area.hlsl");infer=pipeline(L"infer.hlsl");composite=pipeline(L"composite.hlsl");hdrArea=pipeline(L"hdr-area.hlsl");hdrComposite=pipeline(L"hdr-composite.hlsl");consumer=pipeline(L"handoff-consumer.hlsl");scrgbPresentation=pipeline(L"scrgb-presentation.hlsl");
  D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;hd.NumDescriptors=20;hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
  OK(dev->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&heap)));step=dev->GetDescriptorHandleIncrementSize(hd.Type);
 }
 ComPtr<ID3D12PipelineState> pipeline(const wchar_t* path,bool referenceArea=false,bool candidate=false){
  ComPtr<ID3DBlob> shader,err;
  D3D_SHADER_MACRO reference[]={{"REALISM_DISABLE_AREA_FAST","1"},{"REALISM_DISABLE_INFER_CACHE","1"},{nullptr,nullptr}};
  D3D_SHADER_MACRO axial[]={{"REALISM_CANDIDATE_AXIAL","1"},{nullptr,nullptr}};
  HRESULT hr=D3DCompileFromFile(path,candidate?axial:referenceArea?reference:nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_1",D3DCOMPILE_ENABLE_STRICTNESS|D3DCOMPILE_IEEE_STRICTNESS|((GetEnvironmentVariableW(L"DECKBILD_D3D12_DEBUG_SHADER",nullptr,0)>0)?D3DCOMPILE_SKIP_OPTIMIZATION:D3DCOMPILE_OPTIMIZATION_LEVEL3),0,&shader,&err);
  if(err)std::cerr.write((char*)err->GetBufferPointer(),err->GetBufferSize());check(hr,"D3DCompileFromFile");
  D3D12_COMPUTE_PIPELINE_STATE_DESC p{};p.pRootSignature=root.Get();p.CS={shader->GetBufferPointer(),shader->GetBufferSize()};
  ComPtr<ID3D12PipelineState> ps;OK(dev->CreateComputePipelineState(&p,IID_PPV_ARGS(&ps)));return ps;
 }
 Res resource(D3D12_RESOURCE_DESC d,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state){
  D3D12_HEAP_PROPERTIES h{};h.Type=type;h.CreationNodeMask=h.VisibleNodeMask=1;
  Res r;OK(dev->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&d,state,nullptr,IID_PPV_ARGS(&r)));return r;
 }
 Res buffer(UINT64 n,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state){
  D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=n;d.Height=1;d.DepthOrArraySize=1;d.MipLevels=1;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;return resource(d,type,state);
 }
 Res tex(UINT w,UINT h,DXGI_FORMAT fmt,D3D12_RESOURCE_STATES state,bool output){
  D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;d.Width=w;d.Height=h;d.DepthOrArraySize=1;d.MipLevels=1;d.Format=fmt;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_UNKNOWN;d.Flags=output?D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS:D3D12_RESOURCE_FLAG_NONE;return resource(d,D3D12_HEAP_TYPE_DEFAULT,state);
 }
 void transition(Res r,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after){
  D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=r.Get();b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;b.Transition.StateBefore=before;b.Transition.StateAfter=after;cmd->ResourceBarrier(1,&b);
 }
 struct Transfer{Res buf;D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,bytes=0;};
 Transfer transfer(Res r,bool up){
  Transfer t;auto d=r->GetDesc();dev->GetCopyableFootprints(&d,0,1,0,&t.fp,&t.rows,&t.rowBytes,&t.bytes);
  t.buf=buffer(t.bytes,up?D3D12_HEAP_TYPE_UPLOAD:D3D12_HEAP_TYPE_READBACK,up?D3D12_RESOURCE_STATE_GENERIC_READ:D3D12_RESOURCE_STATE_COPY_DEST);return t;
 }
 void copy(Res tex,const Transfer& t,bool up){
  D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=tex.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;b.pResource=t.buf.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;b.PlacedFootprint=t.fp;
  cmd->CopyTextureRegion(up?&a:&b,0,0,0,up?&b:&a,nullptr);
 }
 D3D12_CPU_DESCRIPTOR_HANDLE cpu(UINT n){auto h=heap->GetCPUDescriptorHandleForHeapStart();h.ptr+=SIZE_T(n)*step;return h;}
 D3D12_GPU_DESCRIPTOR_HANDLE gpu(UINT n){auto h=heap->GetGPUDescriptorHandleForHeapStart();h.ptr+=UINT64(n)*step;return h;}
 void srv(Res r,UINT n){
  D3D12_SHADER_RESOURCE_VIEW_DESC d{};d.Format=r->GetDesc().Format;d.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;d.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;d.Texture2D.MipLevels=1;dev->CreateShaderResourceView(r.Get(),&d,cpu(n));
 }
 void weightsSrv(Res r,UINT n){D3D12_SHADER_RESOURCE_VIEW_DESC d{};d.Format=DXGI_FORMAT_UNKNOWN;d.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;d.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;d.Buffer.NumElements=375;d.Buffer.StructureByteStride=4;dev->CreateShaderResourceView(r.Get(),&d,cpu(n));}
 void uav(Res r,UINT n){D3D12_UNORDERED_ACCESS_VIEW_DESC d{};d.Format=r->GetDesc().Format;d.ViewDimension=D3D12_UAV_DIMENSION_TEXTURE2D;dev->CreateUnorderedAccessView(r.Get(),nullptr,&d,cpu(n));}
 void dispatch(ID3D12PipelineState* p,UINT n,UINT w,UINT h,UINT enabled,UINT sdr,UINT mode=0,float strength=0,float exposure=1){
  cmd->SetPipelineState(p);cmd->SetComputeRootDescriptorTable(0,gpu(n));cmd->SetComputeRootDescriptorTable(1,gpu(n+4));UINT bits=0;memcpy(&bits,&strength,4);UINT expBits=0;memcpy(&expBits,&exposure,4);UINT settings[]={enabled,sdr,mode,bits,expBits,0,0,0};cmd->SetComputeRoot32BitConstants(2,8,settings,0);cmd->Dispatch((w+7)/8,(h+7)/8,1);
 }
 void finish(){
  OK(cmd->Close());ID3D12CommandList* list[]={cmd.Get()};queue->ExecuteCommandLists(1,list);OK(queue->Signal(fence.Get(),++signal));
  HANDLE e=CreateEventW(nullptr,FALSE,FALSE,nullptr);if(!e)throw std::runtime_error("CreateEvent");
  HRESULT hr=fence->SetEventOnCompletion(signal,e);if(FAILED(hr)){CloseHandle(e);check(hr,"fence");}
  DWORD wait=WaitForSingleObject(e,30000);CloseHandle(e);if(wait!=WAIT_OBJECT_0)throw std::runtime_error("GPU timeout");
  OK(dev->GetDeviceRemovedReason());
 }
 void save(const Transfer& t,const std::string& path){
  std::ofstream out(path,std::ios::binary);if(!out)throw std::runtime_error("open readback");
  void* ptr=nullptr;D3D12_RANGE read{0,SIZE_T(t.bytes)};OK(t.buf->Map(0,&read,&ptr));
  for(UINT y=0;y<t.rows;y++)out.write((char*)ptr+t.fp.Offset+UINT64(y)*t.fp.Footprint.RowPitch,t.rowBytes);
  D3D12_RANGE written{0,0};t.buf->Unmap(0,&written);if(!out)throw std::runtime_error("write readback");
 }
 void run(const std::vector<float>& pixels,const std::vector<float>& weights,UINT w,UINT h,UINT lw,UINT lh,UINT on,UINT sdr,float strength,const std::string& prefix,bool hdr=false,float exposure=1,bool scrgb=false){
  auto src=tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
  auto low=tex(lw,lh,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
  auto raw=tex(lw,lh,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
  auto mask=tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
  auto output=tex(w,h,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
  auto consumed=tex(w,h,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
  auto wb=buffer(1500,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);void* p=nullptr;D3D12_RANGE none{0,0};OK(wb->Map(0,&none,&p));memcpy(p,weights.data(),1500);wb->Unmap(0,nullptr);
  realism::InputContract contract{hdr?realism::Encoding::SceneLinear709PreExposed:realism::Encoding::SdrCode,on==1,true,true,true,true,exposure,strength,true,true,true,true,true,true};
  contract.encodingVerified=sdr==1;
  std::unique_ptr<realism::FrameSlot> slot;
  if(!scrgb&&realism::Eligible(contract)&&w<=lw*4&&h<=lh*4){
    auto ps=realism::CreateEmbeddedPipelines(dev.Get());
    if(std::memcmp(weights.data(),realism::embedded::model,1500)!=0)throw std::runtime_error("embedded model mismatch");
    slot=std::make_unique<realism::FrameSlot>(dev.Get(),ps,src.Get(),mask.Get(),w,h,lw,lh);
    low=slot->Low();raw=slot->Residual();output=slot->Output();
  }
  auto upload=transfer(src,true),maskUpload=transfer(mask,true),lrb=transfer(low,false),rrb=transfer(raw,false),orb=transfer(output,false),crb=transfer(consumed,false);
  OK(upload.buf->Map(0,&none,&p));
  for(UINT y=0;y<h;y++)memcpy((char*)p+upload.fp.Offset+UINT64(y)*upload.fp.Footprint.RowPitch,pixels.data()+size_t(y)*w*4,w*16);
  upload.buf->Unmap(0,nullptr);
  OK(maskUpload.buf->Map(0,&none,&p));
  for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
    float m=(x>=2&&x+2<w&&y>=2&&y+2<h)?1.f:0.f;
    float pixel[]={m,m,m,m};memcpy((char*)p+maskUpload.fp.Offset+UINT64(y)*maskUpload.fp.Footprint.RowPitch+x*16,pixel,16);
  }
  maskUpload.buf->Unmap(0,nullptr);
  // Fill all declared SRV slots, even unused ones, with valid descriptors.
  srv(src,0);weightsSrv(wb,1);srv(src,2);srv(src,3);uav(low,4);
  srv(low,5);weightsSrv(wb,6);srv(low,7);srv(low,8);uav(raw,9);
  srv(src,10);srv(low,11);srv(raw,12);srv(mask,13);uav(output,14);
  OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
  copy(src,upload,true);transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  copy(mask,maskUpload,true);transition(mask,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  if(slot&&sdr==1){
    // The real recorder must deny every unverified input, not just a JS mock.
    bool realism::InputContract::*flags[]={&realism::InputContract::enabled,&realism::InputContract::nativeFrame,
      &realism::InputContract::preUI,&realism::InputContract::binaryMask,&realism::InputContract::resourcesReadable,
      &realism::InputContract::orderVerified,&realism::InputContract::encodingVerified,&realism::InputContract::resourceStatesVerified,
      &realism::InputContract::lifetimeVerified,&realism::InputContract::adapterVerified,&realism::InputContract::geometryAligned};
    for(auto flag:flags){
      auto denied=contract;denied.*flag=false;
      if(slot->Record(cmd.Get(),denied)||!slot->Ready())throw std::runtime_error("invalid contract was recorded");
    }
    if(!slot->Record(cmd.Get(),contract)||slot->Ready()||slot->Record(cmd.Get(),contract))throw std::runtime_error("slot double record");
    transition(output,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(output,orb,false);
  }else{
    // Keep shader-level bypass cases in the legacy diagnostic path.
    ID3D12DescriptorHeap* heaps[]={heap.Get()};cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
    dispatch(hdr?hdrArea.Get():area.Get(),0,lw,lh,on,sdr,0,0,exposure);
  transition(low,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  dispatch(infer.Get(),5,lw,lh,on,sdr);
  transition(raw,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
  dispatch(scrgb?scrgbPresentation.Get():(hdr?hdrComposite.Get():composite.Get()),10,w,h,on,sdr,scrgb?3:2,strength,exposure);
    transition(output,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(output,orb,false);
  }
  transition(low,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(low,lrb,false);
  transition(raw,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(raw,rrb,false);
  if(slot&&sdr==1){
    // Diagnostic consumer restores the documented state before slot reuse.
    for(auto r:{low,raw,output})transition(r,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    finish();
    if(!slot->MarkSubmitted(fence.Get(),signal)||!slot->Ready())throw std::runtime_error("slot fence");
    // Record a second frame in the same slot without allocating any images or descriptors.
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
#ifdef REALISM_NATIVE_ONLY
    // Native engine stand-in: no FidelityFX headers, SDK, library, OptiScaler
    // or upscaler needed. Consume corrected scene texture directly.
    if(slot->CorrectedFor(cmd.Get(),src.Get()))throw std::runtime_error("stale native result");
    realism::FGAdmission fgGate;
    const auto queueToken=static_cast<uint64_t>(reinterpret_cast<uintptr_t>(queue.Get()));
    const auto sourceToken=static_cast<uint64_t>(reinterpret_cast<uintptr_t>(src.Get()));
    const auto provider=hdr?realism::FGProvider::FSRFG:realism::FGProvider::XeFG;
    if(!fgGate.Begin(1,provider,1,queueToken,true))throw std::runtime_error("FG context begin");
    realism::FGFrameEvidence e{provider,realism::FrameKind::Native,1,0,1,sourceToken,queueToken,true,true,true,true,true,true,true,true};
    realism::FGSceneHandoff fg(fgGate,*slot);
    auto wrong=e;wrong.kind=realism::FrameKind::Generated;
    if(fg.Record(cmd.Get(),src.Get(),mask.Get(),queue.Get(),wrong,contract)||
       fg.Record(cmd.Get(),mask.Get(),src.Get(),queue.Get(),e,contract)||
       fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e))
       throw std::runtime_error("invalid FG input accepted");
    if(!fg.Record(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e,contract))throw std::runtime_error("native FG slot reuse");
    wrong=e;wrong.frame++;
    if(fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),wrong)||
       fg.Take(nullptr,src.Get(),mask.Get(),queue.Get(),e)||
       fg.Take(cmd.Get(),src.Get(),src.Get(),queue.Get(),e))
       throw std::runtime_error("wrong FG consumer accepted");
    wrong=e;wrong.hudSeparated=false;
    if(fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),wrong))
        throw std::runtime_error("FG consumer lost HUD evidence");
    wrong=e;wrong.orderVerified=false;
    if(fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),wrong))
        throw std::runtime_error("FG consumer lost ordering evidence");
    auto* selected=fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e);
    if(!selected||selected!=slot->Output()||selected==src.Get()||
       fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e))
       throw std::runtime_error("FG result missing or duplicate");
#else
    // Real pinned SDK descriptor and resource factory, simulated consumer.
    ffxDispatchDescUpscale original{};
    original.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;
    original.commandList=cmd.Get();
    original.renderSize={w,h};original.upscaleSize={w*2,h*2};
    original.color=ffxApiGetResourceDX12(src.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
    original.output=ffxApiGetResourceDX12(consumed.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
    original.jitterOffset={.25f,-.5f};original.motionVectorScale={float(w),float(h)};
    original.preExposure=exposure;original.reset=true;original.cameraNear=.1f;
    original.frameTimeDelta=27.f;
    ffxDispatchDescUpscale candidate=original;
    if(realism::FfxCorrectedDispatch(original,candidate,*slot,cmd.Get(),true))
        throw std::runtime_error("stale color selected before recording");
    if(!slot->Record(cmd.Get(),contract))throw std::runtime_error("slot reuse");
    if(realism::FfxCorrectedDispatch(original,candidate,*slot,cmd.Get(),false))
        throw std::runtime_error("unsupported consumer accepted");
    auto wrong=original;wrong.renderSize.width++;
    if(realism::FfxCorrectedDispatch(wrong,candidate,*slot,cmd.Get(),true)||
       realism::FfxCorrectedDispatch(original,candidate,*slot,nullptr,true))
        throw std::runtime_error("mismatched handoff accepted");
    wrong=original;wrong.color.state=FFX_API_RESOURCE_STATE_COMMON;
    if(realism::FfxCorrectedDispatch(wrong,candidate,*slot,cmd.Get(),true))
        throw std::runtime_error("unknown state accepted");
    wrong=original;wrong.commandList=nullptr;
    if(realism::FfxCorrectedDispatch(wrong,candidate,*slot,cmd.Get(),true))
        throw std::runtime_error("wrong list accepted");
    ffxDispatchDescHeader extension{};wrong=original;wrong.header.pNext=&extension;
    if(realism::FfxCorrectedDispatch(wrong,candidate,*slot,cmd.Get(),true))
        throw std::runtime_error("unknown extension accepted");
    if(candidate.color.resource!=src.Get())throw std::runtime_error("rejected handoff changed original candidate");
    if(!realism::FfxCorrectedDispatch(original,candidate,*slot,cmd.Get(),true)||
       candidate.color.resource!=slot->Output()||
       candidate.color.description.format!=FFX_API_SURFACE_FORMAT_R16G16B16A16_FLOAT||
       candidate.color.state!=FFX_API_RESOURCE_STATE_COMPUTE_READ||
       original.color.resource!=src.Get()||candidate.output.resource!=original.output.resource||
       candidate.jitterOffset.x!=original.jitterOffset.x||candidate.jitterOffset.y!=original.jitterOffset.y||
       candidate.motionVectorScale.x!=original.motionVectorScale.x||
       candidate.upscaleSize.width!=original.upscaleSize.width||
       candidate.preExposure!=original.preExposure||candidate.reset!=original.reset||
       candidate.cameraNear!=original.cameraNear||candidate.frameTimeDelta!=original.frameTimeDelta)
        throw std::runtime_error("corrected FFX resource descriptor handoff failed");
    auto* selected=static_cast<ID3D12Resource*>(candidate.color.resource);
#endif
    for(UINT j=15;j<19;j++)srv(selected,j);uav(consumed,19);
    ID3D12DescriptorHeap* consumerHeaps[]={heap.Get()};
    cmd->SetDescriptorHeaps(1,consumerHeaps);cmd->SetComputeRootSignature(root.Get());
    dispatch(consumer.Get(),15,w,h,1,1);
    transition(consumed,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy(consumed,crb,false);
    for(auto r:{low,raw,output})transition(r,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy(low,lrb,false);copy(raw,rrb,false);copy(output,orb,false);
    for(auto r:{low,raw,output})transition(r,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    finish();
#ifdef REALISM_NATIVE_ONLY
    if(!fg.MarkSubmitted(fence.Get(),signal)||!slot->Ready()||
       fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e)||
       fg.Record(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e,contract))
       throw std::runtime_error("FG retirement or duplicate frame");
    if(slot->CorrectedFor(cmd.Get(),src.Get()))throw std::runtime_error("submitted native result reused");
    std::cout<<"fg_scene_handoff_verified=1 synthetic_consumer=1\n";
    // Two distinct sources and recorders in the same submission. The newer
    // native frame invalidates the older unconsumed reservation, but neither
    // recorder may recycle its allocation before the real queue fence.
    auto source2=tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
    auto pipelines2=realism::CreateEmbeddedPipelines(dev.Get());
    realism::FrameSlot slot2(dev.Get(),pipelines2,source2.Get(),mask.Get(),w,h,lw,lh);
    realism::FGSceneHandoff fg2(fgGate,slot2);
    auto read2=transfer(slot2.Output(),false);
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    copy(source2,upload,true);
    transition(source2,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    auto e1=e;e1.frame=1;
    auto e2=e;e2.frame=2;e2.resource=static_cast<uint64_t>(reinterpret_cast<uintptr_t>(source2.Get()));
    if(!fg.Record(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e1,contract)||
       !fg2.Record(cmd.Get(),source2.Get(),mask.Get(),queue.Get(),e2,contract))
        throw std::runtime_error("FG distinct resource recording");
    if(fg.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e1)||
       fg2.Take(cmd.Get(),src.Get(),mask.Get(),queue.Get(),e2)||
       fg2.Take(cmd.Get(),source2.Get(),mask.Get(),queue.Get(),e1))
        throw std::runtime_error("FG obsolete/cross-resource handoff");
    auto* out2=fg2.Take(cmd.Get(),source2.Get(),mask.Get(),queue.Get(),e2);
    if(!out2||out2!=slot2.Output()||out2==slot->Output())
        throw std::runtime_error("FG distinct output allocation");
    transition(out2,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy(out2,read2,false);
    transition(out2,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    OK(cmd->Close());
    ComPtr<ID3D12Fence> block;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&block)));
    OK(queue->Wait(block.Get(),1));
    ID3D12CommandList* batch[]={cmd.Get()};queue->ExecuteCommandLists(1,batch);
    const auto hr=queue->Signal(fence.Get(),++signal);
    bool marked=SUCCEEDED(hr)&&fg.MarkSubmitted(fence.Get(),signal)&&fg2.MarkSubmitted(fence.Get(),signal);
    const bool busy=marked&&!slot->Ready()&&!slot2.Ready()&&
        !fg2.Take(cmd.Get(),source2.Get(),mask.Get(),queue.Get(),e2);
    // Always release the artificial queue gate before reporting a failure.
    OK(block->Signal(1));OK(hr);
    HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    if(!event)throw std::runtime_error("FG gate event");
    const auto eventHr=fence->SetEventOnCompletion(signal,event);
    const auto waitResult=SUCCEEDED(eventHr)?WaitForSingleObject(event,30000):WAIT_FAILED;
    CloseHandle(event);OK(eventHr);
    if(waitResult!=WAIT_OBJECT_0||!busy||!slot->Ready()||!slot2.Ready())
        throw std::runtime_error("FG multi-resource retirement");
    // Same pixels in different resource identities must produce the same output.
    void* a0=nullptr;void* a2=nullptr;
    D3D12_RANGE r0{0,SIZE_T(orb.bytes)},r2{0,SIZE_T(read2.bytes)},nothing{0,0};
    OK(orb.buf->Map(0,&r0,&a0));OK(read2.buf->Map(0,&r2,&a2));
    bool identical2=orb.rowBytes==read2.rowBytes&&orb.rows==read2.rows;
    for(UINT y=0;y<orb.rows&&identical2;y++)
        identical2=std::memcmp(static_cast<char*>(a0)+orb.fp.Offset+UINT64(y)*orb.fp.Footprint.RowPitch,
            static_cast<char*>(a2)+read2.fp.Offset+UINT64(y)*read2.fp.Footprint.RowPitch,orb.rowBytes)==0;
    orb.buf->Unmap(0,&nothing);read2.buf->Unmap(0,&nothing);
    if(!identical2)throw std::runtime_error("FG resource rotation output drift");
    std::cout<<"fg_multi_resource_fence_verified=1 synthetic_consumer=1\n";

#else
    if(!slot->MarkSubmitted(fence.Get(),signal)||!slot->Ready())throw std::runtime_error("slot reuse fence");
    if(realism::FfxCorrectedDispatch(original,candidate,*slot,cmd.Get(),true))
        throw std::runtime_error("submitted slot reused as a color descriptor");
#endif
    save(crb,prefix+"-handoff.f16");
    std::cout<<"runtime_slot_reused=1 handoff_consumer_dispatched=1\n";
  }else finish();
  save(lrb,prefix+"-low.f16");save(rrb,prefix+"-raw.f16");save(orb,prefix+"-out.f16");
  if(!hdr&&on==1&&sdr==1&&strength==1.f&&w<=lw*4&&h<=lh*4&&lw==(w+3)/4&&lh==(h+3)/4){
    // Exercise the real read-only copy path on a synthetic PRESENT-state texture.
    // Includes invalid-pixel case: the same rejection rules must apply.
    realism::ShadowRecord shadow(dev.Get(),src->GetDesc());
    auto sl=transfer(shadow.Low(),false),sr=transfer(shadow.Residual(),false),pv=transfer(shadow.Preview(),false),unchanged=transfer(src,false);
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    transition(src,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_PRESENT);
    if(shadow.Record(cmd.Get(),src.Get(),false,true)||shadow.Record(cmd.Get(),src.Get(),true,false))
        throw std::runtime_error("unverified shadow source accepted");
    if(!shadow.Record(cmd.Get(),src.Get(),true,true,.35f)||shadow.Record(cmd.Get(),src.Get(),true,true))
        throw std::runtime_error("shadow one-shot failed");
    transition(shadow.Low(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(shadow.Low(),sl,false);
    transition(shadow.Residual(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(shadow.Residual(),sr,false);
    transition(shadow.Preview(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(shadow.Preview(),pv,false);
    transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(src,unchanged,false);
    transition(src,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);
    finish();
    void* original=nullptr;D3D12_RANGE bytes{0,SIZE_T(unchanged.bytes)};
    OK(unchanged.buf->Map(0,&bytes,&original));
    bool identical=true;
    for(UINT y=0;y<h;y++)if(std::memcmp((char*)original+unchanged.fp.Offset+UINT64(y)*unchanged.fp.Footprint.RowPitch,pixels.data()+size_t(y)*w*4,w*16)!=0)identical=false;
    D3D12_RANGE noneWritten{0,0};unchanged.buf->Unmap(0,&noneWritten);
    if(!identical)throw std::runtime_error("shadow modified source texture");
    save(sl,prefix+"-shadow-low.f16");save(sr,prefix+"-shadow-raw.f16");save(unchanged,prefix+"-shadow-source.f32");save(pv,prefix+"-shadow-preview.f16");
    // Real host-style queue submission, no output consumption or readback.
    realism::ShadowJob job(queue.Get(),src.Get());
    if(job.Submit(false,true)||job.Submit(true,false))throw std::runtime_error("unverified queue job accepted");
    if(!job.Submit(true,true)||!job.Signaled()||job.Submit(true,true))throw std::runtime_error("shadow job submission");
    // Test harness only: wait via our own marker on the same queue.
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));finish();
    if(!job.Poll()||!job.CompletedNormally())throw std::runtime_error("shadow job completion");
    std::cout<<"shadow_queue_job_verified=1\n";
    std::cout<<"shadow_dispatch_verified=1\n";
  }
 }
 void runPQ(const std::string& dir){
  constexpr UINT W=64,H=48;
  auto source=tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
  auto res=tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
  auto out=tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
  auto upload=transfer(source,true),ru=transfer(res,true),rb=transfer(out,false);
  auto encode=[](double n){
   const double m1=2610.0/16384,m2=2523.0/32,c1=3424.0/4096,c2=2413.0/128,c3=2392.0/128;
   double v=std::pow(n/10000.0,m1);
   return static_cast<float>(std::pow((c1+c2*v)/(1+c3*v),m2));
  };
  void* ptr=nullptr;D3D12_RANGE none{0,0};OK(upload.buf->Map(0,&none,&ptr));
  for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){
   float q[4]={encode(80),encode(120),encode(240),.5f};
   if(x>=32){q[0]=encode(300);q[1]=encode(400);q[2]=encode(500);}
   if(y>=36)q[0]=q[1]=q[2]=encode(1500);
   if(y>=44&&x<8)q[0]=q[1]=q[2]=0;
   if(y>=44&&x>=8&&x<16)q[0]=1.25f;
   std::memcpy(static_cast<char*>(ptr)+upload.fp.Offset+UINT64(y)*upload.fp.Footprint.RowPitch+x*16,q,16);
  }
  upload.buf->Unmap(0,nullptr);OK(ru.buf->Map(0,&none,&ptr));
  for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){
   float q[4]={x<32?.04f:-.04f,0,0,1};
   if(y<8)q[3]=0;
   if(y>=8&&y<12)q[0]=.5f;
   std::memcpy(static_cast<char*>(ptr)+ru.fp.Offset+UINT64(y)*ru.fp.Footprint.RowPitch+x*16,q,16);
  }
  ru.buf->Unmap(0,nullptr);
  auto ps=pipeline(L"pq-presentation.hlsl");
  for(int i=0;i<6;i++){
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   if(i){transition(source,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);transition(res,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);transition(out,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);}
   copy(source,upload,true);copy(res,ru,true);
   transition(source,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   transition(res,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   srv(source,0);srv(res,1);srv(source,2);srv(source,3);uav(out,4);
   ID3D12DescriptorHeap* heaps[]={heap.Get()};cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
   dispatch(ps.Get(),0,W,H,i!=1,i!=2,i==5?3:4,i==3?0.f:i==4?.35f:1.f);
   transition(out,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(out,rb,false);finish();
   save(rb,dir+"/pq"+std::to_string(i)+"-out.f32");
  }
  // Actual frozen neural model; separate intermediate textures and no synthetic residual.
  auto low=tex(W/4,H/4,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
  auto raw=tex(W/4,H/4,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
  auto lr=transfer(low,false),rr=transfer(raw,false);
  auto embedded=realism::CreateEmbeddedPipelines(dev.Get());
  auto pa=pipeline(L"pq-model-area.hlsl"),pc=pipeline(L"pq-model-presentation.hlsl");
  srv(source,0);srv(source,1);srv(source,2);srv(source,3);uav(low,4);
  srv(low,5);weightsSrv(embedded.weights,6);srv(low,7);srv(low,8);uav(raw,9);
  srv(source,10);srv(low,11);srv(raw,12);srv(source,13);uav(out,14);
  for(int i=0;i<3;i++){
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   if(i){transition(low,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);transition(raw,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);}
   transition(out,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   ID3D12DescriptorHeap* heaps[]={heap.Get()};cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
   dispatch(pa.Get(),0,W/4,H/4,1,i!=1,0,0,1);
   transition(low,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   dispatch(embedded.infer.Get(),5,W/4,H/4,1,i!=1);
   transition(raw,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   dispatch(pc.Get(),10,W,H,1,i!=1,4,i==2?.35f:1.f);
   transition(out,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(out,rb,false);
   transition(low,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(low,lr,false);
   transition(raw,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(raw,rr,false);finish();
   save(rb,dir+"/pqmodel"+std::to_string(i)+"-out.f32");
   save(lr,dir+"/pqmodel"+std::to_string(i)+"-low.f16");
   save(rr,dir+"/pqmodel"+std::to_string(i)+"-raw.f16");
  }
  std::cout<<"pq_model_cases_dispatched=3\n";
  std::cout<<"pq_presentation_cases_dispatched=6\n";
 }
#ifdef REALISM_FFX_PRESENT_FIXTURE
 void runFfxPresentFixture(const std::string& dir){
   constexpr UINT w=128,h=96;
   auto input=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,false);
   auto output=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_PRESENT,false);
   auto upload=transfer(input,true),rb=transfer(output,false);
   void* ptr=nullptr;D3D12_RANGE none{0,0};OK(upload.buf->Map(0,&none,&ptr));
   for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
       unsigned char q[4]={static_cast<unsigned char>(x<64?42:168),static_cast<unsigned char>(x<64?91:122),static_cast<unsigned char>(x<64?151:61),static_cast<unsigned char>(x%255)};
       std::memcpy(static_cast<char*>(ptr)+upload.fp.Offset+UINT64(y)*upload.fp.Footprint.RowPitch+x*4,q,4);
   }
   upload.buf->Unmap(0,nullptr);
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));copy(input,upload,true);
   transition(input,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();
   unsigned originalCalls=0;
   auto original=+[](ffxCallbackDescFrameGenerationPresent* p,void* context)->ffxReturnCode_t{
     ++*static_cast<unsigned*>(context);
     auto* list=static_cast<ID3D12GraphicsCommandList*>(p->commandList);
     auto* in=static_cast<ID3D12Resource*>(p->currentBackBuffer.resource);
     auto* out=static_cast<ID3D12Resource*>(p->outputSwapChainBuffer.resource);
     D3D12_RESOURCE_BARRIER b[2]{};
     for(auto& t:b){t.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;t.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;t.Transition.StateBefore=D3D12_RESOURCE_STATE_PRESENT;}
     b[0].Transition.pResource=in;b[0].Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_SOURCE;
     b[1].Transition.pResource=out;b[1].Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_DEST;
     list->ResourceBarrier(2,b);list->CopyResource(out,in);
     for(auto& t:b)std::swap(t.Transition.StateBefore,t.Transition.StateAfter);
     list->ResourceBarrier(2,b);return FFX_API_RETURN_OK;
   };
   realism::FfxPresentBridge bridge(dev.Get(),output->GetDesc(),realism::OutputEncoding::SDR,1);
   realism::FfxPresentEvidence ev{1,3,true,true,true,true,true};
   realism::FfxPresentBridge::Result previous{};
   for(unsigned i=0;i<6;i++){
     OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
     ffxCallbackDescFrameGenerationPresent p{};
     p.header.type=FFX_API_CALLBACK_DESC_TYPE_FRAMEGENERATION_PRESENT;p.device=dev.Get();p.commandList=cmd.Get();
     p.currentBackBuffer.resource=input.Get();p.currentBackBuffer.state=FFX_API_RESOURCE_STATE_PRESENT;
     p.outputSwapChainBuffer.resource=output.Get();p.outputSwapChainBuffer.state=FFX_API_RESOURCE_STATE_PRESENT;
     p.frameID=i/2;p.isGeneratedFrame=(i%2)==0;
     // Frames 0 and 1 have both generated and rendered callbacks. Frame 2
     // deliberately lacks completion evidence: original still runs, no work.
     auto e=ev;if(i>=4)e.postExecuteFenceVerified=false;
     auto result=bridge.Invoke(&p,original,&originalCalls,e);
     if(result.originalResult!=FFX_API_RETURN_OK||(i<4)!=(result.slot>=0))
         throw std::runtime_error("FFX present callback admission");
     if(result.slot>=0&&bridge.Retire())throw std::runtime_error("unsubmitted callback prematurely retired");
     transition(output,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(output,rb,false);
     transition(output,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
     if(result.slot>=0){
       if((previous.ticket&&bridge.MarkSubmitted(previous,cmd.Get(),fence.Get(),signal))||
          bridge.MarkSubmitted(result,nullptr,fence.Get(),signal)||
          !bridge.MarkSubmitted(result,cmd.Get(),fence.Get(),signal)||
          bridge.MarkSubmitted(result,cmd.Get(),fence.Get(),signal)||!bridge.Retire())
         throw std::runtime_error("FFX callback completion");
     }
     if(result.ticket)previous=result;
     save(rb,dir+"/ffx-present-"+std::to_string(i)+".rgba8");
   }
   if(originalCalls!=6||!bridge.Stopped())throw std::runtime_error("FFX original composition or fail closed");
   if(!bridge.Close())throw std::runtime_error("FFX close after retirement");
   // Two actual outstanding command lists and distinct output buffers.
   // Hold queue execution with a test-only fence to prove no early reuse.
   auto output2=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_PRESENT,false);
   ComPtr<ID3D12CommandAllocator> al[2];ComPtr<ID3D12GraphicsCommandList> ls[2];
   for(unsigned i=0;i<2;i++){
      OK(dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&al[i])));
      OK(dev->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,al[i].Get(),nullptr,IID_PPV_ARGS(&ls[i])));
   }
   realism::FfxPresentBridge async(dev.Get(),output->GetDesc(),realism::OutputEncoding::SDR,1);
   realism::FfxPresentBridge::Result tickets[2];
   unsigned asyncCalls=0;
   for(unsigned i=0;i<2;i++){
      ffxCallbackDescFrameGenerationPresent p{};
      p.header.type=FFX_API_CALLBACK_DESC_TYPE_FRAMEGENERATION_PRESENT;p.device=dev.Get();p.commandList=ls[i].Get();
      p.currentBackBuffer.resource=input.Get();p.currentBackBuffer.state=FFX_API_RESOURCE_STATE_PRESENT;
      p.outputSwapChainBuffer.resource=i?output2.Get():output.Get();p.outputSwapChainBuffer.state=FFX_API_RESOURCE_STATE_PRESENT;
      p.frameID=7;p.isGeneratedFrame=i==0;
      tickets[i]=async.Invoke(&p,original,&asyncCalls,ev);
      if(tickets[i].slot<0||!tickets[i].ticket)throw std::runtime_error("FFX async admission");
      OK(ls[i]->Close());
   }
   if(tickets[0].slot==tickets[1].slot||tickets[0].ticket==tickets[1].ticket||async.Retire())
       throw std::runtime_error("FFX async slots collided");
   ComPtr<ID3D12Fence> gate;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&gate)));
   OK(queue->Wait(gate.Get(),1));
   bool correct=true;
   for(unsigned i=0;i<2;i++){
      ID3D12CommandList* lists[]={ls[i].Get()};queue->ExecuteCommandLists(1,lists);
      const auto v=++signal;auto hr=queue->Signal(fence.Get(),v);
      correct=correct&&SUCCEEDED(hr)&&!async.MarkSubmitted(tickets[i],ls[1-i].Get(),fence.Get(),v)&&
          async.MarkSubmitted(tickets[i],ls[i].Get(),fence.Get(),v);
   }
   correct=correct&&!async.Retire()&&!async.Close();
   OK(gate->Signal(1));
   HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);if(!event)throw std::runtime_error("event");
   auto hr=fence->SetEventOnCompletion(signal,event);
   if(FAILED(hr)){CloseHandle(event);check(hr,"async fence");}
   auto wait=WaitForSingleObject(event,30000);CloseHandle(event);
   if(wait!=WAIT_OBJECT_0||!correct||!async.Close()||asyncCalls!=2)throw std::runtime_error("FFX async retirement");
   for(unsigned i=0;i<2;i++){
      auto src=i?output2:output;
      OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
      transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(src,rb,false);
      transition(src,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
      save(rb,dir+"/ffx-present-async-"+std::to_string(i)+".rgba8");
   }
   std::cout<<"ffx_present_callback_fixture=6 native_and_generated=1 original_preserved=1 actual_sdk_types=1 not_live_hook=1\n";
   std::cout<<"ffx_async_slots_verified=2 exact_ticket_list_and_fence=1 preallocated=1\n";
 }
#endif
#ifdef REALISM_FFX_UI_FIXTURE
 void runFfxProviderSession(const std::string& dir){
   constexpr UINT w=128,h=96;
   struct Cleanup {~Cleanup(){releaseUiBlitGpuResources();}} cleanup;
   auto real=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,false);
   auto generated=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,true);
   auto ui=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,false);
   auto od=real->GetDesc();od.Flags=D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
   Res outputs[]={resource(od,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_PRESENT),
                 resource(od,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_PRESENT)};
   auto realUp=transfer(real,true),genUp=transfer(generated,true),uiUp=transfer(ui,true);
   auto fill=[&](const Transfer& t,unsigned kind){
     void* ptr=nullptr;D3D12_RANGE none{0,0};OK(t.buf->Map(0,&none,&ptr));
     for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
       unsigned char q[4]={static_cast<unsigned char>(x<64?42+kind*4:168-kind*4),
                           static_cast<unsigned char>(x<64?91:122),static_cast<unsigned char>(x<64?151:61),255};
       if(kind==2){q[0]=210;q[1]=90;q[2]=35;q[3]=x<32?255:x<64?128:0;}
       memcpy(static_cast<char*>(ptr)+t.fp.Offset+UINT64(y)*t.fp.Footprint.RowPitch+x*4,q,4);
     }
     t.buf->Unmap(0,nullptr);
   };
   fill(realUp,0);fill(genUp,1);fill(uiUp,2);
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   copy(real,realUp,true);copy(generated,genUp,true);copy(ui,uiUp,true);
   transition(real,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
   transition(generated,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   transition(ui,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();
   auto make=[](ID3D12Resource* resource,UINT state){
     FfxApiResource r{};r.resource=resource;r.state=state;
     r.description.format=FFX_API_SURFACE_FORMAT_R8G8B8A8_UNORM;return r;
   };
   const auto realDesc=make(real.Get(),FFX_API_RESOURCE_STATE_PRESENT);
   const auto generatedDesc=make(generated.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
   const auto uiDesc=make(ui.Get(),FFX_API_RESOURCE_STATE_PRESENT);
   auto desc=[&](ID3D12GraphicsCommandList* l,unsigned kind,UINT64 id){
     ffxCallbackDescFrameGenerationPresent p{};
     p.header.type=FFX_API_CALLBACK_DESC_TYPE_FRAMEGENERATION_PRESENT;
     p.device=dev.Get();p.commandList=l;p.currentUI=uiDesc;
     p.currentBackBuffer=kind==0?generatedDesc:realDesc;
     p.outputSwapChainBuffer=make(outputs[kind].Get(),FFX_API_RESOURCE_STATE_PRESENT);
     p.frameID=id;p.isGeneratedFrame=kind==0;return p;
   };
   auto read=[&](unsigned kind,const std::string& n){
     auto r=outputs[kind];auto rb=transfer(r,false);
     OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
     transition(r,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(r,rb,false);
     transition(r,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();save(rb,dir+"/"+n+".rgba8");
   };
   // Establish the exact original output using the real AMD compositor.
   for(unsigned k=0;k<2;k++){
     OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));auto p=desc(cmd.Get(),k,0);
     if(ffxFrameInterpolationUiComposition(&p,nullptr)!=FFX_API_RETURN_OK)throw std::runtime_error("SDK baseline compositor");
     finish();read(k,"provider-base-"+std::to_string(k));
   }
   OK(SetEnvironmentVariableA("SteamAppId","292030")?S_OK:E_FAIL);
   OK(SetEnvironmentVariableA("DECKBILD_REALISM_FFX_SOURCE_EXPERIMENT","1")?S_OK:E_FAIL);
   realism::FfxProviderScene session;
   // The actual provider uses a separate fence whose values are presentIndex,
   // not the test upload/readback command serial.
   ComPtr<ID3D12Fence> composition;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&composition)));
   // Before explicit successful color confirmation, preserve original output.
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   auto unknown=desc(cmd.Get(),0,1);
   session.Color(DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709,E_FAIL);
   auto denied=session.Compose(&unknown,ffxFrameInterpolationUiComposition,nullptr,queue.Get(),composition.Get(),0,1,3,realDesc,generatedDesc,true);
   if(denied.ticket||denied.originalResult!=FFX_API_RETURN_OK)throw std::runtime_error("unverified provider color");
   finish();read(0,"provider-unverified");
   session.Color(DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709,S_OK);
   for(unsigned pair=0;pair<2;pair++){
     ComPtr<ID3D12CommandAllocator> al[2];ComPtr<ID3D12GraphicsCommandList> ls[2];
     realism::FfxProviderScene::Result result[2];
     for(unsigned k=0;k<2;k++){
       OK(dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&al[k])));
       OK(dev->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,al[k].Get(),nullptr,IID_PPV_ARGS(&ls[k])));
       auto p=desc(ls[k].Get(),k,pair+2);
       result[k]=session.Compose(&p,ffxFrameInterpolationUiComposition,nullptr,queue.Get(),composition.Get(),pair*2,pair*2+k+1,3,realDesc,generatedDesc,true);
       if(!result[k].ticket||result[k].originalResult!=FFX_API_RETURN_OK||
          p.currentBackBuffer.resource!=(k?real.Get():generated.Get()))
           throw std::runtime_error("provider pair scene admission");
       OK(ls[k]->Close());
     }
     ComPtr<ID3D12Fence> gate;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&gate)));
     OK(queue->Wait(gate.Get(),1));
     bool completed=true;
     for(unsigned k=0;k<2;k++){
       ID3D12CommandList* lists[]={ls[k].Get()};queue->ExecuteCommandLists(1,lists);
       const UINT64 index=pair*2+k+1;auto hr=queue->Signal(composition.Get(),index);
       completed=completed&&SUCCEEDED(hr)&&session.Complete(result[k].ticket,composition.Get(),index,hr);
     }
     OK(gate->Signal(1));
     // A normal readback on the same queue guarantees completion before
     // the next pair is admitted; both correction commands were in flight.
     for(unsigned k=0;k<2;k++)read(k,"provider-pair-"+std::to_string(pair)+"-"+std::to_string(k));
     if(!completed)throw std::runtime_error("actual provider completion");
   }
   // A bad scheduled pair (generated resource missing) must bypass the whole
   // first callback. The original AMD compositor still receives original input.
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   auto invalid=desc(cmd.Get(),0,4);
   auto bad=session.Compose(&invalid,ffxFrameInterpolationUiComposition,nullptr,queue.Get(),composition.Get(),4,5,3,realDesc,FfxApiResource{},true);
   if(bad.ticket||bad.originalResult!=FFX_API_RETURN_OK)throw std::runtime_error("invalid planned pair admitted");
   finish();read(0,"provider-bad-plan");
   if(!session.DrainBeforeFenceReset())throw std::runtime_error("provider drain");
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   auto after=desc(cmd.Get(),1,5);
   auto closed=session.Compose(&after,ffxFrameInterpolationUiComposition,nullptr,queue.Get(),composition.Get(),0,1,1,realDesc,FfxApiResource{},true);
   if(closed.ticket||closed.originalResult!=FFX_API_RETURN_OK)throw std::runtime_error("closed provider revived");
   finish();read(1,"provider-closed");
   SetEnvironmentVariableA("DECKBILD_REALISM_FFX_SOURCE_EXPERIMENT",nullptr);
   std::cout<<"ffx_provider_session_actual_compositor_pairs=2 provider_fence=1 generated_uav=1 invalid_pair_bypass=1 drain=1 not_live_hook=1\n";
 }
 void runFfxUiFixture(const std::string& dir){
   constexpr UINT w=128,h=96;
   struct Cleanup {~Cleanup(){releaseUiBlitGpuResources();}} cleanup;
   auto input=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,true);
   auto ui=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,false);
   auto corrected=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_PRESENT,false);
   auto od=input->GetDesc();od.Flags=D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
   auto output=resource(od,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_PRESENT);
   auto sceneUp=transfer(input,true),uiUp=transfer(ui,true),rb=transfer(output,false),sceneRead=transfer(input,false);
   auto fill=[&](const Transfer& t,bool overlay,bool premul,bool generated){
      void* ptr=nullptr;D3D12_RANGE none{0,0};OK(t.buf->Map(0,&none,&ptr));
      for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
          // Different genuine test inputs for each frame kind; same UI.
          unsigned char q[4]={static_cast<unsigned char>(x<64?42+generated*4:168-generated*4),
            static_cast<unsigned char>(x<64?91:122),static_cast<unsigned char>(x<64?151:61),255};
          if(overlay){
             const unsigned alpha=x<32?255:x<64?128:0;
             const unsigned colors[]={210,90,35};
             for(unsigned k=0;k<3;k++)q[k]=static_cast<unsigned char>(premul?(colors[k]*alpha+127)/255:colors[k]);
             q[3]=static_cast<unsigned char>(alpha);
          }
          std::memcpy(static_cast<char*>(ptr)+t.fp.Offset+UINT64(y)*t.fp.Footprint.RowPitch+x*4,q,4);
      }
      t.buf->Unmap(0,nullptr);
   };
   realism::ShadowRecord recorder(dev.Get(),input->GetDesc(),true,false,false,true);
   bool first=true;
   D3D12_RESOURCE_STATES priorState=D3D12_RESOURCE_STATE_COPY_DEST;
   for(unsigned mode=0;mode<4;mode++){
      const bool premul=mode>=2,generated=mode%2;
      const auto sceneState=generated?D3D12_RESOURCE_STATE_UNORDERED_ACCESS:D3D12_RESOURCE_STATE_PRESENT;
      fill(sceneUp,false,false,generated);fill(uiUp,true,premul,generated);
      OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
      if(!first){transition(input,priorState,D3D12_RESOURCE_STATE_COPY_DEST);
                 transition(ui,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);}
      copy(input,sceneUp,true);copy(ui,uiUp,true);
      transition(input,D3D12_RESOURCE_STATE_COPY_DEST,sceneState);priorState=sceneState;
      transition(ui,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();first=false;
      for(unsigned on=0;on<2;on++){
         OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
         ffxCallbackDescFrameGenerationPresent p{};
         p.header.type=FFX_API_CALLBACK_DESC_TYPE_FRAMEGENERATION_PRESENT;
         ffxCallbackDescFrameGenerationPresentPremulAlpha ext{};
         ext.header.type=FFX_API_CALLBACK_DESC_TYPE_FRAMEGENERATION_PRESENT_PREMUL_ALPHA;ext.usePremulAlpha=premul;
         p.header.pNext=&ext.header;p.device=dev.Get();p.commandList=cmd.Get();
         p.currentBackBuffer.resource=input.Get();p.currentBackBuffer.state=generated?FFX_API_RESOURCE_STATE_UNORDERED_ACCESS:FFX_API_RESOURCE_STATE_PRESENT;
         p.currentBackBuffer.description.format=FFX_API_SURFACE_FORMAT_R8G8B8A8_UNORM;
         p.currentUI.resource=ui.Get();p.currentUI.state=FFX_API_RESOURCE_STATE_PRESENT;
         p.currentUI.description.format=FFX_API_SURFACE_FORMAT_R8G8B8A8_UNORM;
         p.outputSwapChainBuffer.resource=output.Get();p.outputSwapChainBuffer.state=FFX_API_RESOURCE_STATE_PRESENT;
         p.outputSwapChainBuffer.description.format=FFX_API_SURFACE_FORMAT_R8G8B8A8_UNORM;
         p.frameID=mode/2;p.isGeneratedFrame=generated;
         if(on){
             if(recorder.RecordSceneCopy(cmd.Get(),input.Get(),input.Get(),true,true,1.f))
                 throw std::runtime_error("aliased scene copy admitted");
             if(!recorder.RecordSceneCopy(cmd.Get(),input.Get(),corrected.Get(),true,true,1.f,false,false,sceneState))
                 throw std::runtime_error("scene correction copy not recorded");
         }
         // Only the local descriptor changes; the SDK UI compositor and
         // premultiplied-alpha extension remain entirely unmodified.
         auto forwarded=p;
         if(on){forwarded.currentBackBuffer.resource=corrected.Get();forwarded.currentBackBuffer.state=FFX_API_RESOURCE_STATE_PRESENT;}
         if(ffxFrameInterpolationUiComposition(&forwarded,nullptr)!=FFX_API_RETURN_OK)
             throw std::runtime_error("original AMD UI compositor failed");
         if(p.currentBackBuffer.resource!=input.Get()||p.header.pNext!=&ext.header)
             throw std::runtime_error("original descriptor mutated");
         transition(output,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(output,rb,false);
         transition(output,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);
         transition(input,sceneState,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(input,sceneRead,false);
         transition(input,D3D12_RESOURCE_STATE_COPY_SOURCE,sceneState);finish();
         if(on&&!recorder.RecycleAfterCompletion(fence.Get(),signal))throw std::runtime_error("pre-UI scene retirement");
         auto tag=std::to_string(mode)+"-"+std::to_string(on);
         save(rb,dir+"/ffx-ui-"+tag+".rgba8");save(sceneRead,dir+"/ffx-scene-"+tag+".rgba8");
      }
   }
   std::cout<<"ffx_original_ui_compositor_cases=8 premul_and_straight=1 separate_scene_copy=1 sdk_source=1 generated_uav_state_restored=1 not_live_hook=1\n";
 }
#endif
 void runPQ10Queue(const std::string& dir,bool hdrFixture=false,bool hdrDirect=false){
  constexpr UINT W=64,H=48;
  D3D12_FEATURE_DATA_FORMAT_SUPPORT support{DXGI_FORMAT_R10G10B10A2_UNORM};
  OK(dev->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)));
  if(!(support.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE)){
   std::ofstream marker(dir+"/pq10-skipped.txt");marker<<"typed UAV store unsupported";
   std::cout<<"pq10_queue_skipped=typed_uav_store_unsupported\n";return;
  }
  auto source=tex(W,H,support.Format,D3D12_RESOURCE_STATE_COPY_DEST,false);
  auto upload=transfer(source,true),rb=transfer(source,false);
  auto enc=[](double n){
   const double m1=2610.0/16384,m2=2523.0/32,c1=3424.0/4096,c2=2413.0/128,c3=2392.0/128;
   double v=std::pow(n/10000.0,m1);
   return static_cast<uint32_t>(std::lround(1023*std::pow((c1+c2*v)/(1+c3*v),m2)));
  };
  void* ptr=nullptr;D3D12_RANGE none{0,0};OK(upload.buf->Map(0,&none,&ptr));
  for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){
   uint32_t r=enc(80),g=enc(120),b=enc(240);
   if(x>=32){r=enc(300);g=enc(400);b=enc(500);}
   if(y>=36)r=g=b=enc(1500);
   if(y>=44&&x<8)r=g=b=0;
   if(y>=44&&x>=8&&x<16){r=1023;g=b=0;}
   uint32_t q=r|(g<<10)|(b<<20)|((x%4)<<30);
   std::memcpy(static_cast<char*>(ptr)+upload.fp.Offset+UINT64(y)*upload.fp.Footprint.RowPitch+x*4,&q,4);
  }
  upload.buf->Unmap(0,nullptr);
  bool rejected=false;try{realism::PresentationQueue wrong(queue.Get(),source->GetDesc());}
  catch(const std::invalid_argument&){rejected=true;}
  if(!rejected)throw std::runtime_error("PQ10 accepted as SDR");
  realism::PresentationQueue output(queue.Get(),source->GetDesc(),false,true,false,false,hdrFixture,hdrDirect);
  for(int i=0;i<5;i++){
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   if(i)transition(source,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
   copy(source,upload,true);transition(source,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();
   realism::PresentationPermit permit{};
   permit.enabled=i!=1;permit.outputAuthorized=true;permit.presentStateVerified=true;
   permit.pqCodeVerified=i!=2;permit.queueOrderVerified=true;permit.hudPolicyAccepted=true;
   permit.nativeFrameOrderVerified=true;permit.strength=i==3?0.f:i==4?.35f:1.f;
   auto wrong=permit;wrong.sdrCodeVerified=true;
   if(output.Submit(source.Get(),wrong)!=realism::PresentationResult::Bypass)
     throw std::runtime_error("mixed SDR/PQ permit accepted");
   wrong=permit;wrong.scrgbCodeVerified=true;
   if(output.Submit(source.Get(),wrong)!=realism::PresentationResult::Bypass)
     throw std::runtime_error("mixed scRGB/PQ permit accepted");
   auto result=output.Submit(source.Get(),permit);
   if(result!=((i==0||i==4)?realism::PresentationResult::Submitted:realism::PresentationResult::Bypass))
     throw std::runtime_error("PQ10 presentation permit mismatch");
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   transition(source,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);
   copy(source,rb,false);transition(source,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
   if(!output.Retire()||output.Pending()||output.Failed())throw std::runtime_error("PQ10 retirement");
   save(rb,dir+"/pq10-"+std::to_string(i)+".u32");
  }
  std::cout<<"pq10_queue_copyback_cases=5\n";
 }
 // Controlled shader-only A/B measurement. WARP results are diagnostics,
 // never a proxy for RDNA2 hardware or a release-performance gate.
#ifdef REALISM_INCLUDE_AXIAL_CANDIDATE
 void runCandidateCopyback(const std::string& dir){
  constexpr UINT w=256,h=160;
  for(unsigned i=0;i<4;i++){
    std::vector<unsigned char> bytes(w*h*4);
    std::ifstream in(dir+"/source8-"+std::to_string(i)+".rgba8",std::ios::binary);
    in.read(reinterpret_cast<char*>(bytes.data()),bytes.size());
    if(!in||in.peek()!=EOF)throw std::runtime_error("candidate RGBA8 input size");
    auto src=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_PRESENT,false);
    auto up=transfer(src,true),rb=transfer(src,false);
    void* ptr=nullptr;D3D12_RANGE none{0,0};OK(up.buf->Map(0,&none,&ptr));
    for(UINT y=0;y<h;y++)memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch,bytes.data()+size_t(y)*w*4,w*4);
    up.buf->Unmap(0,nullptr);
    auto format=src->GetDesc();
    realism::PresentationQueue preview(queue.Get(),format,false,false,true,true);
    auto upload=[&](){
      OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
      transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);copy(src,up,true);
      transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();
    };
    auto read=[&](const std::string& name){
      OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
      transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(src,rb,false);
      transition(src,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
      save(rb,dir+"/"+name+"-"+std::to_string(i)+".rgba8");
    };
    upload();
    realism::PresentationPermit permit{false,true,true,true,true,true,true,1.f};
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Bypass)throw std::runtime_error("candidate disable");
    read("copyback-off");
    permit.enabled=true;
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Submitted)throw std::runtime_error("candidate submit");
    read("copyback-on");
    if(!preview.Retire()||preview.Failed())throw std::runtime_error("candidate retire");
    upload();permit.sdrCodeVerified=false;permit.scrgbCodeVerified=true;
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Bypass)throw std::runtime_error("candidate wrong encoding");
    read("copyback-denied");
  }
  std::cout<<"candidate_rgba8_copyback_cases=4 explicit_opt_in=1\n";
 }
#endif
 void runCandidate(const std::vector<float>& weights,const std::string& dir){
  auto ci=pipeline(L"infer.hlsl",false,true);
  auto cp=pipeline(L"presentation-preview.hlsl",false,true);
  constexpr UINT w=256,h=160,lw=w/4,lh=h/4;
  for(unsigned i=0;i<4;i++){
    std::vector<float> pixels(w*h*4);
    std::ifstream in(dir+"/source-"+std::to_string(i)+".f32",std::ios::binary);
    in.read(reinterpret_cast<char*>(pixels.data()),pixels.size()*4);
    if(!in||in.peek()!=EOF)throw std::runtime_error("candidate source size");
    auto src=tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
    auto low=tex(lw,lh,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto raw=tex(lw,lh,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto out=tex(w,h,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto wb=buffer(1500,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    auto up=transfer(src,true), rb=transfer(out,false);
    void* ptr=nullptr;D3D12_RANGE none{0,0};OK(wb->Map(0,&none,&ptr));
    memcpy(ptr,weights.data(),1500);wb->Unmap(0,nullptr);
    OK(up.buf->Map(0,&none,&ptr));
    for(UINT y=0;y<h;y++)memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch,pixels.data()+size_t(y)*w*4,w*16);
    up.buf->Unmap(0,nullptr);
    for(UINT j=0;j<4;j++)srv(src,j);uav(low,4);
    srv(low,5);weightsSrv(wb,6);srv(low,7);srv(low,8);uav(raw,9);
    srv(src,10);srv(low,11);srv(raw,12);srv(src,13);uav(out,14);
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    copy(src,up,true);transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    ID3D12DescriptorHeap* heaps[]={heap.Get()};cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
    dispatch(area.Get(),0,lw,lh,1,1);
    transition(low,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    dispatch(ci.Get(),5,lw,lh,1,1);
    transition(raw,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    dispatch(cp.Get(),10,w,h,1,1,0,1.f);
    transition(out,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy(out,rb,false);finish();save(rb,dir+"/actual-"+std::to_string(i)+".f16");
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    transition(out,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
    cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
    dispatch(cp.Get(),10,w,h,0,1,0,1.f);
    transition(out,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy(out,rb,false);finish();save(rb,dir+"/off-"+std::to_string(i)+".f16");
  }
  std::cout<<"candidate_axial_warp_cases=4 runtime_unchanged=1\n";
 }
 void runInferBenchmark(const std::vector<float>& weights){
  UINT64 frequency=0;
  if(FAILED(queue->GetTimestampFrequency(&frequency))||!frequency){
    std::cout<<"infer_benchmark_skipped=timestamp_unsupported\n";return;
  }
  constexpr UINT pairs=4,queries=pairs*4;
  D3D12_QUERY_HEAP_DESC q{};q.Type=D3D12_QUERY_HEAP_TYPE_TIMESTAMP;q.Count=queries;
  ComPtr<ID3D12QueryHeap> times;OK(dev->CreateQueryHeap(&q,IID_PPV_ARGS(&times)));
  auto read=buffer(queries*8,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
  auto reference=pipeline(L"infer.hlsl",true);
  const UINT dims[][2]={{320,200},{400,225},{480,270}};
  for(auto& d:dims){
    const UINT w=d[0],h=d[1];
    auto src=tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
    auto a=tex(w,h,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto b=tex(w,h,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto up=transfer(src,true);
    auto wb=buffer(1500,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    void* ptr=nullptr;D3D12_RANGE none{0,0};OK(wb->Map(0,&none,&ptr));
    memcpy(ptr,weights.data(),1500);wb->Unmap(0,nullptr);
    OK(up.buf->Map(0,&none,&ptr));
    for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
      float q[4]={float((x*13+y*7)%97)/96.f,float((x+y)%11)/10.f,.4f,1.f};
      std::memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch+x*16,q,16);
    }
    up.buf->Unmap(0,nullptr);
    for(UINT i=0;i<4;i++){srv(src,i);srv(src,i+5);}
    weightsSrv(wb,1);weightsSrv(wb,6);uav(a,4);uav(b,9);
    auto uavBarrier=[&](ID3D12Resource* resource){
      D3D12_RESOURCE_BARRIER v{};v.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV;v.UAV.pResource=resource;
      cmd->ResourceBarrier(1,&v);
    };
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    copy(src,up,true);transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    ID3D12DescriptorHeap* heaps[]={heap.Get()};cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
    // Warm up both shaders before recording the timed batch.
    dispatch(reference.Get(),5,w,h,1,1);uavBarrier(b.Get());
    dispatch(infer.Get(),0,w,h,1,1);uavBarrier(a.Get());finish();
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
    for(UINT i=0;i<pairs;i++)for(UINT j=0;j<2;j++){
      const bool optimized=((i+j)&1)!=0;
      const UINT index=(i*2+j)*2;
      cmd->EndQuery(times.Get(),D3D12_QUERY_TYPE_TIMESTAMP,index);
      dispatch(optimized?infer.Get():reference.Get(),optimized?0:5,w,h,1,1);
      uavBarrier(optimized?a.Get():b.Get());
      cmd->EndQuery(times.Get(),D3D12_QUERY_TYPE_TIMESTAMP,index+1);
    }
    cmd->ResolveQueryData(times.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0,queries,read.Get(),0);finish();
    D3D12_RANGE range{0,queries*8};OK(read->Map(0,&range,&ptr));
    UINT64 ticks[queries]{};memcpy(ticks,ptr,sizeof(ticks));read->Unmap(0,&none);
    std::vector<double> base,fast;
    for(UINT i=0;i<pairs;i++)for(UINT j=0;j<2;j++){
      const UINT index=(i*2+j)*2;
      if(ticks[index+1]<ticks[index])throw std::runtime_error("invalid inference timestamps");
      double ms=double(ticks[index+1]-ticks[index])*1000.0/double(frequency);
      if(!std::isfinite(ms)||ms<0)throw std::runtime_error("invalid inference duration");
      (((i+j)&1)?fast:base).push_back(ms);
    }
    auto median=[](std::vector<double>& v){std::sort(v.begin(),v.end());return (v[1]+v[2])*.5;};
    std::cout<<"infer_ab_benchmark width="<<w<<" height="<<h<<" pairs="<<pairs
             <<" reference_median_ms="<<median(base)<<" cached_median_ms="<<median(fast)
             <<" software_warp=1 shader_only=1\n";
  }
 }
 void runInferParity(const std::vector<float>& weights){
  auto reference=pipeline(L"infer.hlsl",true);
  unsigned tested=0;
  // Partial tiles, a full workgroup, and multi-workgroup dispatch.
  const UINT dims[][2]={{1,1},{8,8},{17,13},{64,48}};
  for(auto& d:dims)for(unsigned mode=0;mode<5;mode++){
    const UINT w=d[0],h=d[1];
    auto src=tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
    auto a=tex(w,h,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto b=tex(w,h,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto up=transfer(src,true),ra=transfer(a,false),rb=transfer(b,false);
    auto wb=buffer(1500,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
    void* ptr=nullptr;D3D12_RANGE none{0,0};OK(wb->Map(0,&none,&ptr));
    memcpy(ptr,weights.data(),1500);wb->Unmap(0,nullptr);
    OK(up.buf->Map(0,&none,&ptr));
    for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
      float q[4]={float((x*13+y*7)%97)/96.f,float((x+y)%11)/10.f,.4f,1.f};
      if(mode==1&&x==w/2&&y==h/2)q[0]=std::numeric_limits<float>::quiet_NaN();
      if(mode==1&&x==0&&y==0)q[1]=-1;
      std::memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch+x*16,q,16);
    }
    up.buf->Unmap(0,nullptr);
    for(UINT i=0;i<4;i++){srv(src,i);srv(src,i+5);}
    weightsSrv(wb,1);weightsSrv(wb,6);
    if(mode==4){
      D3D12_SHADER_RESOURCE_VIEW_DESC view{};view.Format=DXGI_FORMAT_UNKNOWN;
      view.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;view.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
      view.Buffer.NumElements=374;view.Buffer.StructureByteStride=4;
      dev->CreateShaderResourceView(wb.Get(),&view,cpu(1));
      dev->CreateShaderResourceView(wb.Get(),&view,cpu(6));
    }
    uav(a,4);uav(b,9);
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    copy(src,up,true);transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    ID3D12DescriptorHeap* heaps[]={heap.Get()};cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
    dispatch(infer.Get(),0,w,h,mode!=2,mode!=3);
    dispatch(reference.Get(),5,w,h,mode!=2,mode!=3);
    transition(a,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    transition(b,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy(a,ra,false);copy(b,rb,false);finish();
    void* pa=nullptr;void* pb=nullptr;D3D12_RANGE r1{0,SIZE_T(ra.bytes)},r2{0,SIZE_T(rb.bytes)};
    OK(ra.buf->Map(0,&r1,&pa));OK(rb.buf->Map(0,&r2,&pb));
    bool identical=true;
    for(UINT y=0;y<h&&identical;y++)identical=std::memcmp(
      static_cast<char*>(pa)+ra.fp.Offset+UINT64(y)*ra.fp.Footprint.RowPitch,
      static_cast<char*>(pb)+rb.fp.Offset+UINT64(y)*rb.fp.Footprint.RowPitch,w*8)==0;
    ra.buf->Unmap(0,&none);rb.buf->Unmap(0,&none);
    if(!identical)throw std::runtime_error("infer cache differs: "+std::to_string(w)+"x"+std::to_string(h)+" mode="+std::to_string(mode));
    ++tested;
  }
  std::cout<<"infer_cache_reference_byte_exact="<<tested<<"\n";
 }
 void runAreaParity(){
  const wchar_t* shaders[]={L"area.hlsl",L"hdr-area.hlsl",L"pq-model-area.hlsl"};
  unsigned tested=0;
  for(unsigned mode=0;mode<3;mode++){
   auto optimized=pipeline(shaders[mode]),reference=pipeline(shaders[mode],true);
   for(unsigned odd=0;odd<2;odd++)for(unsigned invalid=0;invalid<2;invalid++){
    const UINT w=64+odd,h=48+odd,lw=(w+3)/4,lh=(h+3)/4;
    auto src=tex(w,h,DXGI_FORMAT_R32G32B32A32_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
    auto a=tex(lw,lh,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto b=tex(lw,lh,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
    auto up=transfer(src,true),ra=transfer(a,false),rb=transfer(b,false);
    void* ptr=nullptr;D3D12_RANGE none{0,0};OK(up.buf->Map(0,&none,&ptr));
    for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
     float v=float((x*13+y*7)%97)/96.f;
     float q[4]={v,.2f+.6f*v,.1f+.7f*v,1.f};
     if(mode==1){q[0]*=8;q[1]*=4;q[2]*=2;}
     if(mode==2)q[0]=q[1]=q[2]=.35f+.3f*v;
     if(invalid&&x==9&&y==11)q[0]=std::numeric_limits<float>::quiet_NaN();
     if(invalid&&x==24&&y==21)q[1]=-1;
     std::memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch+x*16,q,16);
    }
    up.buf->Unmap(0,nullptr);
    for(UINT i=0;i<4;i++){srv(src,i);srv(src,i+5);}
    uav(a,4);uav(b,9);
    OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
    copy(src,up,true);transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    ID3D12DescriptorHeap* heaps[]={heap.Get()};cmd->SetDescriptorHeaps(1,heaps);cmd->SetComputeRootSignature(root.Get());
    dispatch(optimized.Get(),0,lw,lh,1,1,0,0,1.f);
    dispatch(reference.Get(),5,lw,lh,1,1,0,0,1.f);
    transition(a,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    transition(b,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
    copy(a,ra,false);copy(b,rb,false);finish();
    void* pa=nullptr;void* pb=nullptr;D3D12_RANGE r1{0,SIZE_T(ra.bytes)},r2{0,SIZE_T(rb.bytes)};
    OK(ra.buf->Map(0,&r1,&pa));OK(rb.buf->Map(0,&r2,&pb));
    bool identical=true;
    for(UINT y=0;y<lh&&identical;y++)identical=std::memcmp(
      static_cast<char*>(pa)+ra.fp.Offset+UINT64(y)*ra.fp.Footprint.RowPitch,
      static_cast<char*>(pb)+rb.fp.Offset+UINT64(y)*rb.fp.Footprint.RowPitch,lw*8)==0;
    ra.buf->Unmap(0,&none);rb.buf->Unmap(0,&none);
    if(!identical)throw std::runtime_error("area optimization not byte exact: mode="+std::to_string(mode)+" odd="+std::to_string(odd)+" invalid="+std::to_string(invalid));
    ++tested;
   }
  }
  std::cout<<"area_fast_reference_byte_exact="<<tested<<"\n";
 }
#ifdef REALISM_INCLUDE_HDR_DIRECT
 void runDirectRendered(const std::string& dir,bool packed=false){
  const UINT pixelBytes=packed?4:8;
  const std::string suffix=packed?".u32":".f16";
  const auto fmt=packed?DXGI_FORMAT_R10G10B10A2_UNORM:DXGI_FORMAT_R16G16B16A16_FLOAT;
  D3D12_FEATURE_DATA_FORMAT_SUPPORT support{fmt};OK(dev->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)));
  if(!(support.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE))throw std::runtime_error("required rendered output format unsupported");
  constexpr UINT w=384,h=240;
  for(unsigned i=0;i<8;i++){
    std::vector<unsigned char> bytes(w*h*pixelBytes);
    std::ifstream in(dir+"/source-"+std::to_string(i)+suffix,std::ios::binary);
    in.read(reinterpret_cast<char*>(bytes.data()),bytes.size());
    if(!in||in.peek()!=EOF)throw std::runtime_error("direct rendered source size");
    auto src=tex(w,h,fmt,D3D12_RESOURCE_STATE_PRESENT,false);
    auto up=transfer(src,true),rb=transfer(src,false);
    void* ptr=nullptr;D3D12_RANGE none{0,0};OK(up.buf->Map(0,&none,&ptr));
    for(UINT y=0;y<h;y++)memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch,bytes.data()+size_t(y)*w*pixelBytes,w*pixelBytes);
    up.buf->Unmap(0,nullptr);
    realism::PresentationQueue preview(queue.Get(),src->GetDesc(),!packed,packed,true,false,false,true);
    auto upload=[&](){
      OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
      transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);copy(src,up,true);
      transition(src,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();
    };
    auto read=[&](const std::string& name){
      OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
      transition(src,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(src,rb,false);
      transition(src,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
      save(rb,dir+"/"+name+"-"+std::to_string(i)+suffix);
    };
    upload();
    realism::PresentationPermit permit{false,true,true,false,true,true,true,1.f};permit.scrgbCodeVerified=!packed;permit.pqCodeVerified=packed;
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Bypass)throw std::runtime_error("rendered HDR off");
    read("off");
    permit.enabled=true;
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Submitted)throw std::runtime_error("rendered HDR submit");
    read("actual");
    if(!preview.Retire()||preview.Failed())throw std::runtime_error("rendered HDR retire");
    UINT64 serial=0;double ms=0;
    if(preview.LastGpuTime(serial,ms))std::cout<<"hdr_rendered_gpu_ms="<<ms<<" packed_pq="<<packed<<" case="<<i<<" software_warp=1\n";
    upload();permit.scrgbCodeVerified=packed;permit.pqCodeVerified=!packed;
    if(preview.Submit(src.Get(),permit)!=realism::PresentationResult::Bypass)throw std::runtime_error("rendered HDR wrong encoding");
    read("denied");
  }
  std::cout<<"hdr_direct_rendered_queue_cases=8 packed_pq="<<packed<<"\n";
 }
#endif
 void runPresentationRing(const std::string& dir){
   constexpr UINT w=128,h=96;
   auto a=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,false);
   auto b=tex(w,h,DXGI_FORMAT_R8G8B8A8_UNORM,D3D12_RESOURCE_STATE_COPY_DEST,false);
   auto up=transfer(a,true),ra=transfer(a,false),rb=transfer(b,false);
   void* ptr=nullptr;D3D12_RANGE none{0,0};OK(up.buf->Map(0,&none,&ptr));
   for(UINT y=0;y<h;y++)for(UINT x=0;x<w;x++){
     unsigned char q[4]={static_cast<unsigned char>(x<64?42:168),static_cast<unsigned char>(x<64?91:122),static_cast<unsigned char>(x<64?151:61),static_cast<unsigned char>(x%255)};
     std::memcpy(static_cast<char*>(ptr)+up.fp.Offset+UINT64(y)*up.fp.Footprint.RowPitch+x*4,q,4);
   }
   up.buf->Unmap(0,nullptr);
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   for(auto r:{a,b}){copy(r,up,true);transition(r,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);}finish();
   auto format=a->GetDesc();
   realism::PresentationRing ring(queue.Get(),format,false,false,true,false,false,false,true);
   if(ring.SlotCount()!=2)throw std::runtime_error("two-slot fixture allocation failed");
   auto huge=format;huge.Width=3840;huge.Height=2160;
   if(realism::PresentationRing::TwoSlotsAllowed(huge))throw std::runtime_error("large extra ring allocation permitted");
   auto normal=format;normal.Width=1920;normal.Height=1080;normal.Format=DXGI_FORMAT_R16G16B16A16_FLOAT;
   if(!realism::PresentationRing::TwoSlotsAllowed(normal))throw std::runtime_error("expected bounded 1080p ring");
   realism::PresentationPermit permit{true,true,true,true,true,true,true,1.f};
   ComPtr<ID3D12Fence> gate;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&gate)));OK(queue->Wait(gate.Get(),1));
   const auto x=ring.Submit(a.Get(),permit);
   const auto duplicate=ring.Submit(a.Get(),permit);
   auto earlyDenied=permit;earlyDenied.enabled=false;
   const auto deniedDuplicate=ring.Submit(a.Get(),earlyDenied);
   const auto y=ring.Submit(b.Get(),permit);
   const bool pending=ring.Pending()&&!ring.Retire();
   const auto z=ring.Submit(a.Get(),permit);
   auto denied=permit;denied.enabled=false;const auto off=ring.Submit(a.Get(),denied);
   OK(gate->Signal(1));
   if(x!=realism::PresentationResult::Submitted||y!=realism::PresentationResult::Submitted||!pending||
      z!=realism::PresentationResult::Busy||off!=realism::PresentationResult::Bypass||
      duplicate!=realism::PresentationResult::Busy||deniedDuplicate!=realism::PresentationResult::Bypass)
       throw std::runtime_error("ring admission/busy contract");
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   transition(a,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(a,ra,false);transition(a,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);
   transition(b,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(b,rb,false);transition(b,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
   if(!ring.Retire()||ring.Failed()||ring.Pending())throw std::runtime_error("ring did not retire both slots");
   UINT64 firstSerial=0;double firstMs=0;const bool timing=ring.LastGpuTime(firstSerial,firstMs);
   if(timing&&firstSerial!=2)throw std::runtime_error("ring timing serial");
   save(ra,dir+"/ring-a.rgba8");save(rb,dir+"/ring-b.rgba8");
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));transition(a,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);copy(a,up,true);transition(a,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();
   if(ring.Submit(a.Get(),permit)!=realism::PresentationResult::Submitted)throw std::runtime_error("ring reuse");
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));transition(a,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);copy(a,ra,false);transition(a,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
   if(!ring.Retire())throw std::runtime_error("ring reuse retirement");
   UINT64 nextSerial=0;double nextMs=0;
   if(timing&&(!ring.LastGpuTime(nextSerial,nextMs)||nextSerial!=3))throw std::runtime_error("ring reuse timing serial");
   save(ra,dir+"/ring-reused.rgba8");
   std::cout<<"presentation_ring_verified=2 in_flight_limit=2 exact_reuse=1 duplicate_resource_rejected=1 software_warp=1\n";
 }
 void runScRGBQueue(const std::string& dir,bool hdrFixture=false,bool hdrDirect=false){
  constexpr UINT W=64,H=48;
  auto source=tex(W,H,DXGI_FORMAT_R16G16B16A16_FLOAT,D3D12_RESOURCE_STATE_COPY_DEST,false);
  auto upload=transfer(source,true),rb=transfer(source,false);
  void* ptr=nullptr;D3D12_RANGE none{0,0};OK(upload.buf->Map(0,&none,&ptr));
  for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){
   uint16_t q[4]={0x3600,0x3900,0x3d00,0x3800}; // .375,.625,1.25,.5
   if(x>=32){q[0]=0x4000;q[1]=0x4200;q[2]=0x4400;}
   if(y>=36)q[0]=q[1]=q[2]=0x4c00;
   if(y>=44&&x<8){q[0]=0xb400;q[1]=0x3c00;q[2]=0x4000;}
   if(y>=44&&x>=8&&x<16)q[0]=q[1]=q[2]=0;
   std::memcpy(static_cast<char*>(ptr)+upload.fp.Offset+UINT64(y)*upload.fp.Footprint.RowPitch+x*8,q,8);
  }
  upload.buf->Unmap(0,nullptr);
  bool rejected=false;
  try {realism::PresentationQueue wrong(queue.Get(),source->GetDesc());}
  catch(const std::invalid_argument&){rejected=true;}
  if(!rejected)throw std::runtime_error("FP16 accepted by SDR controller");
  realism::PresentationQueue output(queue.Get(),source->GetDesc(),true,false,false,false,hdrFixture,hdrDirect);
  for(int i=0;i<5;i++){
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   if(i)transition(source,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
   copy(source,upload,true);transition(source,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);finish();
   realism::PresentationPermit permit{};
   permit.enabled=i!=1;permit.outputAuthorized=true;permit.presentStateVerified=true;
   permit.scrgbCodeVerified=i!=2;permit.queueOrderVerified=true;permit.hudPolicyAccepted=true;
   permit.nativeFrameOrderVerified=true;permit.strength=i==3?0.f:i==4?.35f:1.f;
   auto wrong=permit;wrong.sdrCodeVerified=true;
   if(output.Submit(source.Get(),wrong)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("mixed SDR/HDR permit accepted");
   auto result=output.Submit(source.Get(),permit);
   if(result!=((i==0||i==4)?realism::PresentationResult::Submitted:realism::PresentationResult::Bypass))
       throw std::runtime_error("scRGB presentation permit mismatch");
   OK(alloc->Reset());OK(cmd->Reset(alloc.Get(),nullptr));
   transition(source,D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);
   copy(source,rb,false);transition(source,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
   if(!output.Retire()||output.Pending()||output.Failed())throw std::runtime_error("scRGB retirement");
   save(rb,dir+"/scrgb"+std::to_string(i)+"-queue.f16");
  }
  std::cout<<"scrgb_queue_copyback_cases=5\n";
 }
};
int main(int argc,char** argv){try{
#ifdef REALISM_FFX_UI_FIXTURE
 if(argc==3&&std::string(argv[1])=="--ffx-provider-session"){Test t;t.runFfxProviderSession(argv[2]);return 0;}
 if(argc==3&&std::string(argv[1])=="--ffx-ui-fixture"){Test t;t.runFfxUiFixture(argv[2]);return 0;}
#endif
 if(argc==3&&std::string(argv[1])=="--presentation-ring"){Test t;t.runPresentationRing(argv[2]);return 0;}
#ifdef REALISM_FFX_PRESENT_FIXTURE
 if(argc==3&&std::string(argv[1])=="--ffx-present-fixture"){
   Test t;t.runFfxPresentFixture(argv[2]);return 0;
 }
#endif
#ifdef REALISM_INCLUDE_HDR_DIRECT
 if(argc==3&&std::string(argv[1])=="--hdr-direct-rendered-pq"){
   Test t;t.runDirectRendered(argv[2],true);return 0;
 }
 if(argc==3&&std::string(argv[1])=="--hdr-direct-rendered"){
   Test t;t.runDirectRendered(argv[2]);return 0;
 }
 if(argc==3&&std::string(argv[1])=="--hdr-direct"){
   Test t;t.runScRGBQueue(argv[2],false,true);t.runPQ10Queue(argv[2],false,true);
   std::cout<<"hdr_direct_output_fixture=1 runtime_unchanged=1\n";return 0;
 }
#endif
#ifdef REALISM_INCLUDE_HDR_FIXTURE
 if(argc==3&&std::string(argv[1])=="--hdr-fixture"){
   Test t;t.runScRGBQueue(argv[2],true);t.runPQ10Queue(argv[2],true);
   std::cout<<"hdr_fixture_only=1 runtime_unchanged=1\n";return 0;
 }
#endif
 if(argc==4&&std::string(argv[1])=="--candidate"){
   std::vector<float> weights(375);std::ifstream in(argv[2],std::ios::binary);
   in.read(reinterpret_cast<char*>(weights.data()),1500);
   if(!in||in.peek()!=EOF)throw std::runtime_error("candidate weight size");
   Test t;t.runCandidate(weights,argv[3]);
#ifdef REALISM_INCLUDE_AXIAL_CANDIDATE
   t.runCandidateCopyback(argv[3]);
#endif
   return 0;
 }
 if(argc!=3)throw std::runtime_error("usage: dispatch.exe model.bin output-dir");
 std::vector<float> weights(375);std::ifstream in(argv[1],std::ios::binary);in.read((char*)weights.data(),1500);if(!in||in.peek()!=EOF)throw std::runtime_error("weight size");
 constexpr UINT W=17,H=13;std::vector<float> pixels(W*H*4);
 for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){size_t i=(y*W+x)*4;pixels[i]=float(x)/W;pixels[i+1]=float(y)/H;pixels[i+2]=float((x+3*y)%13)/13;pixels[i+3]=.25f+.5f*float(x)/W;}
 auto bad=pixels;bad[(5*W+5)*4]=std::numeric_limits<float>::quiet_NaN();bad[(10*W+14)*4+1]=1.25f;
 Test t;struct Case{UINT w,h,on,sdr;bool invalid;};Case cases[]={{9,7,1,1,false},{5,4,1,1,false},{5,4,0,1,false},{5,4,1,0,false},{4,4,1,1,false},{5,4,1,1,true},{5,4,1,1,false},{5,4,1,1,false}};
 for(int i=0;i<8;i++){auto c=cases[i];t.run(c.invalid?bad:pixels,weights,W,H,c.w,c.h,c.on,c.sdr,i==6?0.f:i==7?.35f:1.f,std::string(argv[2])+"/case"+std::to_string(i));}
 std::cout<<"d3d12_warp_cases_dispatched=8\n";
 // Same scene at two pre-exposures, plus unknown/disabled/invalid cases.
 auto scene=pixels;
 for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){size_t i=(y*W+x)*4;scene[i]=.02f+8.f*float(x)/W;scene[i+1]=.01f+2.f*float(y)/H;scene[i+2]=.04f+4.f*float((x+3*y)%13)/13;}
 scene[(6*W+8)*4]=scene[(6*W+8)*4+1]=scene[(6*W+8)*4+2]=0;
 struct HCase{float exposure;UINT on,confirmed;float strength;bool bad;};
 HCase hc[]={{1,1,1,1,false},{2,1,1,1,false},{1,0,1,1,false},{1,1,0,1,false},{0,1,1,1,false},{1,1,1,0,false},{1,1,1,.35f,false},{1,1,1,1,true}};
 for(int i=0;i<8;i++){auto h=hc[i];auto data=scene;float mul=h.exposure>0?h.exposure:1;
    for(size_t p=0;p<data.size();p++)if(p%4!=3)data[p]*=mul;
    if(h.bad){data[(5*W+5)*4]=std::numeric_limits<float>::quiet_NaN();data[(10*W+14)*4+1]=-1;}
    t.run(data,weights,W,H,5,4,h.on,h.confirmed,h.strength,std::string(argv[2])+"/hdr"+std::to_string(i),true,h.exposure);
 }
 std::cout<<"d3d12_hdr_cases_dispatched=8\n";
 // Independent presentation scRGB cases. No runtime host or HDR display claim.
 constexpr UINT SW=64,SH=48;std::vector<float> sc(SW*SH*4);
 for(UINT y=0;y<SH;y++)for(UINT x=0;x<SW;x++){
   auto* q=&sc[(y*SW+x)*4];
   if(x<32){q[0]=.375f;q[1]=.625f;q[2]=1.25f;}else{q[0]=2;q[1]=3;q[2]=4;}
   if(y>=36)q[0]=q[1]=q[2]=16;
   if(y>=44&&x<8){q[0]=-.25f;q[1]=1;q[2]=2;}
   if(y>=44&&x>=8&&x<16)q[0]=q[1]=q[2]=0;
   q[3]=.5f;
 }
 for(int i=0;i<5;i++)t.run(sc,weights,SW,SH,SW/4,SH/4,i!=1,i!=2,i==3?0.f:i==4?.35f:1.f,
   std::string(argv[2])+"/scrgb"+std::to_string(i),true,1.f,true);
 t.runAreaParity();
 t.runInferParity(weights);
 t.runInferBenchmark(weights);
 t.runScRGBQueue(argv[2]);
 t.runPQ(argv[2]);
 t.runPQ10Queue(argv[2]);
 std::cout<<"scrgb_presentation_cases_dispatched=5\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
