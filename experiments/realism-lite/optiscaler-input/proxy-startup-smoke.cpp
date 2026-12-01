// Actual compiled proxy DLL smoke, separate from shader/NativeOutput fixtures.
// Windows WARP only, not a game, Wine or Proton compatibility claim.
#include <windows.h>
#include <dxgi1_6.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <iostream>
#include <stdexcept>
#include <string>
#include <memory>
#include <utility>
#include <d3d12sdklayers.h>
using Microsoft::WRL::ComPtr;
static void check(HRESULT hr,const char* what){if(FAILED(hr)){std::cerr<<what<<" HRESULT="<<std::hex<<hr<<"\n";throw std::runtime_error(what);}}
static bool fromProxy(IUnknown* p,HMODULE proxy){
    HMODULE owner=nullptr;
    auto vt=*reinterpret_cast<void***>(p);
    return GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
        reinterpret_cast<LPCWSTR>(vt[0]),&owner)&&owner==proxy;
}
int wmain(int argc,wchar_t**argv){try{
    if(argc!=3)throw std::runtime_error("path and expected wrapper flag required");
    const bool effect=std::wstring(argv[2])==L"effect";
    const bool wrapped=effect||std::wstring(argv[2])==L"wrapped";
    HMODULE proxy=LoadLibraryW(argv[1]);
    if(!proxy){std::cerr<<"LoadLibrary error="<<GetLastError()<<"\n";return 1;}
    using Factory=HRESULT(WINAPI*)(UINT,REFIID,void**);
    auto create=reinterpret_cast<Factory>(GetProcAddress(proxy,"CreateDXGIFactory2"));
    if(!create)throw std::runtime_error("factory export missing");
    ComPtr<IDXGIFactory4> factory;check(create(0,IID_PPV_ARGS(&factory)),"factory");
    if(fromProxy(factory.Get(),proxy)!=wrapped)throw std::runtime_error("factory wrapper state mismatch");
    ComPtr<IUnknown>a,b;check(factory.As(&a),"factory IUnknown");
    ComPtr<IDXGIFactory2> f2;check(factory.As(&f2),"factory2");check(f2.As(&b),"factory2 IUnknown");
    if(a.Get()!=b.Get())throw std::runtime_error("factory COM identity");
    ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)),"WARP");
    ComPtr<ID3D12Debug> debug; if(SUCCEEDED(D3D12GetDebugInterface(IID_PPV_ARGS(&debug))))debug->EnableDebugLayer();
    ComPtr<ID3D12Device> device;check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)),"device");
    D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
    ComPtr<ID3D12CommandQueue> queue;check(device->CreateCommandQueue(&qd,IID_PPV_ARGS(&queue)),"queue");
    WNDCLASSW wc{};wc.lpfnWndProc=DefWindowProcW;wc.hInstance=GetModuleHandleW(nullptr);wc.lpszClassName=L"RealismProxySmoke";
    if(!RegisterClassW(&wc))throw std::runtime_error("register");
    HWND window=CreateWindowExW(0,wc.lpszClassName,L"Proxy smoke",WS_OVERLAPPEDWINDOW,0,0,640,480,nullptr,nullptr,wc.hInstance,nullptr);
    if(!window)throw std::runtime_error("window");
    DXGI_SWAP_CHAIN_DESC1 d{};d.Width=640;d.Height=480;d.Format=DXGI_FORMAT_R8G8B8A8_UNORM;d.SampleDesc.Count=1;d.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;d.BufferCount=2;d.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
    ComPtr<ID3D12Fence> fence;check(device->CreateFence(0,D3D12_FENCE_FLAG_NONE,IID_PPV_ARGS(&fence)),"fence");
    UINT64 serial=0;
    auto wait=[&](){
       check(queue->Signal(fence.Get(),++serial),"signal");
       HANDLE ev=CreateEventW(nullptr,FALSE,FALSE,nullptr);
       if(!ev)throw std::runtime_error("event");
       auto hr=fence->SetEventOnCompletion(serial,ev);
       if(FAILED(hr)){CloseHandle(ev);check(hr,"completion");}
       auto result=WaitForSingleObject(ev,30000);CloseHandle(ev);
       if(result!=WAIT_OBJECT_0)throw std::runtime_error("GPU timeout");
       check(device->GetDeviceRemovedReason(),"device removal");
    };
    ComPtr<ID3D12CommandAllocator> allocator;
    check(device->CreateCommandAllocator(qd.Type,IID_PPV_ARGS(&allocator)),"allocator");
    ComPtr<ID3D12GraphicsCommandList> list;
    check(device->CreateCommandList(0,qd.Type,allocator.Get(),nullptr,IID_PPV_ARGS(&list)),"list");
    check(list->Close(),"initial close");
    D3D12_DESCRIPTOR_HEAP_DESC rh{};rh.Type=D3D12_DESCRIPTOR_HEAP_TYPE_RTV;rh.NumDescriptors=1;
    ComPtr<ID3D12DescriptorHeap> rtv;check(device->CreateDescriptorHeap(&rh,IID_PPV_ARGS(&rtv)),"rtv");
    auto render=[&](IDXGISwapChain3* sc){
       ComPtr<ID3D12Resource> bb;check(sc->GetBuffer(sc->GetCurrentBackBufferIndex(),IID_PPV_ARGS(&bb)),"buffer");
       auto handle=rtv->GetCPUDescriptorHandleForHeapStart();device->CreateRenderTargetView(bb.Get(),nullptr,handle);
       check(allocator->Reset(),"reset allocator");check(list->Reset(allocator.Get(),nullptr),"reset list");
       D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;b.Transition.pResource=bb.Get();
       b.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;b.Transition.StateBefore=D3D12_RESOURCE_STATE_PRESENT;b.Transition.StateAfter=D3D12_RESOURCE_STATE_RENDER_TARGET;
       list->ResourceBarrier(1,&b);const float color[]={.17f,.36f,.59f,1.f};list->ClearRenderTargetView(handle,color,0,nullptr);
       std::swap(b.Transition.StateBefore,b.Transition.StateAfter);list->ResourceBarrier(1,&b);
       check(list->Close(),"close render");ID3D12CommandList* cmds[]={list.Get()};queue->ExecuteCommandLists(1,cmds);wait();
    };
    ShowWindow(window,SW_SHOWNOACTIVATE);
    for(int pass=0;pass<(effect?1:2);pass++){
      ComPtr<IDXGISwapChain1> sc;check(factory->CreateSwapChainForHwnd(queue.Get(),window,&d,nullptr,nullptr,&sc),"swapchain");
      if(fromProxy(sc.Get(),proxy)!=wrapped)throw std::runtime_error("swapchain wrapper state mismatch");
      ComPtr<IDXGISwapChain3> sc3;check(sc.As(&sc3),"swapchain3");check(sc.As(&a),"swapchain IUnknown");check(sc3.As(&b),"swapchain3 IUnknown");
      if(a.Get()!=b.Get())throw std::runtime_error("swapchain COM identity");
      a.Reset();b.Reset();
      check(sc3->SetColorSpace1(DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709),"color");
      for(int frame=0;frame<(effect?132:4);frame++){
         if(effect)render(sc3.Get());
         check(sc->Present(0,DXGI_PRESENT_TEST),"test present");
         auto hr=sc->Present(0,0);check(hr,"present");
         if(effect&&hr!=S_OK)throw std::runtime_error("effect warmup requires S_OK presents");
         wait();
      }
      check(sc->ResizeBuffers(2,640,480,d.Format,0),"resize");
      if(effect)render(sc3.Get());
      check(sc->Present(0,0),"post-resize present");wait();
      sc3.Reset();sc.Reset();
    }
    ComPtr<ID3D12InfoQueue> info;
    if(debug&&SUCCEEDED(device.As(&info)))for(UINT64 j=0;j<info->GetNumStoredMessages();j++){
       SIZE_T bytes=0;check(info->GetMessage(j,nullptr,&bytes),"message size");
       auto data=std::make_unique<unsigned char[]>(bytes);auto* msg=reinterpret_cast<D3D12_MESSAGE*>(data.get());
       check(info->GetMessage(j,msg,&bytes),"message");
       if(msg->Severity==D3D12_MESSAGE_SEVERITY_ERROR||msg->Severity==D3D12_MESSAGE_SEVERITY_CORRUPTION)throw std::runtime_error(msg->pDescription);
    }
    DestroyWindow(window);
    std::cout<<"actual_proxy_load_factory_swapchain_present_resize_release=passed wrapped="<<wrapped<<"\n";
    // Deliberately keep the proxy loaded until process exit.
    return 0;
}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
