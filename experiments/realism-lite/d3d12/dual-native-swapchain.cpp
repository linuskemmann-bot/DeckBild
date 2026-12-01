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
#include "presentation-queue.h"
#include "native-output.h"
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
// Exercise the real automatic NativeOutput controller with both embedded
// models and actual DXGI color-space success, not simulated selection alone.
int main(){try{
 if(!realism::HasAxialModel()||!realism::HasDirectHdrModel())throw std::runtime_error("dual models not embedded");
 HINSTANCE module=GetModuleHandleW(nullptr);WNDCLASSW wc{};wc.lpfnWndProc=DefWindowProcW;wc.hInstance=module;wc.lpszClassName=L"DeckBildDualFixture";
 if(!RegisterClassW(&wc))throw std::runtime_error("RegisterClassW");
 HWND hwnd=CreateWindowExW(0,wc.lpszClassName,L"DeckBild dual fixture",WS_OVERLAPPEDWINDOW,0,0,320,240,nullptr,nullptr,module,nullptr);
 if(!hwnd)throw std::runtime_error("CreateWindowExW");
 ComPtr<ID3D12Debug> debug;const bool debugEnabled=SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug)));
 if(debugEnabled)debug->EnableDebugLayer();
 ComPtr<IDXGIFactory4> factory;OK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
 ComPtr<IDXGIAdapter> warp;OK(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));
 ComPtr<ID3D12Device> dev;OK(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&dev)));
 ComPtr<ID3D12InfoQueue> info;if(debugEnabled)OK(dev.As(&info));
 D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
 ComPtr<ID3D12CommandQueue> queue;OK(dev->CreateCommandQueue(&qd,IID_PPV_ARGS(&queue)));
 ComPtr<ID3D12CommandAllocator> alloc;OK(dev->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&alloc)));
 ComPtr<ID3D12GraphicsCommandList> list;OK(dev->CreateCommandList(0,qd.Type,alloc.Get(),nullptr,IID_PPV_ARGS(&list)));OK(list->Close());
 ComPtr<ID3D12Fence> fence;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)));
 UINT64 serial=0;
 auto wait=[&](){
   OK(queue->Signal(fence.Get(),++serial));
   HANDLE event=CreateEventW(nullptr,FALSE,FALSE,nullptr);if(!event)throw std::runtime_error("event");
   auto hr=fence->SetEventOnCompletion(serial,event);if(FAILED(hr)){CloseHandle(event);check(hr,"fence");}
   auto result=WaitForSingleObject(event,30000);CloseHandle(event);
   if(result!=WAIT_OBJECT_0)throw std::runtime_error("fence timeout");OK(dev->GetDeviceRemovedReason());
 };
 auto begin=[&](){OK(alloc->Reset());OK(list->Reset(alloc.Get(),nullptr));};
 auto finish=[&](){OK(list->Close());ID3D12CommandList* ls[]={list.Get()};queue->ExecuteCommandLists(1,ls);wait();};
 struct Mode {DXGI_FORMAT format;DXGI_COLOR_SPACE_TYPE color;const char* name;bool scrgb,pq;float clear[4];};
 const Mode modes[]={
  {DXGI_FORMAT_R8G8B8A8_UNORM,DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709,"sdr",false,false,{.17f,.36f,.59f,.5f}},
  {DXGI_FORMAT_R16G16B16A16_FLOAT,DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709,"scrgb",true,false,{.375f,.625f,1.25f,.5f}},
  {DXGI_FORMAT_R10G10B10A2_UNORM,DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020,"pq",false,true,{.49f,.53f,.60f,1.f}}
 };
 for(const auto& mode:modes){
   DXGI_SWAP_CHAIN_DESC1 sd{};sd.Width=W;sd.Height=H;sd.Format=mode.format;sd.SampleDesc.Count=1;
   sd.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;sd.BufferCount=2;sd.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
   ComPtr<IDXGISwapChain1> sc1;OK(factory->CreateSwapChainForHwnd(queue.Get(),hwnd,&sd,nullptr,nullptr,&sc1));
   ComPtr<IDXGISwapChain3> sc;OK(sc1.As(&sc));
   UINT supported=0;OK(sc->CheckColorSpaceSupport(mode.color,&supported));
   if(!(supported&DXGI_SWAP_CHAIN_COLOR_SPACE_SUPPORT_FLAG_PRESENT))throw std::runtime_error(std::string("required test color unsupported ")+mode.name);
   realism::NativeOutput automatic(true,false,true);
   const auto bypass=realism::PresentationResult::Bypass,submitted=realism::PresentationResult::Submitted;
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)throw std::runtime_error("unknown encoding");
   automatic.Color(sc.Get(),mode.color,E_FAIL);
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)throw std::runtime_error("failed encoding");
   auto color=sc->SetColorSpace1(mode.color);OK(color);automatic.Color(sc.Get(),mode.color,color);
   ComPtr<ID3D12Resource> bb;OK(sc->GetBuffer(sc->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&bb)));
   auto d=bb->GetDesc();
   D3D12_DESCRIPTOR_HEAP_DESC rh{};rh.Type=D3D12_DESCRIPTOR_HEAP_TYPE_RTV;rh.NumDescriptors=1;
   ComPtr<ID3D12DescriptorHeap> rtv;OK(dev->CreateDescriptorHeap(&rh,IID_PPV_ARGS(&rtv)));
   auto handle=rtv->GetCPUDescriptorHandleForHeapStart();dev->CreateRenderTargetView(bb.Get(),nullptr,handle);
   D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};UINT rows=0;UINT64 rowBytes=0,bytes=0;
   dev->GetCopyableFootprints(&d,0,1,0,&fp,&rows,&rowBytes,&bytes);
   auto rb=buffer(dev.Get(),bytes,D3D12_HEAP_TYPE_READBACK,D3D12_RESOURCE_STATE_COPY_DEST);
   auto clear=[&](){
      begin();barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_RENDER_TARGET);
      list->ClearRenderTargetView(handle,mode.clear,0,nullptr);
      // A contrasting rectangle tests edge and nonuniform neighborhoods.
      float col[4]={mode.clear[0]*.5f,mode.clear[1]*.75f,mode.clear[2]*.8f,mode.clear[3]};
      D3D12_RECT rect{8,8,56,48};list->ClearRenderTargetView(handle,col,1,&rect);
      barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_PRESENT);finish();
   };
   auto read=[&](){
      begin();barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);
      D3D12_TEXTURE_COPY_LOCATION a{},b{};a.pResource=bb.Get();a.Type=D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX;b.pResource=rb.Get();b.Type=D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;b.PlacedFootprint=fp;
      list->CopyTextureRegion(&b,0,0,0,&a,nullptr);
      barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);finish();
      Image result(size_t(rowBytes)*rows);void* ptr=nullptr;D3D12_RANGE r{0,SIZE_T(bytes)},none{0,0};OK(rb->Map(0,&r,&ptr));
      for(UINT y=0;y<rows;y++)std::memcpy(result.data()+size_t(y)*rowBytes,static_cast<char*>(ptr)+fp.Offset+UINT64(y)*fp.Footprint.RowPitch,rowBytes);
      rb->Unmap(0,&none);return result;
   };
   clear();auto original=read();
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,false,true)!=bypass||
      automatic.PresentAuto(sc.Get(),queue.Get(),0,true,false)!=bypass||
      automatic.PresentAuto(sc.Get(),queue.Get(),DXGI_PRESENT_TEST,true,true)!=bypass||
      read()!=original)throw std::runtime_error("dual bypass changed image");
   realism::PresentationQueue reference(queue.Get(),d,mode.scrgb,mode.pq,false,!mode.scrgb&&!mode.pq,false,mode.scrgb||mode.pq);
   realism::PresentationPermit permit{true,true,true,!mode.scrgb&&!mode.pq,true,true,true,1.f};permit.scrgbCodeVerified=mode.scrgb;permit.pqCodeVerified=mode.pq;
   if(reference.Submit(bb.Get(),permit)!=submitted)throw std::runtime_error("explicit model reference");
   wait();if(!reference.Retire()||reference.Failed())throw std::runtime_error("reference retirement");
   auto expected=read();
   clear();if(read()!=original)throw std::runtime_error("clear not repeatable");
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=submitted)throw std::runtime_error("automatic model submission");
   wait();if(!automatic.Retire())throw std::runtime_error("automatic retirement");
   auto actual=read();
   if(actual!=expected||actual==original)throw std::runtime_error(std::string("wrong automatic model ")+mode.name);

   OK(sc->Present(0,0));wait();
   bb.Reset();
   // Resize success does not imply color-space success. The controller
   // remains bypassed until a fresh actual SetColorSpace1 succeeds.
   if(!automatic.BeginResize(sc.Get(),true)||!automatic.Stopped())throw std::runtime_error("resize did not disarm");
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)throw std::runtime_error("resize in progress");
   OK(sc->ResizeBuffers(2,W,H,mode.format,0));
   automatic.FinishResize(sc.Get(),S_OK);
   if(automatic.Stopped()||automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)throw std::runtime_error("resize inferred encoding");
   automatic.Color(sc.Get(),mode.color,E_FAIL);
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)throw std::runtime_error("failed post-resize color accepted");
   color=sc->SetColorSpace1(mode.color);OK(color);automatic.Color(sc.Get(),mode.color,color);
   OK(sc->GetBuffer(sc->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&bb)));
   dev->CreateRenderTargetView(bb.Get(),nullptr,handle);
   clear();if(read()!=original)throw std::runtime_error("resized input mismatch");
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=submitted)throw std::runtime_error("resize fresh color not rearmed");
   wait();if(!automatic.Retire()||read()!=expected)throw std::runtime_error("post-resize model mismatch");
   // Queue a real correction behind a deliberately unsignalled test fence.
   // Test-only queue gate; never used in the injected host.
   clear();
   ComPtr<ID3D12Fence> hold;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&hold)));
   OK(queue->Wait(hold.Get(),1));
   try {
      if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=submitted||
         !automatic.Pending()||!automatic.HasOutputResources())throw std::runtime_error("expected in-flight correction");
      if(automatic.Transition(sc.Get(),0)||!automatic.Stopped()||
         !automatic.Pending()||!automatic.HasOutputResources())throw std::runtime_error("premature retirement during stop");
      if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)
         throw std::runtime_error("stopped controller resubmitted");
   } catch (...) {hold->Signal(1);wait();automatic.Retire();throw;}
   OK(hold->Signal(1));wait();
   if(!automatic.Retire()||automatic.Pending()||automatic.HasOutputResources()||!automatic.Stopped())
      throw std::runtime_error("stopped controller retained completed resources");
   if(automatic.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)
      throw std::runtime_error("stopped controller rearmed");
   std::cout<<"dual_dxgi_format="<<mode.name<<" pending_stop_retained_until_fence=1 completed_stop_resources_released=1 no_resubmit=1\n";
   // Use a separate healthy controller for the existing failed resize test.
   realism::NativeOutput resizeFailure(true,false,true);
   resizeFailure.Color(sc.Get(),mode.color,sc->SetColorSpace1(mode.color));
   clear();
   if(resizeFailure.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=submitted)throw std::runtime_error("resize failure setup");
   wait();if(!resizeFailure.Retire())throw std::runtime_error("resize failure setup retirement");
   bb.Reset();
   if(!resizeFailure.BeginResize(sc.Get(),true))throw std::runtime_error("second resize begin");
   resizeFailure.FinishResize(sc.Get(),E_FAIL); // failure injection, no fake success
   color=sc->SetColorSpace1(mode.color);OK(color);resizeFailure.Color(sc.Get(),mode.color,color);
   if(!resizeFailure.Stopped()||resizeFailure.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=bypass)
       throw std::runtime_error("failed resize revived");
   if(!resizeFailure.Transition(sc.Get()))throw std::runtime_error("lifecycle not closed");
   std::cout<<"dual_dxgi_format="<<mode.name<<" correct_model_byte_exact=1 bypass_exact=1 transition_retired=1 resize_rearmed_after_fresh_color=1 failed_resize_bypass=1\n";
 }
 if(info)for(UINT64 i=0;i<info->GetNumStoredMessages();i++){
    SIZE_T size=0;OK(info->GetMessage(i,nullptr,&size));std::vector<unsigned char> data(size);
    auto* msg=reinterpret_cast<D3D12_MESSAGE*>(data.data());OK(info->GetMessage(i,msg,&size));
    if(msg->Severity==D3D12_MESSAGE_SEVERITY_ERROR||msg->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION)throw std::runtime_error(msg->pDescription);
 }
 DestroyWindow(hwnd);UnregisterClassW(wc.lpszClassName,module);
 std::cout<<"dual_dxgi_actual_output_verified=3 debug_layer="<<debugEnabled<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
