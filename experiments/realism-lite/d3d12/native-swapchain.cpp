// Owned native DXGI swapchain sample. No OptiScaler injection, no external game.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <dxgi1_6.h>
#include <d3d12.h>
#include <d3d12sdklayers.h>
#include <wrl/client.h>
#include <array>
#include <vector>
#include <iostream>
#include <fstream>
#include <stdexcept>
#include <string>
#include <cstdlib>
#include <memory>
#include <cstring>
#include "shadow-record.h"
using Microsoft::WRL::ComPtr;
static void check(HRESULT hr,const char* where){
 if(FAILED(hr))throw std::runtime_error(std::string(where)+" HRESULT "+std::to_string((unsigned)hr));
}
#define OK(x) check((x),#x)
constexpr UINT W=128,H=96;
using Image=std::vector<unsigned char>;
static Image fixture(){
 Image data(W*H*4);
 for(UINT y=0;y<H;y++)for(UINT x=0;x<W;x++){
  auto p=&data[(y*W+x)*4];
  if(x>=60&&x<68){p[0]=p[1]=p[2]=255;}
  else if(x<64){p[0]=26;p[1]=77;p[2]=229;}
  else {p[0]=178;p[1]=102;p[2]=51;}
  if(y>=84){p[0]=p[1]=p[2]=0;}
  p[3]=static_cast<unsigned char>(32+(x%160));
 }
 return data;
}
static void barrier(ID3D12GraphicsCommandList* l,ID3D12Resource* r,D3D12_RESOURCE_STATES a,D3D12_RESOURCE_STATES b){
 D3D12_RESOURCE_BARRIER v{};v.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;v.Transition.pResource=r;
 v.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;v.Transition.StateBefore=a;v.Transition.StateAfter=b;l->ResourceBarrier(1,&v);
}
static ComPtr<ID3D12Resource> buffer(ID3D12Device* dev,UINT64 n,D3D12_HEAP_TYPE type,D3D12_RESOURCE_STATES state){
 D3D12_HEAP_PROPERTIES heap{};heap.Type=type;heap.CreationNodeMask=heap.VisibleNodeMask=1;
 D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_BUFFER;d.Width=n;d.Height=1;d.DepthOrArraySize=1;d.MipLevels=1;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
 ComPtr<ID3D12Resource> r;OK(dev->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,state,nullptr,IID_PPV_ARGS(&r)));return r;
}
static void write(const char* path,const Image& img){
 std::ofstream out(path,std::ios::binary);out.write(reinterpret_cast<const char*>(img.data()),img.size());if(!out)throw std::runtime_error("write");
}
int main(){try{
 HINSTANCE module=GetModuleHandleW(nullptr);WNDCLASSW wc{};wc.lpfnWndProc=DefWindowProcW;wc.hInstance=module;wc.lpszClassName=L"RealismNativeTest";
 if(!RegisterClassW(&wc))throw std::runtime_error("RegisterClassW");
 HWND hwnd=CreateWindowExW(0,wc.lpszClassName,L"DeckBild native preview test",WS_OVERLAPPEDWINDOW,0,0,320,240,nullptr,nullptr,module,nullptr);
 if(!hwnd)throw std::runtime_error("CreateWindowExW");
 ComPtr<ID3D12Debug> debug;bool debugEnabled=SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)));
 if(debugEnabled)debug->EnableDebugLayer();
 ComPtr<IDXGIFactory4> factory;OK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
 ComPtr<IDXGIAdapter> warp;OK(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));
 ComPtr<ID3D12Device> dev;OK(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&dev)));
 ComPtr<ID3D12InfoQueue> info;if(debugEnabled)OK(dev.As(&info));
 D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
 ComPtr<ID3D12CommandQueue> queue;OK(dev->CreateCommandQueue(&qd,IID_PPV_ARGS(&queue)));
 DXGI_SWAP_CHAIN_DESC1 sd{};sd.Width=W;sd.Height=H;sd.Format=DXGI_FORMAT_R8G8B8A8_UNORM;sd.SampleDesc.Count=1;
 sd.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;sd.BufferCount=2;sd.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
 ComPtr<IDXGISwapChain1> sc1;OK(factory->CreateSwapChainForHwnd(queue.Get(),hwnd,&sd,nullptr,nullptr,&sc1));
 ComPtr<IDXGISwapChain3> sc;OK(sc1.As(&sc));
 UINT colors=0;OK(sc->CheckColorSpaceSupport(DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709,&colors));
 if(!(colors&DXGI_SWAP_CHAIN_COLOR_SPACE_SUPPORT_FLAG_PRESENT))throw std::runtime_error("SDR presentation unsupported");
 OK(sc->SetColorSpace1(DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709));
 ComPtr<ID3D12CommandAllocator> alloc;OK(dev->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&alloc)));
 ComPtr<ID3D12GraphicsCommandList> list;OK(dev->CreateCommandList(0,qd.Type,alloc.Get(),nullptr,IID_PPV_ARGS(&list)));OK(list->Close());
 ComPtr<ID3D12Fence> fence;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
 UINT64 serial=0;
 auto wait=[&](){
  OK(queue->Signal(fence.Get(),++serial));
  HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);if(!event)throw std::runtime_error("event");
  auto hr=fence->SetEventOnCompletion(serial,event);if(FAILED(hr)){CloseHandle(event);check(hr,"fence");}
  auto result=WaitForSingleObject(event,30000);CloseHandle(event);
  if(result!=WAIT_OBJECT_0)throw std::runtime_error("fence timeout");
  OK(dev->GetDeviceRemovedReason());
 };
 auto original=fixture();write("build/native-swapchain-original.rgba8",original);
 std::unique_ptr<realism::ShadowRecord> preview;
 Image previousOn;
 const UINT modes[]={0,1,2,0,2,1};
 for(UINT mode:modes){
  ComPtr<ID3D12Resource> bb;OK(sc->GetBuffer(sc->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&bb)));
  auto d=bb->GetDesc();D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,bytes=0;
  dev->GetCopyableFootprints(&d,0,1,0,&fp,&rows,&rowBytes,&bytes);
  auto upload=buffer(dev.Get(),bytes,D3D12_HEAP_TYPE_UPLOAD,D3D12_RESOURCE_STATE_GENERIC_READ);
  auto readback=buffer(dev.Get(),bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
  void* ptr=nullptr;D3D12_RANGE none{0,0};OK(upload->Map(0,&none,&ptr));
  for(UINT y=0;y<H;y++)std::memcpy(static_cast<char*>(ptr)+fp.Offset+UINT64(y)*fp.Footprint.RowPitch,original.data()+y*W*4,W*4);
  upload->Unmap(0,nullptr);
  OK(alloc->Reset());OK(list->Reset(alloc.Get(),nullptr));
  D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=bb.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;b.pResource=upload.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;b.PlacedFootprint=fp;
  barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
  list->CopyTextureRegion(&a,0,0,0,&b,nullptr);
  barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
  if(!preview)preview=std::make_unique<realism::ShadowRecord>(dev.Get(),d,true);
  // Mode 0: true bypass, mode 1: strength=0 (quantized identity),
  // mode 2: full preview strength. Copyback only in this owned sample.
  if(mode!=0){
    if(!preview->Record(list.Get(),bb.Get(),true,true,mode==1?0.f:1.f))throw std::runtime_error("preview");
    if(preview->Preview()->GetDesc().Format!=d.Format)throw std::runtime_error("format mismatch");
    barrier(list.Get(),preview->Preview(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_SOURCE);
    barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_DEST);
    list->CopyResource(bb.Get(),preview->Preview());
    barrier(list.Get(),preview->Preview(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_COPY_DEST,D3D12_RESOURCE_STATE_PRESENT);
  }
  barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);
  b.pResource=readback.Get();list->CopyTextureRegion(&b,0,0,0,&a,nullptr);
  barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);
  OK(list->Close());ID3D12CommandList* lists[]={list.Get()};queue->ExecuteCommandLists(1,lists);wait();
  if(mode!=0){
    if(preview->RecycleAfterCompletion(fence.Get(),serial+1))throw std::runtime_error("premature reuse accepted");
    if(!preview->RecycleAfterCompletion(fence.Get(),serial)||preview->RecycleAfterCompletion(fence.Get(),serial))throw std::runtime_error("reuse state");
  }
  Image actual(original.size());D3D12_RANGE range{0,SIZE_T(bytes)};OK(readback->Map(0,&range,&ptr));
  for(UINT y=0;y<H;y++)std::memcpy(actual.data()+y*W*4,static_cast<char*>(ptr)+fp.Offset+UINT64(y)*fp.Footprint.RowPitch,W*4);
  readback->Unmap(0,&none);
  if(mode<2&&actual!=original)throw std::runtime_error("bypass not byte exact");
  unsigned changed=0,maxDelta=0;
  for(size_t p=0;p<actual.size();p+=4){
    if(actual[p+3]!=original[p+3])throw std::runtime_error("alpha changed");
    for(int k=0;k<3;k++){
      unsigned delta=static_cast<unsigned>(std::abs(int(actual[p+k])-int(original[p+k])));
      if(delta>maxDelta)maxDelta=delta;if(delta)changed++;
    }
    UINT x=UINT(p/4)%W,y=UINT(p/4)/W;
    if((x==59||x==60||x==67||x==68||y>=84)&&std::memcmp(actual.data()+p,original.data()+p,4)!=0)
      throw std::runtime_error("high contrast edge changed");
  }
  if(mode==2){
    if(!changed||maxDelta>11)throw std::runtime_error("missing or excessive 8-bit correction");
    if(!previousOn.empty()&&actual!=previousOn)throw std::runtime_error("reused preview differs");
    previousOn=actual;
  }
  const char* names[]={"build/native-swapchain-off.rgba8","build/native-swapchain-zero.rgba8","build/native-swapchain-on.rgba8"};
  write(names[mode],actual);
  auto hr=sc->Present(0,0);check(hr,"Present");wait();
  std::cout<<"swapchain_mode="<<mode<<" changed_channels="<<changed<<" max_delta="<<maxDelta<<" present_hresult="<<static_cast<unsigned>(hr)<<"\n";
 }
 if(info){
  for(UINT64 i=0;i<info->GetNumStoredMessages();i++){
    SIZE_T size=0;OK(info->GetMessage(i,nullptr,&size));std::vector<unsigned char> data(size);
    auto* msg=reinterpret_cast<D3D12_MESSAGE*>(data.data());OK(info->GetMessage(i,msg,&size));
    if(msg->Severity==D3D12_MESSAGE_SEVERITY_ERROR||msg->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION){
      std::cerr<<msg->pDescription<<"\n";throw std::runtime_error("D3D12 debug error");
    }
  }
 }
 sc.Reset();sc1.Reset();DestroyWindow(hwnd);UnregisterClassW(wc.lpszClassName,module);
 std::cout<<"native_swapchain_modes_verified=6 debug_layer="<<debugEnabled<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
