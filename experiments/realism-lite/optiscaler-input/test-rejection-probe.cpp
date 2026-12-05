// Diagnostic fixture only: actual D3D12 resource, no submission/readback.
#include "DeckBildLiveReadback.h"
#include <dx12/ffx_api_dx12.h>
#include <dxgi1_4.h>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <stdexcept>
using namespace DeckBildLiveReadback;
static void check(bool v,const char* s){if(!v)throw std::runtime_error(s);}
#define REQUIRE(x) check(bool(x),#x)
int main(){
 try{
  SetEnvironmentVariableA("SteamAppId","292030");
  SetEnvironmentVariableA("DECKBILD_REALISM_INSPECT","1");
  SetEnvironmentVariableA("DECKBILD_REALISM_SUBMIT_OBSERVE","1");
  REQUIRE(enabled());
  ComPtr<IDXGIFactory4> factory;REQUIRE(SUCCEEDED(CreateDXGIFactory1(IID_PPV_ARGS(&factory))));
  ComPtr<IDXGIAdapter> warp;REQUIRE(SUCCEEDED(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp))));
  ComPtr<ID3D12Device> device;REQUIRE(SUCCEEDED(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device))));
  ComPtr<ID3D12CommandAllocator> allocator;REQUIRE(SUCCEEDED(device->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT,IID_PPV_ARGS(&allocator))));
  ComPtr<ID3D12GraphicsCommandList> list;REQUIRE(SUCCEEDED(device->CreateCommandList(0,D3D12_COMMAND_LIST_TYPE_DIRECT,allocator.Get(),nullptr,IID_PPV_ARGS(&list))));
  auto resource=[&](DXGI_FORMAT format,UINT16 mips,D3D12_RESOURCE_FLAGS flags){
    D3D12_RESOURCE_DESC d{};d.Dimension=D3D12_RESOURCE_DIMENSION_TEXTURE2D;d.Width=853;d.Height=533;d.DepthOrArraySize=1;d.MipLevels=mips;d.Format=format;d.SampleDesc.Count=1;d.Layout=D3D12_TEXTURE_LAYOUT_UNKNOWN;d.Flags=flags;
    D3D12_HEAP_PROPERTIES heap{};heap.Type=D3D12_HEAP_TYPE_DEFAULT;heap.CreationNodeMask=heap.VisibleNodeMask=1;
    ComPtr<ID3D12Resource> r;REQUIRE(SUCCEEDED(device->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&d,D3D12_RESOURCE_STATE_COMMON,nullptr,IID_PPV_ARGS(&r))));return r;
  };
  auto z=resource(DXGI_FORMAT_R32_FLOAT,1,D3D12_RESOURCE_FLAG_NONE);
  // Deliberate legal alternative descriptor; not a claim about Witcher.
  auto m=resource(DXGI_FORMAT_R16G16_FLOAT,2,D3D12_RESOURCE_FLAG_ALLOW_SIMULTANEOUS_ACCESS);
  auto c=resource(DXGI_FORMAT_R16G16B16A16_FLOAT,1,D3D12_RESOURCE_FLAG_NONE);
  auto o=resource(DXGI_FORMAT_R16G16B16A16_FLOAT,1,D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS);
  ffxDispatchDescUpscale d{};d.header.type=FFX_API_DISPATCH_DESC_TYPE_UPSCALE;d.commandList=list.Get();d.depth=ffxApiGetResourceDX12(z.Get());d.motionVectors=ffxApiGetResourceDX12(m.Get());d.color=ffxApiGetResourceDX12(c.Get());d.output=ffxApiGetResourceDX12(o.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);d.renderSize={853,533};d.motionVectorScale={853,533};
  wchar_t exe[32768]{};auto n=GetModuleFileNameW(nullptr,exe,32768);REQUIRE(n&&n<32768);
  auto lease=std::filesystem::path(exe).parent_path()/"DeckBildLiveMeasurement.lease";
  struct Remove {std::filesystem::path p;~Remove(){std::error_code e;std::filesystem::remove(p,e);}} cleanup{lease};
  FILETIME ft{};GetSystemTimeAsFileTime(&ft);ULARGE_INTEGER t{};t.LowPart=ft.dwLowDateTime;t.HighPart=ft.dwHighDateTime;
  auto now=(t.QuadPart-116444736000000000ull)/10000000ull;
  char expiry[16]{};snprintf(expiry,sizeof(expiry),"%011llu",static_cast<unsigned long long>(now+12));
  {std::ofstream f(lease,std::ios::binary);f<<"DBLIVE1 "<<std::string(32,'a')<<" "<<expiry<<"\n";REQUIRE(bool(f));}
  std::array<char,33> run{};REQUIRE(freshPermit(run));
  Journal journal;Admission a{};REQUIRE(!journal.Record(&d.header,5000,run,&a));REQUIRE(a.code==AdmissionCode::MotionFormat);
  unsigned emitted=0;
  auto log=[&](const char* msg){++emitted;std::cout<<"DeckBild Realism live texture rejection: "<<msg<<"\n";};
  journal.ExplainRejectedTexture(&d.header,run,a,log);REQUIRE(emitted==1);
  journal.ExplainRejectedTexture(&d.header,run,a,log);REQUIRE(emitted==1);
  Result r{};REQUIRE(!journal.Poll(r)&&journal.Status().phase==0);
  REQUIRE(SUCCEEDED(list->Close()));
  REQUIRE(SUCCEEDED(device->GetDeviceRemovedReason()));
  std::cout<<"PASS real rejected texture, diagnostic emitted without submission, copy or admission\n";
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
