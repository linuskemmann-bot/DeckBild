"""Build a controlled caller of the unmodified production DXGI/FFX proxy.
The executable must never contain a DeckBild journal, detour or receipt writer.
Only the reviewed production DLL can emit native evidence.
"""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
s=(here/"live-readback-fixture.cpp").read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("fixture anchor "+a[:100])
    s=s.replace(a,b)
once('#include "DeckBildLiveReadback.h"\n','')
once("UINT w,UINT h,ComPtr<ID3D12DescriptorHeap>& heap){","UINT w,UINT h,ComPtr<ID3D12DescriptorHeap>& heap,float lo,float hi){")
once(",.25f,71,1,&rects[0]",",lo,71,1,&rects[0]")
once(",.75f,93,1,&rects[1]",",hi,93,1,&rects[1]")
once("static std::vector<unsigned char> runProvider(ID3D12Device* device,Provider& provider,Probe* probe,bool measured,std::array<UINT,45>* receipt){",
     "static std::vector<unsigned char> runProvider(ID3D12Device* device,Provider& provider,UINT round){")
once(" DeckBildLiveReadback::Journal journal;\n std::array<char,33> run{};std::memset(run.data(),'a',32);\n","")
once(" journal.HooksReady(true,work.l.Get());journal.Reset(work.l.Get(),opened);","")
once("planarDepth(device,work.l.Get(),W,H,depthHeap)","planarDepth(device,work.l.Get(),W,H,depthHeap,.125f*(1+round%3),.5f+.125f*(1+round%3))")
s=s.replace(";journal.Barriers(work.l.Get(),1,&split);",";")
once("d.reset=false;","d.reset=round==3;")
# The proxy synthesizes GET_PROVIDER_VERSION. Require the exact native
# backend query receipt instead, emitted immediately after real creation.
once(" auto context=provider.create(device,W,H);",''' ffxOverrideVersion v{};v.header.type=FFX_API_DESC_TYPE_OVERRIDE_VERSION;v.versionId=provider.version;
 ffxCreateContextDescUpscaleVersion hv{};hv.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE_VERSION;
 hv.version=FFX_UPSCALER_VERSION;hv.header.pNext=&v.header;
 ffxCreateBackendDX12Desc backend{};backend.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_BACKEND_DX12;
 backend.header.pNext=&hv.header;backend.device=device;
 ffxCreateContextDescUpscale u{};u.header.type=FFX_API_CREATE_CONTEXT_DESC_TYPE_UPSCALE;
 u.header.pNext=&backend.header;u.flags=FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE|FFX_UPSCALE_ENABLE_DEPTH_INVERTED|FFX_UPSCALE_ENABLE_AUTO_EXPOSURE;
 u.maxRenderSize={W,H};u.maxUpscaleSize={W*2,H*2};
 ffxContext context=nullptr;
 auto created=provider.fn.CreateContext(&context,&u.header,nullptr);
 std::cout<<"PRODUCTION_CONTEXT_RC "<<created<<std::endl;
 require(created==FFX_API_RETURN_OK&&context);''')
a=s.index(" // The helper actually recorded COPY_DEST")
b=s.index(" require(provider.fn.Dispatch(&context,&d.header)==FFX_API_RETURN_OK);",a)
s=s[:a]+s[b:]
once(" auto closed=work.l->Close();check(closed);journal.Close(work.l.Get(),closed);"," auto closed=work.l->Close();check(closed);")
a=s.index(" ID3D12CommandList* batch[]={work.l.Get()};")
b=s.index(" check(work.q->Signal(work.fence.Get(),1));",a)
s=s[:a]+''' QueueWork preceding(device);check(preceding.l->Close());
 ID3D12CommandList* batch[]={preceding.l.Get(),work.l.Get()};
 work.q->ExecuteCommandLists(2,batch);
'''+s[b:]
a=s.index(" if(measured){",s.index("require(provider.fn.DestroyContext"))
b=s.index(" std::vector<unsigned char> result",a)
s=s[:a]+''' check(work.a->Reset());check(work.l->Reset(work.a.Get(),nullptr));check(work.l->Close());
'''+s[b:]
a=s.index("static void testLease()")
s=s[:a]+r'''
int wmain(int argc,wchar_t**argv){
 try{
  require(argc==3);
  require(GetModuleHandleW(L"dxgi.dll")!=nullptr);
  require(GetProcAddress(GetModuleHandleW(L"ntdll.dll"),"wine_get_version")!=nullptr);
  std::cout<<"PRODUCTION_STAGE device"<<std::endl;
  ComPtr<IDXGIFactory4> factory;check(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
  ComPtr<ID3D12Device> device;
  for(UINT i=0;;++i){
    ComPtr<IDXGIAdapter1> adapter;
    if(factory->EnumAdapters1(i,&adapter)==DXGI_ERROR_NOT_FOUND)break;
    if(SUCCEEDED(D3D12CreateDevice(adapter.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device))))break;
  }
  require(device!=nullptr);require(GetModuleHandleW(L"d3d12core.dll")!=nullptr);
  std::cout<<"PRODUCTION_STAGE provider"<<std::endl;
  auto dll=std::filesystem::absolute(argv[1]);
  Provider provider(dll.c_str());
  std::string version="3.1.6";require(selectVersion(provider,device.Get(),version));
  std::cout<<"PRODUCTION_PROVIDER "<<version<<std::endl;
  std::cout<<"PRODUCTION_SELECTED_ID "<<provider.version<<std::endl;
  for(UINT round=0;round<4;++round){
   if(round)Sleep(5300);
   std::cout<<"PRODUCTION_STAGE dispatch round="<<round+1<<std::endl;
   auto output=runProvider(device.Get(),provider,round);
   check(device->GetDeviceRemovedReason());
   auto path=std::filesystem::path(argv[2]);path+=L"-";path+=std::to_wstring(round);path+=L".bin";
   std::ofstream out(path,std::ios::binary|std::ios::trunc);
   out.write(reinterpret_cast<const char*>(output.data()),std::streamsize(output.size()));require(bool(out));
   std::cout<<"PRODUCTION_DISPATCH_COMPLETE round="<<round+1<<std::endl;
  }
  std::cout<<"PRODUCTION_READY_FOR_IDENTITY"<<std::endl;
  char cmd[32]{};require(std::fgets(cmd,sizeof(cmd),stdin)&&!std::strcmp(cmd,"quit\n"));
  return 0;
 }catch(const std::exception& e){std::fprintf(stderr,"%s\n",e.what());return 1;}
}
'''
for forbidden in ("DeckBildLiveReadback","journal.","ReportAdmission","freshPermit","live_depth_motion","FIXTURE stage=","DetourAttach"):
    assert forbidden not in s,forbidden
Path(sys.argv[1]).write_text(s)
print("PASS caller contains no measurement journal, lease producer, detour, or receipt writer")
