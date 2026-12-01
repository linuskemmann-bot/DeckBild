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
#include "../architecture/slot-completion-v1.h"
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
 realism::GpuTimingStats stats;
 if(!stats.Add(1,1.0)||stats.Add(1,9.0)||!stats.Add(2,3.0)||
    stats.count!=2||stats.mean!=2.0||stats.minimum!=1.0||stats.maximum!=3.0||stats.Add(3,-1.0))
     throw std::runtime_error("GPU timing statistics");
 stats.ClearWindow();
 if(stats.count||stats.Add(2,1.0)||!stats.Add(3,4.0)||stats.mean!=4.0)
     throw std::runtime_error("GPU timing window");
 std::cout<<"gpu_timing_statistics_verified=1\n";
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
 std::unique_ptr<realism::PresentationQueue> preview;
 Image previousOn;
 realism::NativeOutput native(true);
 unsigned corrected=0;
 deckbild::neural::SessionGuard fixtureGuard;
 deckbild::neural::SlotCompletion fixtureCompletion;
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
  // Submit the upload first. The same queue then orders the real reusable
  // presentation controller and the test-only readback. No CPU wait between.
  OK(list->Close());ID3D12CommandList* uploadLists[]={list.Get()};queue->ExecuteCommandLists(1,uploadLists);
  // Separate test allocator: never reset upload allocator while GPU may use it.
  ComPtr<ID3D12CommandAllocator> readAlloc;OK(dev->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&readAlloc)));
  ComPtr<ID3D12GraphicsCommandList> readList;OK(dev->CreateCommandList(0,qd.Type,readAlloc.Get(),nullptr,IID_PPV_ARGS(&readList)));
  if(!preview)preview=std::make_unique<realism::PresentationQueue>(queue.Get(),d,false,false,true);
  realism::PresentationPermit permit{mode!=0,true,true,true,true,true,true,mode==1?0.f:1.f};
  // Every missing permission must leave the image unmodified.
  bool realism::PresentationPermit::*gates[]={&realism::PresentationPermit::enabled,&realism::PresentationPermit::outputAuthorized,
    &realism::PresentationPermit::presentStateVerified,&realism::PresentationPermit::sdrCodeVerified,
    &realism::PresentationPermit::queueOrderVerified,&realism::PresentationPermit::hudPolicyAccepted,
    &realism::PresentationPermit::nativeFrameOrderVerified};
  for(auto gate:gates){
    auto denied=permit;denied.*gate=false;
    if(preview->Submit(bb.Get(),denied)!=realism::PresentationResult::Bypass)throw std::runtime_error("unverified presentation accepted");
  }
  // An explicit GPU gate proves busy behaviour deterministically, without
  // submitting overlapping work or releasing resources while still in flight.
  ComPtr<ID3D12Fence> gate;
  const bool stockMode=mode==2&&corrected++==1;
  deckbild::neural::Ticket ticket{};
  realism::PresentationQueue::Receipt before{};
  if(mode==2&&!stockMode){
    // Isolated fixture: we own the entire rendering chain and know the
    // input/output extent, encoding, absence of FG, and queue order. Warmup,
    // capability flags and budget below are TEST ONLY, not Deck measurements.
    namespace n=deckbild::neural;
    if(!fixtureGuard.Begin(1))throw std::runtime_error("fixture session start");
    for(uint64_t i=1;i<=120;i++)fixtureGuard.Presented(1,i,true);
    n::Frame frame{};frame.session=1;frame.frame=121;
    frame.render=frame.output=frame.input={W,H};frame.model={(W+3)/4,(H+3)/4};
    frame.kind=n::FrameKind::Native;frame.stage=n::Stage::Presentation;frame.encoding=n::Encoding::SdrCode;
    frame.encodingVerified=frame.ownershipVerified=frame.queueVerified=frame.statesVerified=frame.lifetimeVerified=frame.colorReadable=true;
    n::Capabilities caps{};caps.verifiedBackend=caps.authorizedModel=caps.hardwareMeasured=caps.sdr=caps.colorBaseline=caps.presentation=true;
    caps.maxModel=frame.model;caps.peakBytes=64ull*1024*1024;
    n::Policy policy{};policy.mode=n::Mode::ColorBaseline;
    policy.explicitConsent=policy.runtimeApproved=policy.hudAccepted=policy.externalFGOff=true;
    policy.availableBytes=128ull*1024*1024;policy.correctionBudgetMs=4;policy.measuredP95Ms=1;
    ticket=fixtureGuard.Admit(frame,caps,policy);
    if(!ticket||!fixtureGuard.InFlight())throw std::runtime_error("fixture ticket denied");
    before=preview->Evidence();
    OK(dev->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&gate)));OK(queue->Wait(gate.Get(),1));
  }
  realism::PresentationResult result;
  if(stockMode){
    if(native.Present(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("unknown native color space accepted");
    native.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020,S_OK);
    if(native.Present(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Bypass||
       native.Present(sc.Get(),queue.Get(),0,true,true,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("PQ authorization accepted RGBA8");
    native.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709,S_OK);
    if(native.Present(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Bypass||
       native.Present(sc.Get(),queue.Get(),0,true,true,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("scRGB authorization accepted RGBA8");
    native.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709,S_OK);
    if(native.Present(sc.Get(),queue.Get(),0,false,true)!=realism::PresentationResult::Bypass||
       native.Present(sc.Get(),queue.Get(),0,true,false)!=realism::PresentationResult::Bypass||
       native.Present(sc.Get(),queue.Get(),DXGI_PRESENT_TEST,true,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("native permission accepted");
    if(native.PresentAuto(sc.Get(),queue.Get(),0,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("auto-color missing consent");
    result=native.PresentAuto(sc.Get(),queue.Get(),0,true,true);
  } else result=preview->Submit(bb.Get(),permit);
  bool busyOK=true;
  if(gate){
    UINT64 pendingSerial=0;double pendingMs=0;
    busyOK=!preview->LastGpuTime(pendingSerial,pendingMs)&&preview->Pending()&&!preview->Retire()&&
      preview->Submit(bb.Get(),permit)==realism::PresentationResult::Busy;
    const auto evidence=preview->Evidence();
    const bool receiptOK=evidence.submitted==1&&evidence.retired==0&&evidence.timing==0&&
        evidence.pending&&evidence.signaled&&evidence.retained&&!evidence.faulted&&!evidence.deviceLost;
    const bool bound=fixtureCompletion.Bind(fixtureGuard,ticket,before,evidence);
    const bool stillPending=!fixtureCompletion.Poll(fixtureGuard,evidence)&&fixtureGuard.InFlight();
    OK(gate->Signal(1)); // release the test gate before assertions can throw
    if(!receiptOK||!bound||!stillPending)throw std::runtime_error("invalid pending fence/guard receipt");
  }
  if(!busyOK)throw std::runtime_error("busy slot reused");
  if(result!=(mode==2?realism::PresentationResult::Submitted:realism::PresentationResult::Bypass))
    throw std::runtime_error("unexpected presentation result");
  barrier(readList.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_COPY_SOURCE);
  b.pResource=readback.Get();readList->CopyTextureRegion(&b,0,0,0,&a,nullptr);
  barrier(readList.Get(),bb.Get(),D3D12_RESOURCE_STATE_COPY_SOURCE,D3D12_RESOURCE_STATE_PRESENT);
  OK(readList->Close());ID3D12CommandList* readLists[]={readList.Get()};queue->ExecuteCommandLists(1,readLists);wait();
  if(!preview->Retire()||preview->Pending()||preview->Failed()||!native.Retire())throw std::runtime_error("preview retirement failed");
  if(gate){
    const auto evidence=preview->Evidence();
    if(evidence.submitted!=1||evidence.retired!=1||evidence.pending||evidence.retained||
       !evidence.signaled||evidence.faulted||evidence.deviceLost)throw std::runtime_error("invalid completed fence receipt");
    if(preview->TimingAvailable()&&evidence.timing!=evidence.retired)throw std::runtime_error("timestamp receipt mismatch");
    std::cout<<"single_slot_fence_receipt_verified=1\n";
    if(!fixtureCompletion.Poll(fixtureGuard,evidence)||fixtureGuard.InFlight()||
       fixtureCompletion.Poll(fixtureGuard,evidence))throw std::runtime_error("exact ticket retirement failed");
    const bool validTiming=evidence.timing==evidence.retired&&std::isfinite(evidence.gpuMs)&&evidence.gpuMs>0;
    if(fixtureGuard.Stopped()==validTiming)throw std::runtime_error("guard timing fail-closed mismatch");
    std::cout<<"single_slot_session_guard_warp_verified=1 fixture_policy=1 valid_timestamp="<<validTiming<<"\n";
    UINT64 sampleSerial=0;double sampleMs=0;
    if(preview->TimingAvailable()){
      if(!preview->LastGpuTime(sampleSerial,sampleMs)||sampleSerial!=1||!std::isfinite(sampleMs)||sampleMs<0)
        throw std::runtime_error("invalid GPU timestamp sample");
      std::cout<<"presentation_gpu_timestamp_ms="<<sampleMs<<" software_warp=1\n";
    }else std::cout<<"presentation_gpu_timestamp_skipped=unsupported\n";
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
  if(stockMode){
    UINT64 nativeSerial=0;double nativeMs=0;
    if(preview->TimingAvailable()&&(!native.LastGpuTime(nativeSerial,nativeMs)||nativeSerial!=1||
       !std::isfinite(nativeMs)||nativeMs<0))throw std::runtime_error("native GPU timestamp missing");
    if(native.LastGpuTime(nativeSerial,nativeMs))std::cout<<"native_gpu_timestamp_ms="<<nativeMs<<" software_warp=1\n";
  }
  if(stockMode)std::cout<<"stock_native_output_matches_shared_controller=1\n";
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
 // A real resize must not be blocked by a retained old backbuffer.
 if(!preview->Retire()||!native.Transition(sc.Get())||!native.Stopped())throw std::runtime_error("pending at resize");
 if(native.Present(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Bypass)throw std::runtime_error("native transition failed closed");
 OK(sc->ResizeBuffers(2,W,H,DXGI_FORMAT_R8G8B8A8_UNORM,0));
 preview.reset();
 std::cout<<"presentation_queue_resize_verified=1\n";
 sc.Reset();sc1.Reset();
 // Optional owned FP16 swapchain: never fake a successful SetColorSpace1.
 // WARP runners without a supported presentation color space report SKIP,
 // not a successful scRGB DXGI test. The mandatory FP16 queue fixture still runs.
 sd.Format=DXGI_FORMAT_R16G16B16A16_FLOAT;
 HRESULT createHDR=factory->CreateSwapChainForHwnd(queue.Get(),hwnd,&sd,nullptr,nullptr,&sc1);
 if(SUCCEEDED(createHDR)){
   OK(sc1.As(&sc));
   UINT hdrSupport=0;
   HRESULT support=sc->CheckColorSpaceSupport(DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709,&hdrSupport);
   if(SUCCEEDED(support)&&(hdrSupport&DXGI_SWAP_CHAIN_COLOR_SPACE_SUPPORT_FLAG_PRESENT)){
     HRESULT color=sc->SetColorSpace1(DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709);
     OK(color);
     realism::NativeOutput hdr;
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("unknown HDR color accepted");
     hdr.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709,E_FAIL);
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("failed HDR color accepted");
     hdr.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709,color);
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Bypass||
        hdr.Present(sc.Get(),queue.Get(),0,false,true,true)!=realism::PresentationResult::Bypass||
        hdr.Present(sc.Get(),queue.Get(),0,true,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("HDR authorization missing");
     // Initialize buffer deterministically on original direct queue.
     ComPtr<ID3D12Resource> bb;OK(sc->GetBuffer(sc->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&bb)));
     D3D12_DESCRIPTOR_HEAP_DESC rh{};rh.Type=D3D12_DESCRIPTOR_HEAP_TYPE_RTV;rh.NumDescriptors=1;
     ComPtr<ID3D12DescriptorHeap> rtv;OK(dev->CreateDescriptorHeap(&rh,IID_PPV_ARGS(&rtv)));
     auto handle=rtv->GetCPUDescriptorHandleForHeapStart();dev->CreateRenderTargetView(bb.Get(),nullptr,handle);
     OK(alloc->Reset());OK(list->Reset(alloc.Get(),nullptr));
     barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_RENDER_TARGET);
     const float clear[]={.375f,.625f,1.25f,.5f};list->ClearRenderTargetView(handle,clear,0,nullptr);
     barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_PRESENT);
     OK(list->Close());ID3D12CommandList* clearLists[]={list.Get()};queue->ExecuteCommandLists(1,clearLists);wait();
     if(hdr.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Submitted)
       throw std::runtime_error("authorized scRGB submission failed");
     wait();if(!hdr.Retire())throw std::runtime_error("HDR retirement");
     OK(sc->Present(0,0));wait();
     // A real successful color switch is required to arm another mode.
     // Injecting a failure notification must not unlock SDR or PQ.
     hdr.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020,E_FAIL);
     if(hdr.Present(sc.Get(),queue.Get(),DXGI_PRESENT_TEST,true,true,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("HDR test-present accepted");
     bb.Reset();
     if(!hdr.Transition(sc.Get())||!hdr.Stopped())throw std::runtime_error("HDR lifecycle stop");
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("HDR transition accepted");
     std::cout<<"native_scrgb_dxgi_verified=1\n";
   }else std::cout<<"native_scrgb_dxgi_skipped=unsupported_color_space\n";
 }else std::cout<<"native_scrgb_dxgi_skipped=swapchain_creation_failed\n";
 sc.Reset();sc1.Reset();
 // Optional owned HDR10 PQ swapchain: never fake a successful SetColorSpace1.
 // WARP runners without a supported presentation color space report SKIP,
 // not a successful scRGB DXGI test. The mandatory FP16 queue fixture still runs.
 sd.Format=DXGI_FORMAT_R10G10B10A2_UNORM;
 D3D12_FEATURE_DATA_FORMAT_SUPPORT pqSupport{sd.Format};
 OK(dev->CheckFeatureSupport(D3D12_FEATURE_FORMAT_SUPPORT,&pqSupport,sizeof(pqSupport)));
 HRESULT createPQ=(pqSupport.Support2&D3D12_FORMAT_SUPPORT2_UAV_TYPED_STORE)?factory->CreateSwapChainForHwnd(queue.Get(),hwnd,&sd,nullptr,nullptr,&sc1):E_NOTIMPL;
 if(SUCCEEDED(createPQ)){
   OK(sc1.As(&sc));
   UINT hdrSupport=0;
   HRESULT support=sc->CheckColorSpaceSupport(DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020,&hdrSupport);
   if(SUCCEEDED(support)&&(hdrSupport&DXGI_SWAP_CHAIN_COLOR_SPACE_SUPPORT_FLAG_PRESENT)){
     HRESULT color=sc->SetColorSpace1(DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020);
     OK(color);
     realism::NativeOutput hdr;
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("unknown HDR color accepted");
     hdr.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020,E_FAIL);
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("failed HDR color accepted");
     hdr.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G2084_NONE_P2020,color);
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Bypass||
        hdr.Present(sc.Get(),queue.Get(),0,true,true,true)!=realism::PresentationResult::Bypass||
        hdr.Present(sc.Get(),queue.Get(),0,true,true,true,true)!=realism::PresentationResult::Bypass||
        hdr.Present(sc.Get(),queue.Get(),0,false,true,false,true)!=realism::PresentationResult::Bypass||
        hdr.Present(sc.Get(),queue.Get(),0,true,false,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("HDR authorization missing");
     // Initialize buffer deterministically on original direct queue.
     ComPtr<ID3D12Resource> bb;OK(sc->GetBuffer(sc->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&bb)));
     D3D12_DESCRIPTOR_HEAP_DESC rh{};rh.Type=D3D12_DESCRIPTOR_HEAP_TYPE_RTV;rh.NumDescriptors=1;
     ComPtr<ID3D12DescriptorHeap> rtv;OK(dev->CreateDescriptorHeap(&rh,IID_PPV_ARGS(&rtv)));
     auto handle=rtv->GetCPUDescriptorHandleForHeapStart();dev->CreateRenderTargetView(bb.Get(),nullptr,handle);
     OK(alloc->Reset());OK(list->Reset(alloc.Get(),nullptr));
     barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_PRESENT,D3D12_RESOURCE_STATE_RENDER_TARGET);
     const float clear[]={.49f,.53f,.60f,1.f};list->ClearRenderTargetView(handle,clear,0,nullptr);
     barrier(list.Get(),bb.Get(),D3D12_RESOURCE_STATE_RENDER_TARGET,D3D12_RESOURCE_STATE_PRESENT);
     OK(list->Close());ID3D12CommandList* clearLists[]={list.Get()};queue->ExecuteCommandLists(1,clearLists);wait();
     if(hdr.PresentAuto(sc.Get(),queue.Get(),0,true,true)!=realism::PresentationResult::Submitted)
       throw std::runtime_error("authorized PQ submission failed");
     wait();if(!hdr.Retire())throw std::runtime_error("HDR retirement");
     OK(sc->Present(0,0));wait();
     // A real successful color switch is required to arm another mode.
     // Injecting a failure notification must not unlock SDR or PQ.
     hdr.Color(sc.Get(),DXGI_COLOR_SPACE_RGB_FULL_G10_NONE_P709,E_FAIL);
     if(hdr.Present(sc.Get(),queue.Get(),DXGI_PRESENT_TEST,true,true,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("HDR test-present accepted");
     bb.Reset();
     if(!hdr.Transition(sc.Get())||!hdr.Stopped())throw std::runtime_error("HDR lifecycle stop");
     if(hdr.Present(sc.Get(),queue.Get(),0,true,true,false,true)!=realism::PresentationResult::Bypass)
       throw std::runtime_error("HDR transition accepted");
     std::cout<<"native_pq_dxgi_verified=1\n";
   }else std::cout<<"native_pq_dxgi_skipped=unsupported_color_space\n";
 }else std::cout<<"native_pq_dxgi_skipped=format_or_swapchain_unsupported\n";
 if(info){
   for(UINT64 i=0;i<info->GetNumStoredMessages();i++){
     SIZE_T size=0;OK(info->GetMessage(i,nullptr,&size));std::vector<unsigned char> data(size);
     auto* msg=reinterpret_cast<D3D12_MESSAGE*>(data.data());OK(info->GetMessage(i,msg,&size));
     if(msg->Severity==D3D12_MESSAGE_SEVERITY_ERROR||msg->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION)
       throw std::runtime_error(msg->pDescription);
   }
 }
 sc.Reset();sc1.Reset();DestroyWindow(hwnd);UnregisterClassW(wc.lpszClassName,module);
 std::cout<<"native_swapchain_modes_verified=6 debug_layer="<<debugEnabled<<"\n";return 0;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}}
