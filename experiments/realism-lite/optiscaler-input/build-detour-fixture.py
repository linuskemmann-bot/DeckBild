"""Create an isolated real-Detours fixture from the same production hook block.
No changes to production sources. Test uses real WARP COM calls and the pinned
upstream Detours library, not injected journal events. No game installation.
"""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
s=(here/"live-readback-fixture.cpp").read_text()
instrument=(here/"instrument-live-readback.py").read_text()
def once(s,a,b):
    if s.count(a)!=1:raise ValueError("unexpected fixture anchor "+a[:100])
    return s.replace(a,b)
a=instrument.index("using PFN_DBBarrier=")
b=instrument.index("'''+a)",a)
block=instrument[a:b]
# This is the exact production barrier/Bundle/RenderPass/Enhanced installation
# and teardown block. Reset/Close/Queue wrappers below have the identical
# forwarding and journal call order; actual full DLL integration is separate.
pre=r'''
#include <detours.h>
template<class T> struct rewrite_signature;
template<class R,class C,class... A> struct rewrite_signature<R(STDMETHODCALLTYPE C::*)(A...)>{
 using type=R(STDMETHODCALLTYPE*)(C*,A...);
};
using ResetFn=rewrite_signature<decltype(&ID3D12GraphicsCommandList::Reset)>::type;
using CloseFn=rewrite_signature<decltype(&ID3D12GraphicsCommandList::Close)>::type;
using QueueFn=rewrite_signature<decltype(&ID3D12CommandQueue::ExecuteCommandLists)>::type;
static ResetFn o_RealismReset=nullptr;
static CloseFn o_CloseFixture=nullptr;
static QueueFn o_ExecuteFixture=nullptr;
static unsigned resetCalls=0,closeCalls=0,queueCalls=0,matchedCalls=0;
static HRESULT STDMETHODCALLTYPE fixtureReset(ID3D12GraphicsCommandList* l,ID3D12CommandAllocator* a,ID3D12PipelineState* p){
 auto hr=o_RealismReset(l,a,p);++resetCalls;DeckBildLiveReadback::state().Reset(l,hr);return hr;
}
static HRESULT STDMETHODCALLTYPE fixtureClose(ID3D12GraphicsCommandList* l){
 auto hr=o_CloseFixture(l);++closeCalls;DeckBildLiveReadback::state().Close(l,hr);return hr;
}
static void STDMETHODCALLTYPE fixtureExecute(ID3D12CommandQueue* q,UINT n,ID3D12CommandList* const* lists){
 ++queueCalls;auto ticket=DeckBildLiveReadback::state().BeforeExecute(q,n,lists);
 o_ExecuteFixture(q,n,lists);
 if(ticket){++matchedCalls;DeckBildLiveReadback::state().AfterExecute(q,ticket);}
}
'''
post=r'''
struct ActualHooks {
 std::filesystem::path marker;
 ActualHooks(ID3D12GraphicsCommandList* l,ID3D12CommandQueue* q){
  wchar_t path[32768]{};auto n=GetModuleFileNameW(nullptr,path,32768);require(n&&n<32768);
  marker=std::filesystem::path(path).parent_path()/L"DeckBildLiveMeasurement.lease";
  require(!std::filesystem::exists(marker));renew();
  o_RealismReset=reinterpret_cast<ResetFn>((*(PVOID**)l)[10]);
  o_CloseFixture=reinterpret_cast<CloseFn>((*(PVOID**)l)[9]);
  o_ExecuteFixture=reinterpret_cast<QueueFn>((*(PVOID**)q)[10]);
  require(o_RealismReset&&o_CloseFixture&&o_ExecuteFixture);
  require(DetourTransactionBegin()==NO_ERROR);require(DetourUpdateThread(GetCurrentThread())==NO_ERROR);
  require(DetourAttach(&(PVOID&)o_RealismReset,fixtureReset)==NO_ERROR);
  require(DetourAttach(&(PVOID&)o_CloseFixture,fixtureClose)==NO_ERROR);
  require(DetourAttach(&(PVOID&)o_ExecuteFixture,fixtureExecute)==NO_ERROR);
  require(DetourTransactionCommit()==NO_ERROR);
  DeckBildLiveReadback::state().QueueReady(true);InstallDBReadback(l);
  require(dbBarrier&&dbBundle);
 }
 void renew(){
  FILETIME ft{};GetSystemTimeAsFileTime(&ft);ULARGE_INTEGER t{};t.LowPart=ft.dwLowDateTime;t.HighPart=ft.dwHighDateTime;
  const auto expiry=(t.QuadPart-116444736000000000ull)/10000000ull+12;
  char raw[80]{};auto len=snprintf(raw,sizeof(raw),"DBLIVE1 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa %011llu\n",static_cast<unsigned long long>(expiry));require(len==53);
  std::ofstream f(marker,std::ios::binary|std::ios::trunc);f.write(raw,len);require(bool(f));
 }
 void finish(){
  RemoveDBReadback();
  require(DetourTransactionBegin()==NO_ERROR);require(DetourUpdateThread(GetCurrentThread())==NO_ERROR);
  require(DetourDetach(&(PVOID&)o_RealismReset,fixtureReset)==NO_ERROR);
  require(DetourDetach(&(PVOID&)o_CloseFixture,fixtureClose)==NO_ERROR);
  require(DetourDetach(&(PVOID&)o_ExecuteFixture,fixtureExecute)==NO_ERROR);
  require(DetourTransactionCommit()==NO_ERROR);
  std::filesystem::remove(marker);
  require(resetCalls>=2&&closeCalls>=2&&queueCalls>=1&&matchedCalls==1);
  std::cout<<"PASS actual Detours Reset/Barrier/Close/Execute, matched submission="<<matchedCalls<<"\n";
 }
 ~ActualHooks(){std::error_code e;std::filesystem::remove(marker,e);}
};
'''
s=once(s,"struct QueueWork {",pre+block+post+"\nstruct QueueWork {")
s=once(s," DeckBildLiveReadback::Journal journal;"," auto& journal=DeckBildLiveReadback::state();\n std::unique_ptr<ActualHooks> hooks;if(measured)hooks=std::make_unique<ActualHooks>(work.l.Get(),work.q.Get());")
s=once(s," journal.HooksReady(true,work.l.Get());journal.Reset(work.l.Get(),opened);"," if(measured)require(resetCalls==1);")
a=s.index(" // The helper actually recorded COPY_DEST")
b=s.index("  auto wrong=d;",a)
s=s[:a]+''' if(measured){
  DeckBildLiveReadback::Result none{};
  hooks->renew();std::array<char,33> permit{};
  require(DeckBildLiveReadback::freshPermit(permit)&&permit==run);
'''+s[b:]
s=once(s," auto closed=work.l->Close();check(closed);journal.Close(work.l.Get(),closed);"," auto closed=work.l->Close();check(closed);")
s=once(s," auto ticket=journal.BeforeExecute(work.q.Get(),1,batch);require(bool(ticket)==measured);\n work.q->ExecuteCommandLists(1,batch);journal.AfterExecute(work.q.Get(),ticket);"," work.q->ExecuteCommandLists(1,batch);\n if(measured)require(matchedCalls==1);")
s=once(s,"check(reset);journal.Reset(work.l.Get(),reset);","check(reset);")
s=once(s,"  check(work.l->Close());\n }","  check(work.l->Close());hooks->finish();\n }")
s=s.replace(";journal.Barriers(work.l.Get(),1,&split);",";")
s=s.replace("SPARSE_READBACK_GPU","DETOUR_READBACK_GPU")
Path(sys.argv[1]).write_text(s)
