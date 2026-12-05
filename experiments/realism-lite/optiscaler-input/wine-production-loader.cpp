// Real packaged proxy load and forwarded DXGI call; no game or rendering.
#include <windows.h>
#include <dxgi1_2.h>
#include <cstdio>
#include <cstring>
int main(){
 HMODULE m=LoadLibraryW(L".\\dxgi.dll");
 if(!m){std::printf("LOAD_FAILED %lu\n",GetLastError());return 2;}
 auto create=reinterpret_cast<HRESULT(WINAPI*)(REFIID,void**)>(GetProcAddress(m,"CreateDXGIFactory1"));
 if(!create)return 3;
 std::puts("PRODUCTION_DLL_LOADED");std::fflush(stdout);
 IDXGIFactory1* factory=nullptr;
 HRESULT hr=create(__uuidof(IDXGIFactory1),reinterpret_cast<void**>(&factory));
 if(FAILED(hr)||!factory){std::printf("FACTORY_FAILED %08lx\n",(unsigned long)hr);return 4;}
 IDXGIAdapter1* adapter=nullptr;
 hr=factory->EnumAdapters1(0,&adapter);
 if(FAILED(hr)||!adapter){factory->Release();return 5;}
 DXGI_ADAPTER_DESC1 desc{};hr=adapter->GetDesc1(&desc);
 adapter->Release();factory->Release();
 if(FAILED(hr))return 6;
 std::puts("REAL_DXGI_FACTORY_AND_ADAPTER");std::fflush(stdout);
 char cmd[64]{};
 if(!std::fgets(cmd,sizeof(cmd),stdin)||std::strcmp(cmd,"quit\n"))return 7;
 // Let process exit normally. Do not unload a live detour library.
 return 0;
}
