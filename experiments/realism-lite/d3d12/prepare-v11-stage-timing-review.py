"""Add retired per-stage GPU timestamps to the exact fused review fixture.
Run after prepare-fused-block-review.py. No production ABI or live path changes.
Instrumented timings may themselves perturb GPU execution.
"""
import sys
from pathlib import Path
root=Path(sys.argv[1])
p=root/"runway-host-recorder.h"
s=p.read_text()
def once(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected source anchor "+a[:100])
    s=s.replace(a,b)
once(" UINT64 frame=0,generation=0,ticks=0,frequency=0;"," UINT64 frame=0,generation=0,ticks=0,frequency=0;\n UINT64 stageTicks[7]{}; // review only, in command order")
once(" void readCost()noexcept{"," void markCost(ID3D12GraphicsCommandList* l,UINT index) noexcept{\n    if(costPending_)l->EndQuery(costQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,index);\n }\n void readCost()noexcept{")
once("D3D12_RANGE read{0,16},none{0,0};","D3D12_RANGE read{0,64},none{0,0};")
once("UINT64 t[2]{};","UINT64 t[8]{};")
once("if(t[1]>t[0]&&costFrequency_)costReceipt_={true,costFrame_,costGeneration_,t[1]-t[0],costFrequency_};",r"""bool ordered=t[7]>t[0];
          for(UINT i=0;i<7;i++)ordered=ordered&&t[i+1]>=t[i];
          if(ordered&&costFrequency_){
             costReceipt_={true,costFrame_,costGeneration_,t[7]-t[0],costFrequency_};
             for(UINT i=0;i<7;i++)costReceipt_.stageTicks[i]=t[i+1]-t[i];
          }""")
once("q.Count=2;","q.Count=8;")
once("costReadback_=buffer(16,","costReadback_=buffer(64,")
once("       record(list,s,params,corrected,poolPrivate);","       markCost(list,1); // history copy\n       record(list,s,params,corrected,poolPrivate);")
once("          list->EndQuery(costQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,1);","          list->EndQuery(costQueries_.Get(),D3D12_QUERY_TYPE_TIMESTAMP,7);")
once("D3D12_QUERY_TYPE_TIMESTAMP,0,2,costReadback_.Get()","D3D12_QUERY_TYPE_TIMESTAMP,0,8,costReadback_.Get()")
once("    bind(l,s,cnn_,6,8);","    markCost(l,2); // input preparation incl. barriers\n    bind(l,s,cnn_,6,8);")
once("dispatch(0,0,0,0,off,size);sync(l,s.work.Get());off+=N*Ch+N;","dispatch(0,0,0,0,off,size);sync(l,s.work.Get());markCost(l,3);off+=N*Ch+N;")
once("dispatch(5,0,1,dep,off,size);sync(l,s.work.Get());","dispatch(5,0,1,dep,off,size);sync(l,s.work.Get());markCost(l,4);")
once("dispatch(5,dep,4,0,off,size);sync(l,s.work.Get());","dispatch(5,dep,4,0,off,size);sync(l,s.work.Get());markCost(l,5);")
once("    struct Compose{UINT width,height,sourceOffset,enabled;float exposure;UINT residualOffset;}","    markCost(l,6); // RGB head and work transition\n    struct Compose{UINT width,height,sourceOffset,enabled;float exposure;UINT residualOffset;}")
p.write_text(s)
p=root/"alpha-device-format-fixture.cpp";s=p.read_text()
once('<<" cost_ms="<<receipt.Milliseconds()<<"\\n";', '''<<" cost_ms="<<receipt.Milliseconds()
      <<" cost_ticks="<<receipt.ticks<<" cost_frequency="<<receipt.frequency<<" stage_ticks=";
   for(UINT i=0;i<7;i++){if(i)std::cout<<",";std::cout<<receipt.stageTicks[i];}
   std::cout<<"\\\\n";'''.replace('\\\\n','\\n'))
p.write_text(s)
print("V11_STAGE_TIMING_SOURCE_READY seven retired timestamp intervals; exact existing total budget unchanged")
