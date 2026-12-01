// Actual compiled proxy DLL smoke, separate from shader/NativeOutput fixtures.
// Windows WARP only, not a game, Wine or Proton compatibility claim.
#include <windows.h>
#include <dxgi1_6.h>
#include <d3d12.h>
#include <wrl/client.h>
#include <iostream>
#include <stdexcept>
#include <string>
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
    const bool wrapped=std::wstring(argv[2])==L"wrapped";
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
    ComPtr<ID3D12Device> device;check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)),"device");
    D3D12_COMMAND_QUEUE_DESC qd{};qd.Type=D3D12_COMMAND_LIST_TYPE_DIRECT;
    ComPtr<ID3D12CommandQueue> queue;check(device->CreateCommandQueue(&qd,IID_PPV_ARGS(&queue)),"queue");
    WNDCLASSW wc{};wc.lpfnWndProc=DefWindowProcW;wc.hInstance=GetModuleHandleW(nullptr);wc.lpszClassName=L"RealismProxySmoke";
    if(!RegisterClassW(&wc))throw std::runtime_error("register");
    HWND window=CreateWindowExW(0,wc.lpszClassName,L"Proxy smoke",WS_OVERLAPPEDWINDOW,0,0,640,480,nullptr,nullptr,wc.hInstance,nullptr);
    if(!window)throw std::runtime_error("window");
    DXGI_SWAP_CHAIN_DESC1 d{};d.Width=640;d.Height=480;d.Format=DXGI_FORMAT_R8G8B8A8_UNORM;d.SampleDesc.Count=1;d.BufferUsage=DXGI_USAGE_RENDER_TARGET_OUTPUT;d.BufferCount=2;d.SwapEffect=DXGI_SWAP_EFFECT_FLIP_DISCARD;
    for(int pass=0;pass<2;pass++){
      ComPtr<IDXGISwapChain1> sc;check(factory->CreateSwapChainForHwnd(queue.Get(),window,&d,nullptr,nullptr,&sc),"swapchain");
      if(fromProxy(sc.Get(),proxy)!=wrapped)throw std::runtime_error("swapchain wrapper state mismatch");
      ComPtr<IDXGISwapChain3> sc3;check(sc.As(&sc3),"swapchain3");check(sc.As(&a),"swapchain IUnknown");check(sc3.As(&b),"swapchain3 IUnknown");
      if(a.Get()!=b.Get())throw std::runtime_error("swapchain COM identity");
      a.Reset();b.Reset();
      check(sc3->SetColorSpace1(DXGI_COLOR_SPACE_RGB_FULL_G22_NONE_P709),"color");
      for(int frame=0;frame<4;frame++){check(sc->Present(0,DXGI_PRESENT_TEST),"test present");check(sc->Present(0,0),"present");}
      check(sc->ResizeBuffers(2,640,480,d.Format,0),"resize");
      check(sc->Present(0,0),"post-resize present");
      sc3.Reset();sc.Reset();
    }
    DestroyWindow(window);
    std::cout<<"actual_proxy_load_factory_swapchain_present_resize_release=passed wrapped="<<wrapped<<"\n";
    // Deliberately keep the proxy loaded until process exit.
    return 0;
}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
