"""Review-only actual upstream integration. No release or implicit gate activation."""
from pathlib import Path
import sys,re,subprocess
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
def edit(s,a,b,n=1):
    if s.count(a)!=n:raise ValueError("unexpected upstream layout "+a[:100])
    return s.replace(a,b)
dest=root/"inputs/DeckBildLiveReadback.h"
if dest.exists():raise ValueError("already instrumented")
# Embed the exact source checkout in the binary. This is a build revision
# witness, not a cryptographic measurement of loaded executable pages.
revision=subprocess.check_output(["git","-C",str(here),"rev-parse","HEAD"],text=True).strip()
if not re.fullmatch(r"[0-9a-f]{40}",revision):raise ValueError("invalid source revision")
dest.write_bytes(('#define DECKBILD_READBACK_BUILD_ID "'+revision+'"\n').encode("ascii")+(here/dest.name).read_bytes())
# All admission gates default off. Never infer ownership from FFX format alone.
hooks=root/"hooks/D3D12_Hooks.cpp";s=hooks.read_text(encoding="utf-8-sig")
s=edit(s,'#include "../inputs/RealismListLifecycle.h"','#include "../inputs/RealismListLifecycle.h"\n#include "../inputs/DeckBildLiveReadback.h"')
a='static void InstallRealismReset(ID3D12GraphicsCommandList* list)'
s=edit(s,a,'''using PFN_DBBarrier=rewrite_signature<decltype(&ID3D12GraphicsCommandList::ResourceBarrier)>::type;
using PFN_DBBundle=rewrite_signature<decltype(&ID3D12GraphicsCommandList::ExecuteBundle)>::type;
static PFN_DBBarrier dbBarrier=nullptr;static PFN_DBBundle dbBundle=nullptr;
#if defined(__ID3D12GraphicsCommandList4_INTERFACE_DEFINED__) && defined(__ID3D12GraphicsCommandList7_INTERFACE_DEFINED__)
using PFN_DBRenderPass=rewrite_signature<decltype(&ID3D12GraphicsCommandList4::BeginRenderPass)>::type;
using PFN_DBEnhanced=rewrite_signature<decltype(&ID3D12GraphicsCommandList7::Barrier)>::type;
static PFN_DBRenderPass dbRenderPass=nullptr;static PFN_DBEnhanced dbEnhanced=nullptr;
static void STDMETHODCALLTYPE hkDBRenderPass(ID3D12GraphicsCommandList4* l,UINT n,const D3D12_RENDER_PASS_RENDER_TARGET_DESC* r,
 const D3D12_RENDER_PASS_DEPTH_STENCIL_DESC* d,D3D12_RENDER_PASS_FLAGS f)
{
    DeckBildLiveReadback::state().InvalidateList(l);dbRenderPass(l,n,r,d,f);
}
static void STDMETHODCALLTYPE hkDBEnhanced(ID3D12GraphicsCommandList7* l,UINT n,const D3D12_BARRIER_GROUP* b)
{
    DeckBildLiveReadback::state().InvalidateList(l);dbEnhanced(l,n,b);
}
#endif
static void STDMETHODCALLTYPE hkDBBarrier(ID3D12GraphicsCommandList* l,UINT n,const D3D12_RESOURCE_BARRIER* b)
{
    dbBarrier(l,n,b);DeckBildLiveReadback::state().Barriers(l,n,b);
}
static void STDMETHODCALLTYPE hkDBBundle(ID3D12GraphicsCommandList* l,ID3D12GraphicsCommandList* bundle)
{
    DeckBildLiveReadback::state().InvalidateList(l);dbBundle(l,bundle);
}
static void InstallDBReadback(ID3D12GraphicsCommandList* l)
{
#if defined(__ID3D12GraphicsCommandList4_INTERFACE_DEFINED__) && defined(__ID3D12GraphicsCommandList7_INTERFACE_DEFINED__)
    std::array<char,33> run{};
    if(!DeckBildLiveReadback::freshPermit(run)||!l||!o_RealismReset||dbBarrier||dbBundle)return;
    // Install every required invalidation hook atomically. No partial coverage.
    Microsoft::WRL::ComPtr<ID3D12GraphicsCommandList4> l4;
    Microsoft::WRL::ComPtr<ID3D12GraphicsCommandList7> l7;
    // An explicitly absent interface cannot be called on this exact vtable.
    // Revalidate the interface/vtable combination for every admitted list.
    auto h4=l->QueryInterface(IID_PPV_ARGS(&l4)),h7=l->QueryInterface(IID_PPV_ARGS(&l7));
    if((FAILED(h4)&&h4!=E_NOINTERFACE)||(FAILED(h7)&&h7!=E_NOINTERFACE))return;
    dbBarrier=reinterpret_cast<PFN_DBBarrier>((*(PVOID**)l)[26]);
    dbBundle=reinterpret_cast<PFN_DBBundle>((*(PVOID**)l)[27]);
    dbRenderPass=l4?reinterpret_cast<PFN_DBRenderPass>((*(PVOID**)l4.Get())[68]):nullptr;
    dbEnhanced=l7?reinterpret_cast<PFN_DBEnhanced>((*(PVOID**)l7.Get())[80]):nullptr;
    if(!dbBarrier||!dbBundle||(l4&&!dbRenderPass)||(l7&&!dbEnhanced)||DetourTransactionBegin()!=NO_ERROR){dbBarrier=nullptr;dbBundle=nullptr;dbRenderPass=nullptr;dbEnhanced=nullptr;return;}
    if(DetourUpdateThread(GetCurrentThread())!=NO_ERROR||
       DetourAttach(&(PVOID&)dbBarrier,hkDBBarrier)!=NO_ERROR||
       DetourAttach(&(PVOID&)dbBundle,hkDBBundle)!=NO_ERROR||
       (dbRenderPass&&DetourAttach(&(PVOID&)dbRenderPass,hkDBRenderPass)!=NO_ERROR)||
       (dbEnhanced&&DetourAttach(&(PVOID&)dbEnhanced,hkDBEnhanced)!=NO_ERROR)){
        DetourTransactionAbort();dbBarrier=nullptr;dbBundle=nullptr;dbRenderPass=nullptr;dbEnhanced=nullptr;return;
    }
    if(DetourTransactionCommit()!=NO_ERROR){dbBarrier=nullptr;dbBundle=nullptr;dbRenderPass=nullptr;dbEnhanced=nullptr;return;}
    DeckBildLiveReadback::state().HooksReady(true,l);
#endif
}
static void RemoveDBReadback()
{
    if(!DeckBildLiveReadback::enabled())return;
    DeckBildLiveReadback::state().Invalidate();
#if defined(__ID3D12GraphicsCommandList4_INTERFACE_DEFINED__) && defined(__ID3D12GraphicsCommandList7_INTERFACE_DEFINED__)
    if(!dbBarrier||!dbBundle||DetourTransactionBegin()!=NO_ERROR)return;
    if(DetourUpdateThread(GetCurrentThread())!=NO_ERROR||
       DetourDetach(&(PVOID&)dbBarrier,hkDBBarrier)!=NO_ERROR||
       DetourDetach(&(PVOID&)dbBundle,hkDBBundle)!=NO_ERROR||
       (dbRenderPass&&DetourDetach(&(PVOID&)dbRenderPass,hkDBRenderPass)!=NO_ERROR)||
       (dbEnhanced&&DetourDetach(&(PVOID&)dbEnhanced,hkDBEnhanced)!=NO_ERROR)){DetourTransactionAbort();return;}
    if(DetourTransactionCommit()==NO_ERROR){dbBarrier=nullptr;dbBundle=nullptr;dbRenderPass=nullptr;dbEnhanced=nullptr;}
#endif
}
'''+a)
s=edit(s,'    RealismListLifecycle::Reset(list, hr,','    if(DeckBildLiveReadback::enabled())DeckBildLiveReadback::state().Reset(list,hr);\n    RealismListLifecycle::Reset(list, hr,')
s=edit(s,'            InstallRealismReset(commandList);','            InstallRealismReset(commandList);\n            InstallDBReadback(commandList);')
s=edit(s,'    RealismListLifecycle::Close(commandList, result);','    RealismListLifecycle::Close(commandList, result);\n    if(DeckBildLiveReadback::enabled())DeckBildLiveReadback::state().Close(commandList,result);')
s=edit(s,'    RemoveRealismReset();','    RemoveDBReadback();\n    RemoveRealismReset();',2)
s=edit(s,'    HookToCommandList(InDevice);','''    // The FSR measurement has FG disabled; the queue hook must not depend
    // on FG HUD-fix activation. Reuse the same upstream detour/teardown.
    std::array<char,33> dbRun{};
    if(DeckBildLiveReadback::freshPermit(dbRun))
        DeckBildLiveReadback::state().QueueReady(ResTrack_Dx12::HookMeasurementQueue(InDevice));
    HookToCommandList(InDevice);''')
