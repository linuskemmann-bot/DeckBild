"""Extend the compiled owner test to three independent submissions using
the same persistent detours, queue and list. Depth clear values vary per
generation. The test owns resources and never touches an installed game.
"""
from pathlib import Path
import sys
p=Path(sys.argv[1]);s=p.read_text()
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("fixture anchor "+a[:80])
    return s.replace(a,b)
s=once(s,"UINT w,UINT h,ComPtr<ID3D12DescriptorHeap>& heap){","UINT w,UINT h,ComPtr<ID3D12DescriptorHeap>& heap,float lo,float hi){")
s=once(s,",.25f,71,1,&rects[0]",",lo,71,1,&rects[0]")
s=once(s,",.75f,93,1,&rects[1]",",hi,93,1,&rects[1]")
s=once(s,"static void runOwned(ID3D12Device* device,std::array<UINT,45>* receipt){","static void runOwned(ID3D12Device* device,std::array<UINT,45>* receipt){")
s=once(s,"static unsigned resetCalls=0,closeCalls=0,queueCalls=0,matchedCalls=0;","static unsigned resetCalls=0,closeCalls=0,queueCalls=0,matchedCalls=0;\nstatic ID3D12GraphicsCommandList* observedList=nullptr;")
s=once(s,"auto hr=o_RealismReset(l,a,p);++resetCalls;","auto hr=o_RealismReset(l,a,p);if(l==observedList)++resetCalls;")
s=once(s,"auto hr=o_CloseFixture(l);++closeCalls;","auto hr=o_CloseFixture(l);if(l==observedList)++closeCalls;")
s=once(s,"  require(!std::filesystem::exists(marker));renew();","  require(!std::filesystem::exists(marker));renew();observedList=l;")
s=once(s," require(resetCalls>=2&&closeCalls>=2&&queueCalls>=1&&matchedCalls==1);"," require(resetCalls>=6&&closeCalls>=6&&queueCalls>=3&&matchedCalls==3);")
s=once(s," std::array<char,33> run{};std::memset(run.data(),'a',32);"," std::array<char,33> run{};std::memset(run.data(),'a',32);\n uint64_t previousGeneration=0;\n for(UINT round=0;round<3;++round){\n  if(round)Sleep(5100);\n  const float lo=.125f*(round+1),hi=lo+.5f;\n  hooks->renew();")
s=once(s,"if(measured)require(resetCalls==1);","if(measured)require(resetCalls==2*round+1);")
s=once(s,"planarDepth(device,work.l.Get(),W,H,depthHeap)","planarDepth(device,work.l.Get(),W,H,depthHeap,lo,hi)")
s=s.replace("journal.Record(&wrong.header,5000,run)","journal.Record(&wrong.header,GetTickCount64(),run)")
s=s.replace("journal.Record(&d.header,5000,run","journal.Record(&d.header,GetTickCount64(),run")
s=once(s,"if(measured)require(matchedCalls==1);","if(measured)require(matchedCalls==round+1);")
s=once(s,"check(work.q->Signal(work.fence.Get(),1));","const UINT64 fenceValue=round+1;check(work.q->Signal(work.fence.Get(),fenceValue));")
s=once(s,"work.fence->SetEventOnCompletion(1,event)","work.fence->SetEventOnCompletion(fenceValue,event)")
s=once(s,"  expected[4]=128*(16384+49151);expected[5]=256*mq;expected[6]=49151;expected[7]=65535-16384;\n  expected[8]=mq;expected[9+4]=128;expected[9+12]=128;",'''  const UINT qlo=UINT(std::floor(lo*65535.f+.5f)),qhi=UINT(std::floor(hi*65535.f+.5f));
  expected[4]=128*(qlo+qhi);expected[5]=256*mq;expected[6]=qhi;expected[7]=65535-qlo;
  expected[8]=mq;expected[9+std::min(15u,UINT(std::floor(lo*16.f)))]=128;expected[9+std::min(15u,UINT(std::floor(hi*16.f)))]=128;''')
s=once(s,"  require(actual.counters==expected&&receipt!=nullptr);*receipt=actual.counters;","  require(actual.counters==expected&&receipt!=nullptr);*receipt=actual.counters;\n  require(actual.generation>previousGeneration);previousGeneration=actual.generation;\n  std::cout<<\"INDEPENDENT_GPU_READ round=\"<<round+1<<\" generation=\"<<actual.generation<<\" valid=\"<<actual.counters[3]<<\" depth_sum=\"<<actual.counters[4]<<std::endl;")
s=once(s,"  check(work.l->Close());hooks->finish();\n }"," }\n }\n check(work.l->Close());hooks->finish();")
s=once(s,'  require(GetProcAddress(GetModuleHandleW(L"ntdll.dll"),"wine_get_version")!=nullptr);','  const bool wine=GetProcAddress(GetModuleHandleW(L"ntdll.dll"),"wine_get_version")!=nullptr;')
s=once(s,"  for(UINT i=0;;++i){","  if(!wine){ComPtr<IDXGIAdapter> warp;check(factory->EnumWarpAdapter(IID_PPV_ARGS(&warp)));check(D3D12CreateDevice(warp.Get(),D3D_FEATURE_LEVEL_11_0,IID_PPV_ARGS(&device)));}\n  else for(UINT i=0;;++i){")
s=once(s,'require(device!=nullptr);require(GetModuleHandleW(L"d3d12core.dll")!=nullptr);','require(device!=nullptr);if(wine)require(GetModuleHandleW(L"d3d12core.dll")!=nullptr);')
s=once(s,"require(receipt[3]==256&&receipt[4]==8388480&&receipt[5]==43776);","require(receipt[3]==256&&receipt[4]==10485632&&receipt[5]==43776);")
s=once(s,'std::puts("PASS Wine VKD3D native depth-plane and signed motion values; two-list submission; controlled data only");','std::puts(wine?"PASS Wine VKD3D three independent native depth-plane readbacks":"PASS Windows WARP three independent native depth-plane readbacks");')
p.write_text(s)
