"""Independent owner caller for the isolated DLL review export.
No V11 recorder, shader inference or fake DLL receipts in this executable.
"""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
research=here.parent/"d3d12"
out=Path(sys.argv[1])
s=(research/"alpha-device-format-fixture.cpp").read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("fixture anchor "+a[:100])
    s=s.replace(a,b)
once('#include "runway-ffx-fixture.cpp"','#include "alpha-native-owner-base.cpp"')
once('#include "runway-alpha-session.h"','#include "runway-host-restore.h"\n#include "alpha-native-review-abi.h"')
# SDK ffxLoadFunctions is empty without _WINDOWS; guard the standalone build.
once('#include "runway-fsr-provider.h"', '#ifndef _WINDOWS\n#error Standalone native review caller requires _WINDOWS for SDK function loading\n#endif\n#include "runway-fsr-provider.h"')
# The public proxy synthesizes GET_PROVIDER_VERSION. Do not equate it
# with the selected backend identity. Open in the actual review DLL
# independently queries the real context and refuses non-3.1.6.
once('#include "runway-fsr-provider.h"', '#include "alpha-native-review-provider.h"')
provider=(research/"runway-fsr-provider.h").read_text()
identity='   req(fn.Query(&c,&q.header)==FFX_API_RETURN_OK&&q.versionId==version&&q.versionName&&std::string(q.versionName)==name,"provider identity mismatch");'
assert provider.count(identity)==1
provider=provider.replace(identity,'''   const auto publicRc=fn.Query(&c,&q.header);
   std::cout<<"PUBLIC_PROXY_VERSION rc="<<publicRc<<" id="<<q.versionId<<" name="<<(q.versionName?q.versionName:"null")<<" selected_id="<<version<<std::endl;
   // This is diagnostic only; the actual native review Open is mandatory.
''')
(out.parent/"alpha-native-review-provider.h").write_text(provider)
once('template<unsigned Limit> int run(int argc,char** argv){try{','int main(int argc,char** argv){try{')
once('req(mode=="bypass"||mode=="off"||mode=="on"||mode=="guard"||mode=="limit"||mode=="zero","mode");','req(mode=="bypass"||mode=="limit"||mode=="probe","mode");')
once(' BasicAlphaSession<Limit> session(t.d.Get(),ctx);session.Enable(mode!="bypass");', ''' auto module=GetModuleHandleW(L"dxgi.dll");
 req(module!=nullptr,"native proxy not loaded");
 auto call=reinterpret_cast<alpha_review::Call>(GetProcAddress(module,"DeckBildAlphaReviewV1"));
 req(call!=nullptr,"isolated DLL review export absent");
 alpha_review::Packet open;open.op=alpha_review::Open;open.device=t.d.Get();open.context=&ctx;open.enable=mode!="bypass";
 req(call(&open)==1&&open.session,"native review session creation / actual provider version");
 std::cout<<"NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6"<<std::endl;''')