hooks.write_text(s,encoding="utf-8")
track=root/"resource_tracking/ResTrack_dx12.cpp";s=track.read_text(encoding="utf-8-sig")
s=edit(s,'#include "../inputs/RealismListLifecycle.h"','#include "../inputs/RealismListLifecycle.h"\n#include "../inputs/DeckBildLiveReadback.h"')
s=edit(s,'o_ExecuteCommandLists(This, NumCommandLists, ppCommandLists);','''const auto dbTicket=DeckBildLiveReadback::enabled()?DeckBildLiveReadback::state().BeforeExecute(This,NumCommandLists,ppCommandLists):0;
            o_ExecuteCommandLists(This, NumCommandLists, ppCommandLists);
            if(dbTicket)DeckBildLiveReadback::state().AfterExecute(This,dbTicket);''',2)
s=edit(s,'    RealismListLifecycle::Close(This, result);','    RealismListLifecycle::Close(This, result);\n    if(DeckBildLiveReadback::enabled())DeckBildLiveReadback::state().Close(This,result);')
s=edit(s,'    RealismListLifecycle::Invalidate();','    RealismListLifecycle::Invalidate();\n    if(DeckBildLiveReadback::enabled())DeckBildLiveReadback::state().Invalidate();')
s=edit(s,'void ResTrack_Dx12::HookDevice(ID3D12Device* device)','''bool ResTrack_Dx12::HookMeasurementQueue(ID3D12Device* device)
{
    if(!device)return false;
    HookToQueue(device);
    return o_ExecuteCommandLists!=nullptr;
}

void ResTrack_Dx12::HookDevice(ID3D12Device* device)''')
track.write_text(s,encoding="utf-8")
header=root/"resource_tracking/ResTrack_dx12.h";s=header.read_text(encoding="utf-8-sig")
s=edit(s,'    static void HookDevice(ID3D12Device* device);','    static bool HookMeasurementQueue(ID3D12Device* device);\\n    static void HookDevice(ID3D12Device* device);'.replace('\\n','\n'))
header.write_text(s,encoding="utf-8")
proxy=root/"proxies/FfxApi_Proxy.h";s=proxy.read_text(encoding="utf-8-sig")
s=edit(s,'#include "../inputs/DeckBildGameInput.h"','#include "../inputs/DeckBildGameInput.h"\n#include "../inputs/DeckBildLiveReadback.h"')
a='        DeckBildGameInput::Observe(desc,DeckBildGameInput::Route::FfxProvider,[](const char* msg){LOG_INFO("DeckBild Realism game input: {}",msg);});'
s=edit(s,a,a+'''
        if(DeckBildLiveReadback::enabled())
        {
            DeckBildLiveReadback::Result sample{};
            if(DeckBildLiveReadback::state().Poll(sample))
                DeckBildLiveReadback::Report(sample,[](const char* msg){LOG_INFO("DeckBild Realism live readback: {}",msg);});
            std::array<char,33> run{};
            if(desc&&desc->type==FFX_API_DISPATCH_DESC_TYPE_UPSCALE){
                bool checked=false;auto a=DeckBildLiveReadback::state().Status();
                if(DeckBildLiveReadback::permit(run,&checked)){
                    DeckBildLiveReadback::ReportIdentity(run,[](const char* msg){LOG_INFO("DeckBild Realism live identity: {}",msg);});
                    DeckBildLiveReadback::state().Record(desc,GetTickCount64(),run,&a);
                }
                if(checked)DeckBildLiveReadback::ReportAdmission(a,run,[](const char* msg){LOG_INFO("DeckBild Realism live admission: {}",msg);});
            }
        }''')
proxy.write_text(s,encoding="utf-8")
print("Instrumented actual FFX provider and strict reset/barrier/close/execute path; experimental gate OFF by default")
