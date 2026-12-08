"""Independent owner fixture: exact combined/mixed read states in native DLL.
Generate the already qualified independent caller first. Neither this caller
nor the optional review operation may serve as a real-game owner producer.
"""
from pathlib import Path
import subprocess,sys
here=Path(__file__).resolve().parent
out=Path(sys.argv[1])
subprocess.run([sys.executable,str(here/"build-alpha-native-review-caller.py"),str(out)],check=True)
s=out.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected caller layout "+a[:80])
    s=s.replace(a,b)
once("#include <limits>","#include <limits>\n#include <cstdlib>")
once(" const UINT W=std::stoul(argv[3])",''' const char* ownerEnv=std::getenv("DECKBILD_FIXTURE_READ_STATES");
 const std::string stateMode=ownerEnv?ownerEnv:"legacy";
 req(stateMode=="legacy"||stateMode=="combined"||stateMode=="mixed","fixture state mode");
 const UINT W=std::stoul(argv[3])''')
once(' std::cout<<"NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6"<<std::endl;', ''' std::cout<<"NATIVE_REVIEW_BACKEND_OPEN_PASS version=3.1.6"<<std::endl;
 if(stateMode!="legacy"){
    auto p=open;p.op=alpha_review::FixtureCombinedRead;
    req(call(&p)==1,"combined owner contract");
    req(call(&p)==0,"duplicate owner contract");
 }''')
once("   const UINT64 bytes=UINT64(OW)*OH*16;",'''   const auto state=[&](UINT channel)->uint32_t{
      return (stateMode=="combined"||(stateMode=="mixed"&&channel==frame))?
         FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ:FFX_API_RESOURCE_STATE_COMPUTE_READ;
   };
   const auto cs=state(0),zs=state(1),ms=state(2);
   const uint32_t os=stateMode=="combined"||(stateMode=="mixed"&&frame==1)?
      FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ:FFX_API_RESOURCE_STATE_UNORDERED_ACCESS;
   auto nativeRead=[](uint32_t st){
      return st==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ?
         D3D12_RESOURCE_STATES(D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE|D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE):
         D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
   };
   if(cs==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(color,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,nativeRead(cs));
   if(zs==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(depth,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,nativeRead(zs));
   if(ms==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(motion,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,nativeRead(ms));
   if(os==FFX_API_RESOURCE_STATE_PIXEL_COMPUTE_READ)t.transition(output,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,nativeRead(os));
   const UINT64 bytes=UINT64(OW)*OH*16;''')
once("current.commandList=t.l.Get();current.color=ffxApiGetResourceDX12(color.Get());\n   current.depth=ffxApiGetResourceDX12(depth.Get());current.motionVectors=ffxApiGetResourceDX12(motion.Get());\n   current.output=ffxApiGetResourceDX12(output.Get(),FFX_API_RESOURCE_STATE_UNORDERED_ACCESS);",'''current.commandList=t.l.Get();current.color=ffxApiGetResourceDX12(color.Get(),cs);
   current.depth=ffxApiGetResourceDX12(depth.Get(),zs);current.motionVectors=ffxApiGetResourceDX12(motion.Get(),ms);
   current.output=ffxApiGetResourceDX12(output.Get(),os);''')
once('   t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,2);','''   t.l->EndQuery(queries.Get(),D3D12_QUERY_TYPE_TIMESTAMP,2);
   if(stateMode!="legacy"){
      auto p=open;p.op=alpha_review::FixtureCombinedRead;
      req(call(&p)==0,"late owner contract");
   }
   auto checkSource=[&](const Res& r,uint32_t st,UINT subresource){
      D3D12_RESOURCE_BARRIER b{};b.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;
      b.Transition.pResource=r.Get();b.Transition.Subresource=subresource;
      b.Transition.StateBefore=nativeRead(st);b.Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_SOURCE;
      t.l->ResourceBarrier(1,&b);std::swap(b.Transition.StateBefore,b.Transition.StateAfter);t.l->ResourceBarrier(1,&b);
   };
   checkSource(color,cs,D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES);
   checkSource(depth,zs,0);
   checkSource(motion,ms,D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES);''')
once("   t.transition(output,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);",'''   t.transition(output,os==FFX_API_RESOURCE_STATE_UNORDERED_ACCESS?
     D3D12_RESOURCE_STATE_UNORDERED_ACCESS:nativeRead(os),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);''')
once('std::cout<<"NATIVE_ALPHA_FRAME mode="<<mode<<" frame="<<frame','''std::cout<<"NATIVE_ALPHA_FRAME mode="<<mode<<" owner_states="<<stateMode<<" input_states="<<cs<<","<<zs<<","<<ms<<" output_state="<<os<<" frame="<<frame''')
for forbidden in ("HostRecorder","BasicAlphaSession","AlphaFrame permit","session.Dispatch","deckbild-qualified-weights.h"):
    assert forbidden not in s,forbidden
out.write_text(s)
print("OWNER_STATE_CALLER_READY: original packet layout, explicit fixture-only contract, actual read-state transitions")
