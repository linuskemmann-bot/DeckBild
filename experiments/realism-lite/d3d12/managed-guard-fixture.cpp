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
#include "managed-preview-extracted.h"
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
 SetEnvironmentVariableA("SteamAppId","292030");
 SetEnvironmentVariableA("DECKBILD_REALISM_INSPECT","1");
 SetEnvironmentVariableA("DECKBILD_REALISM_AUTO_MODEL","1");
 SetEnvironmentVariableA("DECKBILD_REALISM_NATIVE_PROBE",nullptr);
 if(!RealismHost::PreviewOptIn())throw std::runtime_error("managed opt-in unavailable");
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
 DXGI_SWAP_CHAIN_DESC1 sd{};sd.Width=W;sd.Height=H;sd.Format=DXGI_FORMAT_R8G8B8A8_UNORM;sd.SampleDesc.Count=1;sd.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;sd.BufferCount=2;sd.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
 ComPtr<IDXGISwapChain1> sc1;OK(factory->CreateSwapChainForHwnd(queue.Get(),hwnd,&sd,nullptr,nullptr,&sc1));
 ComPtr<IDXGISwapChain3> sc;OK(sc1.As(&sc));
 auto color=sc->SetColorSpace1(DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709);OK(color);
 RealismHost::ConfirmColorSpace(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709,color);
 ShowWindow(hwnd,SW_SHOWNOACTIVATE);
 D3D12_DESCRIPTOR_HEAP_DESC rh{};rh.Type=D3D12_DESCRIPTOR_HEAP_TYPE_RTV;rh.NumDescriptors=1;
 ComPtr<ID3D12DescriptorHeap> rtv;OK(dev->CreateDescriptorHeap(&rh,IID_PPV_ARGS(&rtv)));
 auto handle=rtv->GetCPUDescriptorHandleForHeapStart();
 std::vector<std::string> messages;
 auto log=[&](const char* msg){messages.emplace_back(msg);std::cout<<"[12:00:00.000000] [I] DeckBild Realism managed: "<<msg<<"\n";};
 auto render=[&](){
   ComPtr<ID3D12Resource> bb;OK(sc->GetBuffer(sc->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&bb)));
   dev->CreateRenderTargetView(bb.Get(),nullptr,handle);
   begin();barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_RENDER_TARGET);
   const float col[]={.2f,.4f,.7f,1.f};list->ClearRenderTargetView(handle,col,0,nullptr);
   barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_PRESENT);finish();
 };
 auto frame=[&](){
   render();RealismHost::PresentPreview(sc.Get(),queue.Get(),true,0,log);
   auto hr=sc->Present(0,0);if(hr!=S_OK)throw std::runtime_error("managed ordinary present failed");
   wait();RealismHost::AfterPreviewPresent(sc.Get(),queue.Get(),true,0,hr);
 };
 for(unsigned j=0;j<realism::StartupGuard::WarmupFrames;j++){
   frame();
   if(RealismHost::Preview().output)throw std::runtime_error("effect allocated before warmup");
 }
 frame();
 auto& p=RealismHost::Preview();
 if(!p.output||p.output->SlotCount()!=1||p.submitted!=1)throw std::runtime_error("managed single-slot effect not submitted");
 UINT64 timed=0;double ms=0;
 if(!p.output->LastGpuTime(timed,ms)||!timed||ms<=0)throw std::runtime_error("managed completed GPU timing missing");
 frame();
 if(!p.timing.lastSerial)throw std::runtime_error("managed timing was not reported");
 // Stall the actual private correction queue behind a controlled fence.
 // No real present or resource release until the fence is opened.
 render();
 ComPtr<ID3D12Fence> gate;OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&gate)));
 OK(queue->Wait(gate.Get(),1));
 const auto before=p.submitted;
 bool admitted=false,retained=false,latched=false,noExtra=false;
 try {
   RealismHost::PresentPreview(sc.Get(),queue.Get(),true,0,log);
   admitted=p.output&&p.output->Pending()&&p.submitted==before+1;
   for(unsigned j=0;j<realism::StartupGuard::BusyLimit;j++)
     RealismHost::PresentPreview(sc.Get(),queue.Get(),true,0,log);
   retained=p.output&&p.output->Pending();
   latched=p.stopped&&p.guard.Stopped();noExtra=p.submitted==before+1;
 }catch(...){gate->Signal(1);throw;}
 OK(gate->Signal(1));wait();RealismHost::RetirePreview();
 if(!admitted||!retained||!latched||!noExtra||p.output)throw std::runtime_error("managed pending watchdog lifetime contract");
 std::cout<<"managed_pending_watchdog_actual=1 retained_until_fence=1 no_extra_submission=1\n";
 RealismHost::StopPreview(sc.Get());wait();RealismHost::RetirePreview();
 if(p.output||!p.stopped||!p.guard.Stopped())throw std::runtime_error("managed stop did not release resources");
 frame();if(p.output)throw std::runtime_error("managed rearmed after stop");
 bool submitted=false,timing=false;
 for(const auto& msg:messages){
   if(msg.rfind("managed_preview=submitted",0)==0)submitted=true;
   if(msg.rfind("managed_gpu_timing",0)==0)timing=true;
 }
 if(!submitted||!timing)throw std::runtime_error("managed evidence absent");
 if(info)for(UINT64 j=0;j<info->GetNumStoredMessages();j++){
   SIZE_T size=0;OK(info->GetMessage(j,nullptr,&size));std::vector<unsigned char> data(size);
   auto* msg=reinterpret_cast<D3D12_MESSAGE*>(data.data());OK(info->GetMessage(j,msg,&size));
   if(msg->Severity==D3D12_MESSAGE_SEVERITY_ERROR||msg->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION)throw std::runtime_error(msg->pDescription);
 }
 sc.Reset();sc1.Reset();DestroyWindow(hwnd);UnregisterClassW(wc.lpszClassName,module);
 std::cout<<"managed_guard_actual_warp=passed warmup=120 single_slot=1 completed_gpu_timing=1 stop_released=1 debug_layer="<<debugEnabled<<"\n";
 return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
