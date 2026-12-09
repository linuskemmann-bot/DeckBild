// Isolated source-built FSR 3.1.4 fixture (WARP only).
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
using Microsoft::WRL::ComPtr;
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

#include "provider-owner-gate.h"
#include <filesystem>
#include <cmath>
#include <ffx_api/ffx_api.h>
#include <ffx_api/ffx_upscale.h>
#include <ffx_api/dx12/ffx_api_dx12.h>
template<class T>T proc(HMODULE dll,const char* name){auto p=GetProcAddress(dll,name);req(p!=nullptr,name);return reinterpret_cast<T>(p);}
std::vector<float> readTexture(Fixture& t,Res r,Res rb,UINT w,UINT h){
 auto d=r->GetDesc();D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows;UINT64 bytes,total;
 t.d->GetCopyableFootprints(&d,0,1,0,&fp,&rows,&bytes,&total);
 req(rows==h&&bytes==UINT64(w)*16&&total<=rb->GetDesc().Width,"readback extent");
 void* p=nullptr;D3D12_RANGE range{0,SIZE_T(total)};check(rb->Map(0,&range,&p));
 std::vector<float> out(size_t(w)*h*4);
 for(UINT y=0;y<h;y++)std::memcpy(out.data()+size_t(y)*w*4,(char*)p+fp.Offset+UINT64(y)*fp.Footprint.RowPitch,bytes);
 D3D12_RANGE no{0,0};rb->Unmap(0,&no);return out;
}
Res copyTexture(Fixture& t,Res r,D3D12_RESOURCE_STATES state){
 auto d=r->GetDesc();D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows;UINT64 bytes,total;
 t.d->GetCopyableFootprints(&d,0,1,0,&fp,&rows,&bytes,&total);
 auto rb=t.buffer(total,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
 t.transition(r,state,D3D12_RESOURCE_STATE_COPY_SOURCE);
 D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=rb.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;a.PlacedFootprint=fp;
 b.pResource=r.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;t.l->CopyTextureRegion(&a,0,0,0,&b,nullptr);
 t.transition(r,D3D12_RESOURCE_STATE_COPY_SOURCE,state);return rb;
}
int main(int argc,char** argv){try{
 req(argc==6,"usage: source-fixture absolute-dll output-prefix 64|80 plain|standalone|internal weights.f32");
 const std::string mode=argv[4];req(mode=="plain"||mode=="standalone"||mode=="internal"||mode=="fault"||mode=="lifetime"||mode=="lifetime-ref","mode");
 const auto weights=read(argv[5],1107);
 req(GetEnvironmentVariableA("DECKBILD_FSR_PHYSICAL_AMD",nullptr,0)==0,"WARP only");
 const auto path=std::filesystem::u8path(argv[1]);req(path.is_absolute(),"absolute research DLL");
 req(SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)!=0,"DLL search policy");
 HMODULE dll=LoadLibraryExW(path.c_str(),nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_DEFAULT_DIRS);
 req(dll!=nullptr,"source provider load");
 auto create=proc<decltype(&ffxCreateContext)>(dll,"ffxCreateContext");
 auto destroy=proc<decltype(&ffxDestroyContext)>(dll,"ffxDestroyContext");
 auto dispatch=proc<decltype(&ffxDispatch)>(dll,"ffxDispatch");
 auto query=proc<decltype(&ffxQuery)>(dll,"ffxQuery");
 auto configure=proc<decltype(&ffxConfigure)>(dll,"ffxConfigure");
 using namespace deckbild::provider314;
 const bool owned=mode=="internal"||mode=="fault"||mode=="lifetime";
 UINT W=std::stoul(argv[3]),H=64;req(W==64||W==80,"fixture profile");req((mode!="fault"&&mode!="lifetime"&&mode!="lifetime-ref")||W==64,"research profile");
 Fixture t;ffxContext ctx=nullptr;
 ffxCreateBackendDX12Desc backend{};backend.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_DX12;backend.device=t.d.Get();
 ffxCreateContextDescUpscale c{};c.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;c.header.pNext=&backend.header;
 c.maxRenderSize={W,H};c.maxUpscaleSize={W*2,H*2};
 req(create(&ctx,&c.header,nullptr)==FFX_API_RETURN_OK&&ctx,"create source FSR");
 ffxQueryGetProviderVersion version{};version.header.type=FFX_API_QUERY_DESC_TYPE_GET_PROVIDER_VERSION;
 req(query(&ctx,&version.header)==FFX_API_RETURN_OK&&version.versionName&&version.versionId,"provider query");
 std::cout<<"source_provider="<<version.versionName<<" id="<<version.versionId<<"\n";
 auto setOwner=[&](uint64_t action,OwnerLease& lease){
   ffxConfigureDescUpscaleKeyValue key{};key.header.type=FFX_API_CONFIGURE_DESC_TYPE_UPSCALE_KEYVALUE;
   key.key=OwnerKey;key.u64=action;key.ptr=&lease;return configure(&ctx,&key.header);
 };
 for(UINT frame=0;frame<(mode=="fault"?2u:(mode=="lifetime"||mode=="lifetime-ref")?20u:4u);frame++){
   if(frame){check(t.al->Reset());check(t.l->Reset(t.al.Get(),nullptr));t.keep.clear();}
   const size_t n=size_t(W)*H;std::vector<float> rgb(n*4),z(n),mv(n*2);
   for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){
     size_t i=size_t(y)*W+x;
     rgb[4*i]=float((x+3*frame)%32+1)/64.f;
     rgb[4*i+1]=float((y+frame)%32+1)/64.f;
     rgb[4*i+2]=float((x+y+frame)%16+1)/32.f;rgb[4*i+3]=1.f;
     z[i]=.25f+float((x+y)%8)/32.f;
     mv[2*i]=frame?-.25f:0.f;mv[2*i+1]=frame?.125f:0.f;
   }
   auto color=t.tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,rgb,4);
   auto depth=t.tex(W,H,DXGI_FORMAT_R32_FLOAT,z,1);
   auto motion=t.tex(W,H,DXGI_FORMAT_R32G32_FLOAT,mv,2);
   auto dd=color->GetDesc();dd.Width=W*2;dd.Height=H*2;dd.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
   auto output=t.resource(dd,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   ffxDispatchDescUpscale p{};p.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;p.commandList=t.l.Get();
   p.color=ffxApiGetResourceDX12(color.Get());p.depth=ffxApiGetResourceDX12(depth.Get());p.motionVectors=ffxApiGetResourceDX12(motion.Get());
   p.output=ffxApiGetResourceDX12(output.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);
   p.renderSize={W,H};p.upscaleSize={W*2,H*2};p.motionVectorScale={-2,2};
   p.frameTimeDelta=16.667f;p.preExposure=1.f;p.reset=frame==0||frame==2;
   p.cameraNear=.1f;p.cameraFar=(mode=="fault"&&frame==1)?101.f:100.f;p.cameraFovAngleVertical=1.f;p.viewSpaceToMetersFactor=1.f;
   if(mode=="fault")p.reset=true;
   // Independently record the original V11 shader chain outside the FSR backend
   // using the existing SRV-first / UAV-second root-constant ABI.
   Fixture::Pipe packPipe,cnnPipe,composePipe;
   Res packed,work,predicted,weight,corrected,oldColor,oldDepth;
   if((mode=="standalone"||mode=="lifetime-ref")&&W==64){
     oldColor=t.tex(W,H,DXGI_FORMAT_R32G32B32A32_FLOAT,rgb,4);
     oldDepth=t.tex(W,H,DXGI_FORMAT_R32_FLOAT,z,1);
     const UINT lp=(W/2)*(H/2),n=lp*16;
     packed=t.buffer((UINT64(lp)*11+UINT64(W)*H*4)*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
     work=t.buffer(UINT64(n)*2*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
     predicted=t.buffer(UINT64(W)*H*3*4,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true);
     weight=t.buffer(4428,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
     void* wp=nullptr;D3D12_RANGE no{0,0};check(weight->Map(0,&no,&wp));std::memcpy(wp,weights.data(),4428);weight->Unmap(0,nullptr);
     auto cd=color->GetDesc();cd.Flags=D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS;
     corrected=t.resource(cd,D3D12_HEAP_TYPE_DEFAULT,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
     packPipe=t.pipe(L"experiments/realism-lite/d3d12/runway-scene-pool.hlsl",5,1,20);
     cnnPipe=t.pipe(L"experiments/realism-lite/d3d12/runway-cnn.hlsl",2,2,12);
     composePipe=t.pipe(L"experiments/realism-lite/d3d12/runway-linear-texture.hlsl",3,1,5);
     t.srvTex(color,0);t.srvTex(depth,1);t.srvTex(motion,2);t.srvTex(oldColor,3);t.srvTex(oldDepth,4);t.uav(packed,5);
     t.srvBuf(packed,6);t.srvBuf(weight,7);t.uav(work,8);t.uav(predicted,9);
     t.srvTex(color,10);t.srvBuf(packed,11);t.srvBuf(predicted,12);t.uavTex(corrected,13);
     struct PC{UINT w,h,reset,linear;float a,b,pa,pb,sx,sy,jx,jy,e,pe,nearM,farM,pn,pf,guard,pad;};
     static_assert(sizeof(PC)==80);
     const float aa=100.f/(100.f-.1f),bb=-.1f*aa;
     const PC pc{W,H,1,1,aa,bb,aa,bb,-2,2,0,0,1,1,.1f,100.f,.1f,100.f,1,0};
     t.bind(packPipe,0,5);t.l->SetComputeRoot32BitConstants(2,20,&pc,0);t.l->Dispatch((W+15)/16,(H+15)/16,1);
     t.transition(packed,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
     t.bind(cnnPipe,6,8);
     auto run=[&](UINT stage,UINT src,UINT aux,UINT dst,UINT off,UINT count){
       const UINT c[]={stage,W,H,11,16,2,src,aux,dst,off,1,2};
       t.l->SetComputeRoot32BitConstants(2,12,c,0);t.l->Dispatch((count+127)/128,1,1);t.sync(work);
     };
     run(0,0,0,0,0,n);run(1,0,1,n,192,n);run(2,0,n,0,352,n);
     run(1,0,4,n,624,n);run(2,0,n,0,784,n);run(3,0,0,n,1056,lp*3);run(4,n,1,0,0,W*H*3);
     t.transition(predicted,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
     struct CC{UINT w,h,offset,enabled;float e;};const CC cc{W,H,lp*11,1,1};
     t.bind(composePipe,10,13);t.l->SetComputeRoot32BitConstants(2,5,&cc,0);t.l->Dispatch((W+7)/8,(H+7)/8,1);
     t.transition(corrected,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
     p.color=ffxApiGetResourceDX12(corrected.Get());
     std::cout<<"DB_V11_STANDALONE_RECORDED_9\n";
   }
   OwnerLease owner{};owner.fence=t.fence.Get();owner.queue=t.q.Get();owner.list=t.l.Get();owner.target=t.signal+1;
   if(mode=="lifetime"&&frame==0)
     req(dispatch(&ctx,&p.header)==FFX_API_RETURN_ERROR_RUNTIME_ERROR,"unarmed dispatch");
   if(owned)req(setOwner(OwnerArm,owner)==FFX_API_RETURN_OK,"owner arm");
   if(mode=="fault"&&frame==0){
     const auto first=dispatch(&ctx,&p.header);
     req(first==FFX_API_RETURN_ERROR_RUNTIME_ERROR,"fault did not propagate");
     const auto retry=dispatch(&ctx,&p.header);
     req(retry==FFX_API_RETURN_ERROR_RUNTIME_ERROR,"faulted context accepted retry");
     req(t.signal==0&&t.fence->GetCompletedValue()==0,"failed list was submitted");
     // Only this fixture owns the list and allocator. No queue submission.
     // Discard all recorded commands before releasing any dependent objects.
     check(t.l->Close());check(t.al->Reset());
     check(t.l->Reset(t.al.Get(),nullptr));check(t.l->Close());
     t.debugCheck();
     req(destroy(&ctx,nullptr)==FFX_API_RETURN_ERROR_RUNTIME_ERROR,"fault destroy before attestation");
     req(setOwner(OwnerDiscard,owner)==FFX_API_RETURN_OK,"owner discard attestation");
     req(destroy(&ctx,nullptr)==FFX_API_RETURN_OK,"destroy failed context");
     ctx=nullptr;
     t.keep.clear();t.debugCheck();
     std::cout<<"DB_V11_OWNER_DISCARD runtime_error=1 retry_denied=1 submitted=0 destroyed=1\n"<<std::flush;
     // Same process, new SDK context. Different far plane forces model bypass;
     // a successful retired frame proves recovery without retrying the bad list.
     req(create(&ctx,&c.header,nullptr)==FFX_API_RETURN_OK&&ctx,"create recovery context");
     continue;
   }
   req(dispatch(&ctx,&p.header)==FFX_API_RETURN_OK,"source FSR dispatch");
   auto inputRead=copyTexture(t,color,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   Res modelRead;if(corrected)modelRead=copyTexture(t,corrected,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
   auto outputRead=copyTexture(t,output,D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
   if(mode=="lifetime"&&frame==0){
     // Hold an actually submitted list on a separate test-only gate fence.
     // The owner retirement fence is signalled ONLY by its dedicated queue.
     ComPtr<ID3D12Fence> hold;check(t.d->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&hold)));
     check(t.q->Wait(hold.Get(),1));check(t.submit());
     const bool pending=t.fence->GetCompletedValue()==0;
     auto next=owner;next.target=2;
     const bool armDenied=setOwner(OwnerArm,next)==FFX_API_RETURN_ERROR_RUNTIME_ERROR;
     const bool dispatchDenied=dispatch(&ctx,&p.header)==FFX_API_RETURN_ERROR_RUNTIME_ERROR;
     const bool destroyDenied=destroy(&ctx,nullptr)==FFX_API_RETURN_ERROR_RUNTIME_ERROR;
     check(hold->Signal(1));t.wait();
     req(pending&&armDenied&&dispatchDenied&&destroyDenied&&t.fence->GetCompletedValue()==1,"pending owner gate");
     std::cout<<"DB_OWNER_PENDING_PASS queued=1 arm_denied=1 dispatch_denied=1 destroy_denied=1 retired=1\n";
   }else t.finish();
   t.debugCheck();
   auto in=readTexture(t,color,inputRead,W,H);
   req(std::memcmp(in.data(),rgb.data(),rgb.size()*sizeof(float))==0,"original color mutated");
   if(modelRead){auto model=readTexture(t,corrected,modelRead,W,H);req(std::all_of(model.begin(),model.end(),[](float x){return std::isfinite(x);})&&std::memcmp(model.data(),rgb.data(),rgb.size()*4)!=0,"model did not modify input");}
   auto result=readTexture(t,output,outputRead,W*2,H*2);
   req(std::all_of(result.begin(),result.end(),[](float x){return std::isfinite(x);})&&
       std::any_of(result.begin(),result.end(),[](float x){return x>.01f;}),"invalid output");
   std::ofstream out(std::string(argv[2])+"-"+std::to_string(frame)+".f32",std::ios::binary);
   out.write(reinterpret_cast<const char*>(result.data()),result.size()*sizeof(float));req(bool(out),"output write");
   std::cout<<"SOURCE_FRAME "<<frame<<" reset="<<p.reset<<" retired="<<(t.fence->GetCompletedValue()==t.signal)<<" input_unchanged=1\n";
 }
 req(destroy(&ctx,nullptr)==FFX_API_RETURN_OK,"destroy source context");t.debugCheck();FreeLibrary(dll);
 if(mode=="fault"){
    req(t.signal==1&&t.fence->GetCompletedValue()==1,"recovery retirement");
    std::cout<<"V2_SOURCE_V11_FAULT_FIXTURE_PASS discarded=1 recovery=1 fixture_only=1 runtime_approved=0\n";
 }else if(mode=="lifetime"||mode=="lifetime-ref"){
    req(t.signal==20&&t.fence->GetCompletedValue()==20,"lifetime retirement");
    std::cout<<"V2_SOURCE_V11_LIFETIME_FIXTURE_PASS 20 retired=20 fixture_only=1 runtime_approved=0\n";
 }else std::cout<<"V2_SOURCE_FSR_FIXTURE_PASS 4 fixture_only=1 runtime_approved=0\n";
 return 0;
}catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
