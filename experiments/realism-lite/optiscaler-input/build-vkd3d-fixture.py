"""Build the same real Detours/native-depth path for an isolated Wine/VKD3D run.
No FSR dispatch required: prove the actual D3D12 copy and retirement separately.
Never represent the test as a game or physical Steam Deck measurement.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("fixture anchor "+a[:80])
    return s.replace(a,b)
s=once(s,"static std::vector<unsigned char> runProvider(ID3D12Device* device,Provider& provider,Probe* probe,bool measured,std::array<UINT,45>* receipt){","static void runOwned(ID3D12Device* device,std::array<UINT,45>* receipt){\n const bool measured=true;")
s=once(s," auto context=provider.create(device,W,H);","")
a=s.index(" require(provider.fn.Dispatch(&context,&d.header)==FFX_API_RETURN_OK);")
b=s.index(" auto closed=work.l->Close();check(closed);",a)
s=s[:a]+s[b:]
s=once(s," ID3D12CommandList* batch[]={work.l.Get()};\n work.q->ExecuteCommandLists(1,batch);"," QueueWork preceding(device);check(preceding.l->Close());\n ID3D12CommandList* batch[]={preceding.l.Get(),work.l.Get()};\n work.q->ExecuteCommandLists(2,batch);")
s=once(s," require(provider.fn.DestroyContext(&context,nullptr)==FFX_API_RETURN_OK);","")
a=s.index(" std::vector<unsigned char> result(size_t(OH)*rowBytes);")
b=s.index("\n}",a)
s=s[:a]+s[b:]
a=s.index("int wmain(")
s=s[:a]+r'''
int wmain(){
 try{
  SetEnvironmentVariableA("SteamAppId","292030");
  SetEnvironmentVariableA("DECKBILD_REALISM_INSPECT","1");
  SetEnvironmentVariableA("DECKBILD_REALISM_SUBMIT_OBSERVE","1");
  require(GetProcAddress(GetModuleHandleW(L"ntdll.dll"),"wine_get_version")!=nullptr);
  testLease();
  std::cout<<"VKD3D_STAGE device"<<std::endl;
  ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
  ComPtr<ID3D12Device> device;
  for(UINT i=0;;++i){
    ComPtr<IDXGIAdapter1> adapter;
    if(factory->EnumAdapters1(i,&adapter)==DXGI_ERROR_NOT_FOUND)break;
    DXGI_ADAPTER_DESC1 desc{};check(adapter->GetDesc1(&desc));
    if(SUCCEEDED(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)))){
       std::cout<<"VKD3D_ADAPTER vendor="<<desc.VendorId<<" device="<<desc.DeviceId<<std::endl;break;
    }
  }
  require(device!=nullptr);require(GetModuleHandleW(L"d3d12core.dll")!=nullptr);
  std::cout<<"VKD3D_STAGE readback"<<std::endl;
  std::array<UINT,45> receipt{};runOwned(device.Get(),&receipt);
  check(device->GetDeviceRemovedReason());
  require(receipt[3]==256&&receipt[4]==8388480&&receipt[5]==43776);
  std::puts("PASS Wine VKD3D native depth-plane and signed motion values; two-list submission; controlled data only");
  return 0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}
}
'''
p.write_text(s)