once('   const bool active=mode=="off"||mode=="on"||mode=="zero"||(mode=="limit"&&frame==0);','   const bool active=mode!="bypass"&&frame==0;')
once('   current.viewSpaceToMetersFactor=mode=="zero"?0.f:1.f;','   current.viewSpaceToMetersFactor=0.f;')
a=s.index('   AlphaFrame permit{};')
b=s.index('   t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,2);',a)
s=s[:a]+'''   alpha_review::Packet packet;
   packet.session=open.session;packet.op=alpha_review::Dispatch;packet.context=&ctx;packet.frame=&current;
   packet.list=t.l.Get();packet.pipeline=consumer.ps.Get();packet.compute=consumer.root.Get();packet.graphics=graphics.Get();
   packet.heap=t.heap.Get();packet.srv=output.Get();packet.uav=dst.Get();
   packet.srvHandle=t.gpu(19).ptr;packet.uavHandle=t.gpu(20).ptr;packet.generation=gen;packet.nativeFrame=frame;
   packet.width=OW;packet.height=OH;packet.probe=active;packet.loadKnown=mode=="limit"&&frame>0;packet.gpuPercent=packet.loadKnown?75:0;packet.loadFrame=0;
   t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,0);
   req(call(&packet)==1&&packet.result==FFX_API_RETURN_OK&&!packet.fault,"native DLL FFX dispatch");
   t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);
   req(packet.recorded==UINT(active)&&packet.restored==UINT(active)&&packet.busy==UINT(active),"native DLL active/bypass decision");
   const UINT expectedRoute=mode=="bypass"?alpha_review::RouteDisabled:(active?alpha_review::RouteNeural:alpha_review::RouteBudget);
   req(packet.route==expectedRoute,"native DLL exact alpha route");
'''+s[b:]
once('if(active)req(session.Close(t.l.Get(),hr),"close receipt");','if(active){packet.op=alpha_review::Closed;packet.status=hr;req(call(&packet)==1,"native close");}')
once('if(active)req(session.AfterExecute(t.q.Get(),1,batch),"actual submit receipt");','if(active){packet.op=alpha_review::Executed;packet.queue=t.q.Get();packet.count=1;packet.batch=batch;req(call(&packet)==1,"native submit");}')
once('if(active)req(!session.Retire(),"retirement before reset");','if(active){packet.op=alpha_review::Retire;req(call(&packet)==0&&packet.busy&&!packet.costValid,"native retirement before reset");}')
a=s.index('   if(active){\n     req(session.Reset')
b=s.index('   t.keep.clear();',a)
s=s[:a]+'''   if(active){
      packet.op=alpha_review::Reset;packet.status=hr;req(call(&packet)==1,"native reset");
      packet.op=alpha_review::Retire;req(call(&packet)==1&&!packet.busy&&packet.costValid&&packet.costFrame==frame&&std::isfinite(packet.costMs)&&packet.costMs>0&&(mode!="limit"||packet.costMs>2.0),"native retired cost receipt");
   }
   std::cout<<"NATIVE_ALPHA_FRAME mode="<<mode<<" frame="<<frame<<" recorded="<<packet.recorded<<" restored="<<packet.restored
     <<" route="<<packet.route<<" load_known="<<packet.loadKnown<<" gpu_percent="<<packet.gpuPercent<<" cost_valid="<<packet.costValid<<" cost_frame="<<packet.costFrame<<" cost_ms="<<packet.costMs<<" retired=1 fixture_only=1 runtime_approved=0\\n";
'''+s[b:]
once(' check(t.l->Close());req(provider.fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"destroy context");',' open.op=alpha_review::Dispose;req(call(&open)==1&&!open.session,"native review disposal");\n check(t.l->Close());req(provider.fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"destroy context");')
a=s.index('\nint main(int argc,char** argv){\n // WARP software tests')
s=s[:a]+'\n'
for forbidden in ("HostRecorder","BasicAlphaSession","AlphaFrame permit","session.Dispatch","deckbild-qualified-weights.h"):
    assert forbidden not in s,forbidden
out.write_text(s)
# The independent caller uses the actual Wine D3D12 adapter, not WARP.
s=(research/"runway-ffx-fixture.cpp").read_text()
a=s.index('  char physicalFlag[8]={};')
b=s.index('  D3D12_COMMAND_QUEUE_DESC desc{};',a)
s=s[:a]+'''  req(GetProcAddress(GetModuleHandleW(L"ntdll.dll"),"wine_get_version")!=nullptr,"Wine required");
  ComPtr<IDXGIFactory4> f;check(CreateDXGIFactory1(IID_PPV_ARGS(&f)));
  for(UINT i=0;;i++){
    ComPtr<IDXGIAdapter1> next;if(f->EnumAdapters1(i,&next)==DXGI_ERROR_NOT_FOUND)break;
    if(SUCCEEDED(D3D12CreateDevice(next.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&d)))) {
      DXGI_ADAPTER_DESC1 adapter{};check(next->GetDesc1(&adapter));
      std::cout<<"NATIVE_REVIEW_ADAPTER vendor="<<adapter.VendorId<<" device="<<adapter.DeviceId
               <<" software_flag="<<UINT((adapter.Flags&DXGI_ADAPTER_FLAG_SOFTWARE)!=0)<<std::endl;
      break;
    }
  }
  req(bool(d),"software Vulkan D3D12 device unavailable");
'''+s[b:]
# Consumer shader is the already compiled DXBC from the controlled build.
once('#include "runway-ffx-input.h"','#include "runway-ffx-input.h"\n#include "deckbild-review-consumer.h"')
a=s.index('  HRESULT hr=D3DCompileFromFile(')
b=s.index('check(d->CreateComputePipelineState(&ps',a)
s=s[:a]+'''  req(std::wstring(name)==L"runway-texture-read.hlsl","review consumer only");
  D3D12_COMPUTE_PIPELINE_STATE_DESC ps{};ps.pRootSignature=out.root.Get();ps.CS={deckbild_read50,sizeof(deckbild_read50)};'''+s[b:]
a=s.index(' void debugCheck(){')
b=s.index('\n};',a)
s=s[:a]+''' void debugCheck(){check(d->GetDeviceRemovedReason());}
'''+s[b:]
# Keep just helper types/functions; do not compile legacy model path.
s=s[:s.index('#ifdef DECKBILD_FSR_DIRECT')]
(out.parent/"alpha-native-owner-base.cpp").write_text(s)
print("PASS independent renderer caller contains no V11 inference implementation")
