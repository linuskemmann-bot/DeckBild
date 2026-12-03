// Actual D3D12 WARP + pinned FFX descriptor fixture.
// Dedicated owner list, no game hook. Readback is fixture-only.
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_6.h>
#include <d3dcompiler.h>
#include <d3d12sdklayers.h>
#include <wrl/client.h>
#include <vector>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <cstring>
#include <cstdint>
#include <algorithm>
#include <string>
#include "runway-ffx-input.h"
#include "runway-scene-lease.h"
#include "runway-host-slot.h"
using namespace realism::runway;
using Res=ComPtr<ID3D12Resource>;
void check(HRESULT h){if(FAILED(h))throw std::runtime_error("D3D12 HRESULT "+std::to_string(unsigned(h)));}
void req(bool v,const char* s){if(!v)throw std::runtime_error(s);}
std::vector<float> read(const std::string& p,size_t n){std::ifstream f(p,std::ios::binary|std::ios::ate);req(bool(f)&&f.tellg()==std::streamoff(n*4),"file size");std::vector<float> v(n);f.seekg(0);f.read((char*)v.data(),n*4);req(bool(f),"read");return v;}
struct Fixture{
 ComPtr<ID3D12Device> d;ComPtr<ID3D12CommandQueue> q;ComPtr<ID3D12CommandAllocator> al,upAl;
 ComPtr<ID3D12GraphicsCommandList> l,original;ComPtr<ID3D12Fence> fence;
 ComPtr<ID3D12DescriptorHeap> heap;UINT step=0;UINT64 signal=0;
 std::vector<Res> keep;
 Fixture(){
  char physicalFlag[8]={};
  const bool physical=GetEnvironmentVariableA("DECKBILD_FSR_PHYSICAL_AMD",physicalFlag,8)==1&&physicalFlag[0]=='1';
  if(!physical){ComPtr<ID3D12Debug> debug;check(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)));debug->EnableDebugLayer();}
  ComPtr<IDXGIFactory4> f;check(CreateDXGIFactory1(IID_PPV_ARGS(&f)));ComPtr<IDXGIAdapter> a;
  if(physical){
    for(UINT i=0;;i++){
      ComPtr<IDXGIAdapter1> next;auto hr=f->EnumAdapters1(i,&next);if(hr==DXGI_ERROR_NOT_FOUND)break;check(hr);
      DXGI_ADAPTER_DESC1 desc{};check(next->GetDesc1(&desc));
      if(desc.VendorId!=0x1002||(desc.Flags&DXGI_ADAPTER_FLAG_SOFTWARE))continue;
      if(SUCCEEDED(D3D12CreateDevice(next.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)))){
        check(next.As(&a));break;
      }
    }
    req(bool(a)&&bool(d),"no AMD hardware adapter; no WARP fallback");
  }else{
    check(f->EnumWarpAdapter(IID_PPV_ARGS(&a)));
    check(D3D12CreateDevice(a.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)));
  }
  DXGI_ADAPTER_DESC info{};check(a->GetDesc(&info));
  std::cout<<"adapter_vendor="<<info.VendorId<<" adapter_device="<<info.DeviceId<<" physical_amd_requested="<<physical<<"\n";
  D3D12_COMMAND_QUEUE_DESC desc{};desc.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;check(d->CreateCommandQueue(&desc,IID_PPV_ARGS(&q)));
  check(d->CreateCommandAllocator(desc.Type,IID_PPV_ARGS(&al)));check(d->CreateCommandList(0,desc.Type,al.Get(),nullptr,IID_PPV_ARGS(&l)));
  check(d->CreateCommandAllocator(desc.Type,IID_PPV_ARGS(&upAl)));check(d->CreateCommandList(0,desc.Type,upAl.Get(),nullptr,IID_PPV_ARGS(&original)));check(original->Close());
  check(d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
  D3D12_DESCRIPTOR_HEAP_DESC hd{};hd.Type=D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV;hd.NumDescriptors=21;hd.Flags=D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE;
  check(d->CreateDescriptorHeap(&hd,IID_PPV_ARGS(&heap)));step=d->GetDescriptorHandleIncrementSize(hd.Type);
 }
 Res resource(D3D12_RESOURCE_DESC desc,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state){
  D3D12_HEAP_PROPERTIES h{};h.Type=type;h.CreationNodeMask=h.VisibleNodeMask=1;Res r;check(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&r)));return r;
 }
 Res buffer(UINT64 n,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state,bool uav=false){
  D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;desc.Width=n;desc.Height=1;desc.DepthOrArraySize=1;desc.MipLevels=1;desc.SampleDesc.Count=1;desc.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;desc.Flags=uav?D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS:D3D12_RESOURCE_FLAG_NONE;return resource(desc,type,state);
 }
 void transition(Res r,D3D12_RESOURCE_STATES before,D3D12_RESOURCE_STATES after){
  D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=r.Get();b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;b.Transition.StateBefore=before;b.Transition.StateAfter=after;l->ResourceBarrier(1,&b);
 }
 Res tex(UINT W,UINT H,DXGI_FORMAT fmt,const std::vector<float>& data,UINT channels){
  D3D12_RESOURCE_DESC desc{};desc.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;desc.Width=W;desc.Height=H;desc.DepthOrArraySize=1;desc.MipLevels=1;desc.Format=fmt;desc.SampleDesc.Count=1;
  auto r=resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_COPY_DEST);
  D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows;UINT64 rowBytes,total;d->GetCopyableFootprints(&desc,0,1,0,&fp,&rows,&rowBytes,&total);
  const bool half=fmt==DXGI_FORMAT_R16G16B16A16_FLOAT;
  req(rowBytes==UINT64(W)*channels*(half?2:4)&&rows==H,"texture row");
  // Finite exactly representable normal half values or signed zero only.
  std::vector<uint16_t> halfData;
  if(half){
    halfData.reserve(data.size());
    for(float x:data){
      uint32_t bits;std::memcpy(&bits,&x,4);
      const uint16_t sign=uint16_t((bits>>16)&0x8000);
      if((bits&0x7fffffff)==0){halfData.push_back(sign);continue;}
      int e=int((bits>>23)&255)-127;
      req(e>=-14&&e<=15&&(bits&0x1fff)==0,"half fixture not exactly representable");
      halfData.push_back(uint16_t(sign|((e+15)<<10)|((bits>>13)&1023)));
    }
  }
  auto upload=buffer(total,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);void* p=nullptr;D3D12_RANGE no{0,0};check(upload->Map(0,&no,&p));
  for(UINT y=0;y<H;y++){const void* row=half?static_cast<const void*>(halfData.data()+size_t(y)*W*channels):static_cast<const void*>(data.data()+size_t(y)*W*channels);std::memcpy((char*)p+fp.Offset+UINT64(y)*fp.Footprint.RowPitch,row,rowBytes);}
  upload->Unmap(0,nullptr);D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=r.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;b.pResource=upload.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;b.PlacedFootprint=fp;l->CopyTextureRegion(&a,0,0,0,&b,nullptr);
  transition(r,D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);keep.push_back(upload);return r;
 }
 D3D12_CPU_DESCRIPTOR_HANDLE cpu(UINT n){auto v=heap->GetCPUDescriptorHandleForHeapStart();v.ptr+=SIZE_T(n)*step;return v;}
 D3D12_GPU_DESCRIPTOR_HANDLE gpu(UINT n){auto v=heap->GetGPUDescriptorHandleForHeapStart();v.ptr+=UINT64(n)*step;return v;}
 void srvTex(Res r,UINT n){D3D12_SHADER_RESOURCE_VIEW_DESC s{};s.Format=r->GetDesc().Format;s.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;s.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;s.Texture2D.MipLevels=1;d->CreateShaderResourceView(r.Get(),&s,cpu(n));}
 void srvBuf(Res r,UINT n){D3D12_SHADER_RESOURCE_VIEW_DESC s{};s.Format=DXGI_FORMAT_UNKNOWN;s.ViewDimension=D3D12_SRV_DIMENSION_BUFFER;s.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;s.Buffer.NumElements=UINT(r->GetDesc().Width/4);s.Buffer.StructureByteStride=4;d->CreateShaderResourceView(r.Get(),&s,cpu(n));}
 void uav(Res r,UINT n){D3D12_UNORDERED_ACCESS_VIEW_DESC s{};s.Format=DXGI_FORMAT_UNKNOWN;s.ViewDimension=D3D12_UAV_DIMENSION_BUFFER;s.Buffer.NumElements=UINT(r->GetDesc().Width/4);s.Buffer.StructureByteStride=4;d->CreateUnorderedAccessView(r.Get(),nullptr,&s,cpu(n));}
 void uavTex(Res r,UINT n){D3D12_UNORDERED_ACCESS_VIEW_DESC v{};v.Format=r->GetDesc().Format;v.ViewDimension=D3D12_UAV_DIMENSION_TEXTURE2D;d->CreateUnorderedAccessView(r.Get(),nullptr,&v,cpu(n));}
 struct Pipe{ComPtr<ID3D12RootSignature> root;ComPtr<ID3D12PipelineState> ps;};
 Pipe pipe(const wchar_t* name,UINT srvs,UINT uavs,UINT constants){
  D3D12_DESCRIPTOR_RANGE ranges[2]{};ranges[0].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_SRV;ranges[0].NumDescriptors=srvs;ranges[1].RangeType=D3D12_DESCRIPTOR_RANGE_TYPE_UAV;ranges[1].NumDescriptors=uavs;
  D3D12_ROOT_PARAMETER p[3]{};for(int i=0;i<2;i++){p[i].ParameterType=D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE;p[i].DescriptorTable.NumDescriptorRanges=1;p[i].DescriptorTable.pDescriptorRanges=&ranges[i];p[i].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;}
  p[2].ParameterType=D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS;p[2].Constants.Num32BitValues=constants;p[2].ShaderVisibility=D3D12_SHADER_VISIBILITY_ALL;
  D3D12_ROOT_SIGNATURE_DESC rd{};rd.NumParameters=3;rd.pParameters=p;ComPtr<ID3DBlob> sig,err,shader;check(D3D12SerializeRootSignature(&rd,D3D_ROOT_SIGNATURE_VERSION_1,&sig,&err));Pipe out;
  check(d->CreateRootSignature(0,sig->GetBufferPointer(),sig->GetBufferSize(),IID_PPV_ARGS(&out.root)));
  HRESULT hr=D3DCompileFromFile(name,nullptr,D3D_COMPILE_STANDARD_FILE_INCLUDE,"main","cs_5_1",D3DCOMPILE_ENABLE_STRICTNESS|D3DCOMPILE_IEEE_STRICTNESS|D3DCOMPILE_OPTIMIZATION_LEVEL3,0,&shader,&err);
  if(err)std::cerr.write((char*)err->GetBufferPointer(),err->GetBufferSize());check(hr);
  D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=out.root.Get();ps.CS={shader->GetBufferPointer(),shader->GetBufferSize()};check(d->CreateComputePipelineState(&ps,IID_PPV_ARGS(&out.ps)));return out;
 }
 void bind(Pipe& p,UINT a,UINT b){ID3D12DescriptorHeap* hs[]={heap.Get()};l->SetDescriptorHeaps(1,hs);l->SetComputeRootSignature(p.root.Get());l->SetPipelineState(p.ps.Get());l->SetComputeRootDescriptorTable(0,gpu(a));l->SetComputeRootDescriptorTable(1,gpu(b));}
 void sync(Res r){D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_UAV;b.UAV.pResource=r.Get();l->ResourceBarrier(1,&b);}
 HRESULT submit(){check(l->Close());ID3D12CommandList* lists[]={l.Get()};q->ExecuteCommandLists(1,lists);return q->Signal(fence.Get(),++signal);}
 void wait(){HANDLE e=CreateEventW(nullptr,FALSE,FALSE,nullptr);req(e!=nullptr,"event");check(fence->SetEventOnCompletion(signal,e));auto w=WaitForSingleObject(e,30000);CloseHandle(e);req(w==WAIT_OBJECT_0,"timeout");check(d->GetDeviceRemovedReason());}
 void finish(){check(submit());wait();}
 void save(Res r,const std::string& name){void* p=nullptr;D3D12_RANGE range{0,SIZE_T(r->GetDesc().Width)};check(r->Map(0,&range,&p));std::ofstream f(name,std::ios::binary);f.write((char*)p,range.End);D3D12_RANGE no{0,0};r->Unmap(0,&no);req(bool(f),"save");}
 void debugCheck(){ComPtr<ID3D12InfoQueue> info;auto hr=d.As(&info);if(FAILED(hr)){char flag[8]={};req(GetEnvironmentVariableA("DECKBILD_FSR_PHYSICAL_AMD",flag,8)==1&&flag[0]=='1',"WARP debug layer missing");std::cout<<"physical_debug_layer_unavailable=1\n";return;}for(UINT64 i=0;i<info->GetNumStoredMessagesAllowedByRetrievalFilter();i++){SIZE_T n=0;check(info->GetMessage(i,nullptr,&n));std::vector<unsigned char> data(n);auto* m=(D3D12_MESSAGE*)data.data();check(info->GetMessage(i,m,&n));if(m->Severity==D3D12_MESSAGE_SEVERITY_ERROR||m->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION)throw std::runtime_error(m->pDescription);}}
};
#ifdef DECKBILD_FSR_DIRECT
#include <filesystem>
#include "runway-fsr-provider.h"
#include <memory>
#endif
int main(int argc,char** argv){try{
 bool direct=false,directOn=false,directBypass=false,sameList=false;UINT frames=1;
#ifdef DECKBILD_FSR_DIRECT
 std::unique_ptr<Provider> provider;DLL_DIRECTORY_COOKIE cookie=nullptr;ffxContext ctx=nullptr;
 if(argc==13||argc==14){
   if(argc==14){frames=std::stoul(argv[13]);req(frames==6,"sequence contract requires six frames");}
   direct=true;sameList=std::string(argv[12])=="same-on"||std::string(argv[12])=="same-off";directOn=std::string(argv[12])=="on"||std::string(argv[12])=="same-on";
   directBypass=std::string(argv[12])=="bypass";
   req(directOn||directBypass||sameList||std::string(argv[12])=="off","invalid direct mode");
   const std::filesystem::path dll=std::filesystem::u8path(argv[11]);
   req(dll.is_absolute(),"absolute official loader required");
   req(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)!=0,"DLL search policy");
   cookie=AddDllDirectory(dll.parent_path().c_str());req(cookie!=nullptr,"SDK directory");
   provider=std::make_unique<Provider>(dll.c_str());argc=11;
 }
 req(direct,"direct fixture requires SDK loader and on/off mode");
#endif
 req(argc==7||argc==8||argc==10||argc==11,"usage: fixture input-prefix weights output-prefix W H reset [pooled [dilation1 dilation2]]");bool pooled=argc>=8&&std::string(argv[7])=="pooled";req(argc==7||pooled,"unknown packing mode");UINT d1=argc>=10?std::stoul(argv[8]):1,d2=argc>=10?std::stoul(argv[9]):1;req(d1>=1&&d1<=8&&d2>=1&&d2<=8,"invalid dilation");const bool guarded=argc==11;const bool queuedHandoff=guarded&&std::string(argv[10])=="guard-compact-texture-queued";const bool textureHandoff=guarded&&(std::string(argv[10])=="guard-compact-texture"||queuedHandoff);const bool compact=guarded&&(std::string(argv[10])=="guard-compact"||textureHandoff);req(!guarded||(pooled&&(std::string(argv[10])=="guard"||compact)),"invalid guard");const std::string inputBase=argv[1],outputBase=argv[3];UINT W=std::stoul(argv[4]),H=std::stoul(argv[5]);bool reset=std::stoul(argv[6])!=0;
 req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");const UINT pixels=W*H,Ch=11,N=16,B=2,F=2,lp=(W/F)*(H/F),size=lp*N,count=1107;
 char halfFlag[8]={};
 const bool fp16Color=GetEnvironmentVariableA("DECKBILD_FSR_FP16_COLOR",halfFlag,8)==1&&halfFlag[0]=='1';
 req(!fp16Color||(!direct&&textureHandoff&&!queuedHandoff),"FP16 color is isolated diagnostic only");
 const auto colorFormat=fp16Color?DXGI_FORMAT_R16G16B16A16_FLOAT:DXGI_FORMAT_R32G32B32A32_FLOAT;
 #ifdef DECKBILD_FUSED_LINEAR
 const bool fused=direct&&queuedHandoff;
 #else
 const bool fused=false;
 #endif
 Fixture t;
 req(!direct||(queuedHandoff&&reset&&W>=64&&H>=64),"direct fixture requires queued reset mode");
#ifdef DECKBILD_FSR_DIRECT
 req(provider->select(t.d.Get()),"FSR 3.1.6 not available");
 ctx=provider->create(t.d.Get(),W,H);
#endif
 HostSlot hostSlot;
 Res historyColor,historyDepth;UINT historyFrame=UINT_MAX;
 for(UINT frame=0;frame<frames;frame++){
 const auto in=frames==1?inputBase:inputBase+"-"+std::to_string(frame);
 const auto out=frames==1?outputBase:outputBase+"-"+std::to_string(frame);
 if(frames>1)reset=(frame==0||frame==3);
 if(frame){
   if(!directBypass&&!sameList)std::swap(t.l,t.original);
   check(t.al->Reset());check(t.upAl->Reset());check(t.l->Reset(t.al.Get(),nullptr));
   t.keep.clear();
 }
 auto color=t.tex(W,H,colorFormat,read(in+"-color.f32",pixels*4),4);
 auto depth=t.tex(W,H,DXGI_FORMAT_R32_FLOAT,read(in+"-depth.f32",pixels),1);
 auto motion=t.tex(W,H,DXGI_FORMAT_R32G32_FLOAT,read(in+"-motion.f32",pixels*2),2);
#ifdef DECKBILD_FSR_DIRECT
 if(directBypass){
   // True off: original inputs go straight to FSR. No model weights, history,
   // neural buffers, composition, or producer/consumer lease are needed.
   auto desc=color->GetDesc();desc.Width=W*2;desc.Height=H*2;desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
   auto target=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   auto dst=t.buffer(UINT64(pixels)*64,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
   auto rb=t.buffer(UINT64(pixels)*64,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
   auto consumer=t.pipe(L"runway-texture-read.hlsl",1,1,2);
   t.srvTex(target,0);t.uav(dst,1);
   ffxDispatchDescUpscale d{};d.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;d.commandList=t.l.Get();
   d.color=ffxApiGetResourceDX12(color.Get());d.depth=ffxApiGetResourceDX12(depth.Get());d.motionVectors=ffxApiGetResourceDX12(motion.Get());
   d.output=ffxApiGetResourceDX12(target.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
   d.renderSize={W,H};d.upscaleSize={W*2,H*2};d.motionVectorScale={-2,2};d.jitterOffset={0,0};
   d.frameTimeDelta=16.667f;d.preExposure=2;d.reset=reset;d.cameraNear=.1f;d.cameraFar=100;d.cameraFovAngleVertical=1;d.viewSpaceToMetersFactor=1;
   req(provider->fn.Dispatch(&ctx,&d.header)==FFX_API_RETURN_OK,"bypass FSR dispatch failed");
   t.transition(target,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   UINT dims[]={W*2,H*2};t.bind(consumer,0,1);t.l->SetComputeRoot32BitConstants(2,2,dims,0);t.l->Dispatch((W*2+7)/8,(H*2+7)/8,1);
   t.transition(dst,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(rb.Get(),dst.Get());
   t.finish();t.save(rb,out+"-bypass.f32");t.debugCheck();
   std::cout<<"bypass_frame="<<frame<<" reset="<<reset<<" fence="<<t.signal<<" model_dispatches=0 model_allocations=0\n";
   continue;
 }
#endif
 const bool gpuHistory=frames>1&&frame>0;
 if(gpuHistory)req(historyColor&&historyDepth&&historyFrame+1==frame&&t.fence->GetCompletedValue()>=(sameList?frame:2*frame),"history not retired");
 Res oldColor=gpuHistory?historyColor:t.tex(W,H,colorFormat,read(in+"-old-color.f32",pixels*4),4);
 Res oldDepth=gpuHistory?historyDepth:t.tex(W,H,DXGI_FORMAT_R32_FLOAT,read(in+"-old-depth.f32",pixels),1);
 auto make=[&](Res c,Res d){ffxDispatchDescUpscale v{};v.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;v.commandList=t.original.Get();v.renderSize={W,H};v.upscaleSize={W,H};v.color=ffxApiGetResourceDX12(c.Get());v.depth=ffxApiGetResourceDX12(d.Get());v.motionVectors=ffxApiGetResourceDX12(motion.Get());v.preExposure=1;v.cameraNear=.1f;v.cameraFar=100.f;v.viewSpaceToMetersFactor=1;v.motionVectorScale={2.f,2.f};return v;};
 auto current=make(color,depth),previous=make(oldColor,oldDepth);current.preExposure=2;previous.preExposure=gpuHistory?2.f:.5f;current.reset=reset;
 Evidence ev{true,true,true,true,true,true,true,true,true,true};Parameters params{};const UINT flags=FFX_UPSCALE_ENABLE_DEPTH_INVERTED;
 auto accept=[&](const ffxDispatchDescUpscale& c,const ffxDispatchDescUpscale& p,const Evidence& e,UINT f,Parameters& v){return Prepare(t.d.Get(),c,p,t.l.Get(),e,f,flags,true,-2,2,.25f,-.5f,v,fp16Color);};
 req(accept(current,previous,ev,flags,params),"valid FFX descriptor denied");
 if(fp16Color){Parameters strict{};req(!Prepare(t.d.Get(),current,previous,t.l.Get(),ev,flags,flags,true,-2,2,.25f,-.5f,strict),"half admitted by default");}
 bool Evidence::*bits[]={&Evidence::preUI,&Evidence::native,&Evidence::encoding,&Evidence::projection,&Evidence::motion,&Evidence::states,&Evidence::ownership,&Evidence::dedicatedList,&Evidence::externalFGOff};
 for(auto bit:bits){auto e=ev;e.*bit=false;Parameters v{};req(!accept(current,previous,e,flags,v),"missing evidence accepted");}
 auto bad=current;bad.color.state=FFX_API_RESOURCE_STATE_COMMON;Parameters v{};req(!accept(bad,previous,ev,flags,v),"wrong state accepted");
 bad=current;bad.depth.description.width++;req(!accept(bad,previous,ev,flags,v),"stale desc accepted");
 bad=current;bad.color=previous.color;req(!accept(bad,previous,ev,flags,v),"aliased history accepted");
 bad=current;bad.motionVectorScale.x=0;req(!accept(bad,previous,ev,flags,v),"invalid motion accepted");
 bad=current;bad.preExposure=0;req(!accept(bad,previous,ev,flags,v),"invalid exposure accepted");
 req(!accept(current,previous,ev,flags|FFX_UPSCALE_ENABLE_DISPLAY_RESOLUTION_MOTION_VECTORS,v),"display motion accepted");
 auto packed=t.buffer((UINT64(pooled?lp:pixels)*Ch+UINT64(pixels)*(guarded?4:3))*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
 auto scratch=t.buffer(UINT64(size)*(compact?2:3)*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
 Res result;if(!fused)result=t.buffer(UINT64(pixels)*3*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
 auto weights=t.buffer(count*4,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
 auto k=read(argv[2],count);void* ptr=nullptr;D3D12_RANGE no{0,0};check(weights->Map(0,&no,&ptr));std::memcpy(ptr,k.data(),count*4);weights->Unmap(0,nullptr);
 auto pack=t.pipe(pooled?L"runway-scene-pool.hlsl":L"runway-scene-pack.hlsl",5,1,20),cnn=t.pipe(L"runway-cnn.hlsl",2,2,12);
 t.srvTex(color,0);t.srvTex(depth,1);t.srvTex(motion,2);t.srvTex(oldColor,3);t.srvTex(oldDepth,4);t.uav(packed,5);
 t.srvBuf(packed,6);t.srvBuf(weights,7);t.uav(scratch,8);t.uav(fused?scratch:result,9);
 t.bind(pack,0,5);float guardFlag=guarded?1.f:0.f;static_assert(sizeof(Parameters)==80);UINT packConstants[20];std::memcpy(packConstants,&params,80);std::memcpy(&packConstants[18],&guardFlag,4);t.l->SetComputeRoot32BitConstants(2,20,packConstants,0);t.l->Dispatch(pooled?(W+15)/16:(W+7)/8,pooled?(H+15)/16:(H+7)/8,1);
 Res pr;if(!direct)pr=t.buffer(packed->GetDesc().Width,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 if(direct)t.transition(packed,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 else{t.transition(packed,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(pr.Get(),packed.Get());t.transition(packed,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);}
 t.bind(cnn,6,8);auto dispatch=[&](UINT m,UINT src,UINT aux,UINT dst,UINT off,UINT on,UINT n){UINT c[]={m,W,H,Ch,N,F,src,aux,dst,off,on,guarded?2u:pooled?1u:0u};t.l->SetComputeRoot32BitConstants(2,12,c,0);t.l->Dispatch((n+127)/128,1,1);};
 // Compact residual: mode 2 reads only its own active element plus the disjoint depth plane.
 UINT active=0,other=compact?0:size*2,dep=size,off=0;dispatch(0,0,0,active,off,1,size);t.sync(scratch);off+=N*Ch+N;
 for(UINT b=0;b<B;b++){dispatch(1,active,b==0?d1:d2,dep,off,1,size);t.sync(scratch);off+=N*9+N;dispatch(2,active,dep,other,off,1,size);t.sync(scratch);off+=N*N+N;std::swap(active,other);}
 dispatch(3,active,0,dep,off,1,lp*3);t.sync(scratch);off+=3*N+3;req(off==count,"weight ABI");if(!fused)dispatch(4,dep,guarded?1u:0u,0,0,1,pixels*3);
 Res rr,br;if(!direct){rr=t.buffer(result->GetDesc().Width,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);br=t.buffer(result->GetDesc().Width,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);}
 if(fused)t.transition(scratch,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 else if(direct)t.transition(result,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
 else{t.transition(result,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(rr.Get(),result.Get());t.transition(result,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);}
 // The CNN's display-domain correction is carried back to original scene-linear
 // RGBA on the same owned list. Readbacks only in this research fixture.
 Fixture::Pipe comp;Res linearResult,lr,lb,li;
 if(!direct){
   comp=t.pipe(L"scene-linear-compose.hlsl",3,1,5);
   linearResult=t.buffer(UINT64(pixels)*16,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
   lr=t.buffer(linearResult->GetDesc().Width,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
   lb=t.buffer(linearResult->GetDesc().Width,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
   li=t.buffer(linearResult->GetDesc().Width,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
   t.uav(linearResult,13);
 }
 t.srvTex(color,10);t.srvBuf(packed,11);t.srvBuf(fused?scratch:result,12);
 struct ComposeConstants{UINT width,height,sourceOffset,enabled;float exposure;};
 static_assert(sizeof(ComposeConstants)==20);
 auto compose=[&](UINT enabled,float exp,Res readback){
   ComposeConstants c{W,H,(pooled?lp:pixels)*Ch,enabled,exp};
   t.bind(comp,10,13);t.l->SetComputeRoot32BitConstants(2,5,&c,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
   t.transition(linearResult,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(readback.Get(),linearResult.Get());
   t.transition(linearResult,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 };
 if(!direct){compose(1,params.exposure,lr);compose(0,params.exposure,lb);compose(1,0,li);}
 Res tr,to,ti,ts,queuedTexture,queuedTarget,queuedBuffer,queuedRead;
 SceneLease lease; ffxDispatchDescUpscale queuedOriginal{};
 Fixture::Pipe texComp,consumer,upscale; // keep PSOs/root signatures alive until fence completion
 if(textureHandoff){
   // Test-only extra output. Production would use direct texture output instead
   // of the baseline linear buffer; this fixture retains both for parity.
   D3D12_FEATURE_DATA_FORMAT_SUPPORT support{DXGI_FORMAT_R32G32B32A32_FLOAT};
   check(t.d->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&support,sizeof(support)));
   req((support.Support1&D3D12_FORMAT_SUPPORT1_TEXTURE2D)&&(support.Support1&D3D12_FORMAT_SUPPORT1_SHADER_LOAD)&&
       (support.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE),"texture output unsupported");
   auto desc=color->GetDesc();desc.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;desc.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
   auto texture=t.resource(desc,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   req(!Same(texture.Get(),color.Get()),"aliased output");
   auto converted=ffxApiGetResourceDX12(texture.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
   req(converted.resource==texture.Get()&&converted.state==FFX_API_RESOURCE_STATE_COMPUTE_READ&&
       converted.description.width==W&&converted.description.height==H&&
       converted.description.format==FFX_API_SURFACE_FORMAT_R32G32B32A32_FLOAT,"invalid FFX output descriptor");
   // Preserve the original FFX descriptor and never invoke its original command list.
   const auto originalColor=current.color;
   auto candidate=current;candidate.color=converted;
   req(candidate.color.resource!=originalColor.resource&&current.color.resource==color.Get()&&
       candidate.commandList==current.commandList&&candidate.output.resource==current.output.resource,"descriptor changed");
   texComp=t.pipe(fused?L"runway-fused-linear.hlsl":L"runway-linear-texture.hlsl",3,1,5);
   consumer=t.pipe(L"runway-texture-read.hlsl",1,1,2);
   t.uavTex(texture,14);t.srvTex(texture,15);if(!direct){t.uav(linearResult,16);t.srvTex(color,17);}
   auto makeReadback=[&](){return t.buffer(UINT64(pixels)*16,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);};
   if(!direct){tr=makeReadback();to=makeReadback();ti=makeReadback();ts=makeReadback();}
   UINT dims[]={W,H};
   auto consume=[&](UINT srv,Res readback){
     t.bind(consumer,srv,16);t.l->SetComputeRoot32BitConstants(2,2,dims,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
     t.transition(linearResult,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
     t.l->CopyResource(readback.Get(),linearResult.Get());
     t.transition(linearResult,D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   };
   auto handoff=[&](UINT enabled,float exp,Res readback){
     ComposeConstants c{W,H,lp*Ch,enabled,exp};
     t.bind(texComp,10,14);t.l->SetComputeRoot32BitConstants(2,5,&c,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
     t.transition(texture,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
     consume(15,readback);
     t.transition(texture,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   };
   if(!direct){handoff(1,params.exposure,tr);handoff(0,params.exposure,to);handoff(1,0,ti);consume(17,ts);}
   if(queuedHandoff){
     queuedTexture=texture;
     auto td=texture->GetDesc();td.Width=W*2;td.Height=H*2;
     queuedTarget=t.resource(td,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
     queuedBuffer=t.buffer(UINT64(pixels)*64,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
     queuedRead=t.buffer(UINT64(pixels)*64,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
     if(!direct)upscale=t.pipe(L"runway-upscale-standin.hlsl",1,1,2);
     t.uavTex(queuedTarget,18);t.srvTex(queuedTarget,19);t.uav(queuedBuffer,20);
     // Final producer write; the separate consumer list will read this resource.
     ComposeConstants c{W,H,fused?dep:lp*Ch,direct&&!directOn?0u:1u,params.exposure};
     t.bind(texComp,10,14);t.l->SetComputeRoot32BitConstants(2,5,&c,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
     t.transition(queuedTexture,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
     if(!sameList)check(t.original->Reset(t.upAl.Get(),nullptr));
     queuedOriginal=current;queuedOriginal.upscaleSize={W*2,H*2};
     if(direct){queuedOriginal.motionVectorScale={-2,2};queuedOriginal.jitterOffset={0,0};queuedOriginal.frameTimeDelta=16.667f;queuedOriginal.cameraFovAngleVertical=1;}
     queuedOriginal.output=ffxApiGetResourceDX12(queuedTarget.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
     if(sameList){queuedOriginal.commandList=t.l.Get();}
     else{
     auto bind=[&](const ffxDispatchDescUpscale& o,ID3D12Resource* tex,bool order,bool accept,bool state){
        return lease.Bind(t.d.Get(),t.q.Get(),t.l.Get(),t.original.Get(),t.fence.Get(),t.signal+1,o,tex,order,accept,state);
     };
     req(!bind(queuedOriginal,queuedTexture.Get(),false,true,true),"unproven ordering admitted");
     req(!bind(queuedOriginal,queuedTexture.Get(),true,false,true),"unsupported backend admitted");
     req(!bind(queuedOriginal,queuedTexture.Get(),true,true,false),"unproven state admitted");
     req(!bind(queuedOriginal,color.Get(),true,true,true),"aliased input admitted");
     auto bad=queuedOriginal;bad.commandList=t.l.Get();
     req(!bind(bad,queuedTexture.Get(),true,true,true),"wrong consumer admitted");
     bad=queuedOriginal;bad.exposure=queuedOriginal.color;
     req(!bind(bad,queuedTexture.Get(),true,true,true),"unowned exposure admitted");
     bad=queuedOriginal;bad.reactive=queuedOriginal.depth;
     req(!bind(bad,queuedTexture.Get(),true,true,true),"unowned reactive mask admitted");
     bad=queuedOriginal;bad.transparencyAndComposition=queuedOriginal.depth;
     req(!bind(bad,queuedTexture.Get(),true,true,true),"unowned composition mask admitted");
     bad=queuedOriginal;bad.output.description.width++;
     req(!bind(bad,queuedTexture.Get(),true,true,true),"stale output descriptor admitted");
     bad=queuedOriginal;bad.upscaleSize.width--;
     req(!bind(bad,queuedTexture.Get(),true,true,true),"wrong target extent admitted");
     req(bind(queuedOriginal,queuedTexture.Get(),true,true,true),"lease denied");
     ffxDispatchDescUpscale early{};req(!lease.Candidate(t.original.Get(),early)&&!lease.Retire(),"early lease use");
     }
   }
   // The texture is referenced by recorded commands until completion.
   t.keep.push_back(texture);
 }
 if(!direct){t.transition(result,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
 t.bind(cnn,6,8);dispatch(4,dep,0,0,0,0,pixels*3);t.transition(result,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(br.Get(),result.Get());}
 if(queuedHandoff){
   ffxDispatchDescUpscale candidate{};HRESULT hr=S_OK;
   if(sameList){
     // This is an owned fixture simulating host-list recording, not a game hook.
     candidate=queuedOriginal;candidate.color=ffxApiGetResourceDX12(queuedTexture.Get(),FFX_API_RESOURCE_STATE_COMPUTE_READ);
     req(candidate.commandList==t.l.Get()&&queuedOriginal.color.resource==color.Get()&&candidate.color.resource!=color.Get(),"same-list candidate");
     std::vector<ComPtr<IUnknown>> deps;
     auto retain=[&](IUnknown* v){req(v!=nullptr,"host slot missing dependency");ComPtr<IUnknown> p=v;deps.push_back(p);};
     for(auto& r:t.keep)retain(r.Get());
     for(auto* r:{color.Get(),depth.Get(),motion.Get(),oldColor.Get(),oldDepth.Get(),packed.Get(),scratch.Get(),weights.Get(),queuedTexture.Get(),queuedTarget.Get(),queuedBuffer.Get(),queuedRead.Get()})retain(r);
     if(result)retain(result.Get());
     retain(t.heap.Get());retain(t.al.Get());
     for(auto* p:{&pack,&cnn,&texComp,&consumer}){retain(p->root.Get());retain(p->ps.Get());}
     auto reserve=[&](const Evidence& evidence,UINT64 generation,UINT64 nativeFrame){return hostSlot.Reserve(t.d.Get(),t.q.Get(),t.l.Get(),t.fence.Get(),generation,nativeFrame,t.signal+1,evidence,deps);};
     auto missing=ev;missing.ownership=false;
     req(!reserve(missing,frame+1,frame),"unproven host owner accepted");
     if(frame)req(!reserve(ev,frame,frame-1),"stale host generation accepted");
     req(reserve(ev,frame+1,frame),"host slot denied");
     req(!reserve(ev,frame+2,frame+1)&&!hostSlot.Retire(),"premature host slot reuse");
   }else{
   auto producer=t.l;
   hr=t.submit();
   req(lease.ProducerSubmitted(t.q.Get(),producer.Get(),t.fence.Get(),t.signal,hr),"producer receipt rejected");
   check(hr);
   req(lease.Pending()&&!lease.Retire(),"producer fence retired consumer resources");
   req(!lease.Candidate(producer.Get(),candidate),"wrong candidate list");
   req(lease.Candidate(t.original.Get(),candidate),"candidate denied");
   req(!lease.Candidate(t.original.Get(),candidate),"duplicate candidate");
   req(candidate.color.resource==queuedTexture.Get()&&queuedOriginal.color.resource==color.Get()&&
       candidate.output.resource==queuedTarget.Get()&&candidate.commandList==t.original.Get(),"candidate resource mismatch");
   // Same queue, separate lists, no intervening CPU wait.
   std::swap(t.l,t.original);
   }
   UINT dims[]={W*2,H*2};
#ifdef DECKBILD_FSR_DIRECT
   if(direct){
     const auto rc=provider->fn.Dispatch(&ctx,&candidate.header);
     std::cout<<"direct_fsr_dispatch_rc="<<rc<<"\n";
     if(rc!=FFX_API_RETURN_OK){
       // Failed consumer list must never be submitted. Drain the actual
       // producer before aborting this isolated process; no live fallback.
       if(!sameList)t.wait();std::cerr<<"actual SDK dispatch rejected\n";std::exit(4);
     }
   }else
#endif
   {t.bind(upscale,15,18);t.l->SetComputeRoot32BitConstants(2,2,dims,0);t.l->Dispatch((W*2+7)/8,(H*2+7)/8,1);}
   t.transition(queuedTarget,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   t.bind(consumer,19,20);t.l->SetComputeRoot32BitConstants(2,2,dims,0);t.l->Dispatch((W*2+7)/8,(H*2+7)/8,1);
   t.transition(queuedBuffer,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);
   t.l->CopyResource(queuedRead.Get(),queuedBuffer.Get());
   if(sameList){
     hr=t.submit();
     req(hostSlot.Submitted(t.q.Get(),t.l.Get(),t.fence.Get(),frame+1,t.signal,hr),"host receipt rejected");
     req(!hostSlot.Submitted(t.q.Get(),t.l.Get(),t.fence.Get(),frame+1,t.signal,hr),"duplicate receipt accepted");
     check(hr);t.wait();
     req(hostSlot.Retire()&&!hostSlot.Busy()&&!hostSlot.Retire(),"host slot retirement failed");
     std::cout<<"host_slot_frame="<<frame<<" exact_owner_receipt=1 retired=1\n";
   }
   else{
   req(!lease.Retire(),"retired before consumer submission");
   hr=t.submit();req(lease.ConsumerSubmitted(t.q.Get(),t.l.Get(),t.fence.Get(),t.signal,hr),"consumer receipt rejected");
   check(hr);t.wait();
   req(lease.Retire()&&!lease.Pending()&&!lease.Retire(),"consumer retirement failed");
   }
   t.save(queuedRead,out+"-queued-upscale.f32");
#ifdef DECKBILD_FSR_DIRECT
   if(direct){req(!pr&&!rr&&!br&&!linearResult&&!lr&&!lb&&!li&&!tr&&!to&&!ti&&!ts,"diagnostic allocation in direct route");req(!fused||!result,"fused intermediate unexpectedly allocated");if(fused)std::cout<<"fused_linear_frame="<<frame<<" intermediate_rgb_bytes=0 removed_bytes="<<UINT64(pixels)*12<<" removed_dispatches=1\n";t.debugCheck();if(sameList)std::cout<<"same_list_fsr=1 frame="<<frame<<" reset="<<reset<<" on="<<directOn<<" fence="<<t.signal<<" submissions=1 intermediate_cpu_wait=0\n";else std::cout<<"direct_fsr_status=dispatched provider="<<provider->name<<" id="<<provider->version<<" on="<<directOn<<" producer_fence="<<t.signal-1<<" consumer_fence="<<t.signal<<" intermediate_readbacks=0 intermediate_uploads=0 no_intermediate_cpu_wait=1\n";if(frames>1){
       historyColor=color;historyDepth=depth;historyFrame=frame;
       std::cout<<"sequence_frame="<<frame<<" reset="<<reset<<" consumer_fence="<<t.signal<<" gpu_history="<<gpuHistory<<" history_reuploads="<<(gpuHistory?0:2)<<"\n";
     }
     continue;}
#endif
   std::cout<<"queued_handoff=1 producer_fence="<<t.signal-1<<" consumer_fence="<<t.signal<<" no_intermediate_cpu_wait=1 early_denials=14\n";
 }else t.finish();t.save(pr,out+"-pack.f32");t.save(rr,out+"-on.f32");t.save(br,out+"-off.f32");t.save(lr,out+"-linear.f32");t.save(lb,out+"-linear-off.f32");t.save(li,out+"-linear-invalid.f32");if(textureHandoff){t.save(tr,out+"-texture.f32");t.save(to,out+"-texture-off.f32");t.save(ti,out+"-texture-invalid.f32");t.save(ts,out+"-original.f32");}t.debugCheck();
 std::cout<<"ffx_scene_pack_and_cnn_actual=1 reset="<<reset<<" pooled="<<pooled<<" feature_bytes="<<packed->GetDesc().Width<<" compact="<<compact<<" scratch_bytes="<<scratch->GetDesc().Width<<" texture_handoff="<<textureHandoff<<" fp16_color="<<fp16Color<<" invalid_descriptors_denied=15 dedicated_list=1 debug_layer=1\n";
 }
#ifdef DECKBILD_FSR_DIRECT
 req(provider->fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"context destroy failed");
 std::cout<<"sequence_contexts=1 completed_frames="<<frames<<" final_fence="<<t.signal<<"\n";
 RemoveDllDirectory(cookie);
#endif
 return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
