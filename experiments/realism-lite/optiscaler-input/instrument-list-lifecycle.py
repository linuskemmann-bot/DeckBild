"""Layer generation observation on the previously qualified passive OptiScaler build.
One opt-in Reset detour; existing Close/Execute hooks reused. Never enable the model."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
def replace(s,a,b,n=1):
    if s.count(a)!=n:raise ValueError("unexpected upstream layout: "+a)
    return s.replace(a,b)
fsr=root/"upscalers/fsr31/FSR31Feature_Dx12.cpp"
track=root/"resource_tracking/ResTrack_dx12.cpp"
hook=root/"hooks/D3D12_Hooks.cpp"
header=root/"inputs/RealismListLifecycle.h"
if header.exists():raise ValueError("already instrumented")
s=fsr.read_text(encoding="utf-8-sig")
s=replace(s,'#include "../../inputs/RealismSubmitObserve.h"','#include "../../inputs/RealismSubmitObserve.h"\n#include "../../inputs/RealismListLifecycle.h"')
a='        RealismSubmitObserve::Arm(InCommandList, static_cast<unsigned long long>(_frameCount));'
s=replace(s,a,'''    {
        RealismSubmitObserve::Arm(InCommandList, static_cast<unsigned long long>(_frameCount));
        RealismListLifecycle::Arm(InCommandList, static_cast<unsigned long long>(_frameCount));
    }''')
t=track.read_text(encoding="utf-8-sig")
u=hook.read_text(encoding="utf-8-sig")
for name in ("t","u"):
    if name=="t":
        t=replace(t,'#include "../inputs/RealismSubmitObserve.h"','#include "../inputs/RealismSubmitObserve.h"\n#include "../inputs/RealismListLifecycle.h"')
    else:
        u=replace(u,'#include "../inputs/RealismSubmitObserve.h"','#include "../inputs/RealismSubmitObserve.h"\n#include "../inputs/RealismListLifecycle.h"')
t=replace(t,'RealismSubmitObserve::Closed(This, result);','RealismSubmitObserve::Closed(This, result);\n    RealismListLifecycle::Close(This, result);')
u=replace(u,'RealismSubmitObserve::Closed(commandList, result);','RealismSubmitObserve::Closed(commandList, result);\n    RealismListLifecycle::Close(commandList, result);')
a='    RealismSubmitObserve::Executed(This, NumCommandLists, ppCommandLists,\n        [](const char* msg) { LOG_INFO("DeckBild Realism submission: {}", msg); });'
t=replace(t,a,a+'''
    RealismListLifecycle::Execute(This, NumCommandLists, ppCommandLists,
        [](const char* msg) { LOG_INFO("DeckBild Realism lifecycle: {}", msg); });''',2)
t=replace(t,'    RealismSubmitObserve::Invalidate();','    RealismSubmitObserve::Invalidate();\n    RealismListLifecycle::Invalidate();')
a='static PFN_CommandListClose o_CommandListClose = nullptr;'
u=replace(u,a,a+'''
using PFN_RealismReset = rewrite_signature<decltype(&ID3D12GraphicsCommandList::Reset)>::type;
static PFN_RealismReset o_RealismReset = nullptr;
// Called only from the upstream serialized device-hook setup/teardown paths.
// If a detour cannot be installed/removed, never fabricate a Reset receipt.
static HRESULT STDMETHODCALLTYPE hkRealismReset(ID3D12GraphicsCommandList* list,
    ID3D12CommandAllocator* allocator, ID3D12PipelineState* state)
{
    auto hr = o_RealismReset(list, allocator, state);
    RealismListLifecycle::Reset(list, hr,
        [](const char* msg) { LOG_INFO("DeckBild Realism lifecycle: {}", msg); });
    return hr;
}
static void InstallRealismReset(ID3D12GraphicsCommandList* list)
{
    if (!RealismSubmitObserve::Enabled() || !list || o_RealismReset || !o_CommandListClose)
        return;
    // ID3D12GraphicsCommandList: Close index 9, Reset index 10.
    auto target = reinterpret_cast<PFN_RealismReset>((*(PVOID**)list)[10]);
    if (!target || DetourTransactionBegin() != NO_ERROR) return;
    o_RealismReset = target;
    if (DetourUpdateThread(GetCurrentThread()) != NO_ERROR ||
        DetourAttach(&(PVOID&)o_RealismReset, hkRealismReset) != NO_ERROR)
    {
        DetourTransactionAbort(); o_RealismReset = nullptr; return;
    }
    if (DetourTransactionCommit() != NO_ERROR) o_RealismReset = nullptr;
}
static void RemoveRealismReset()
{
    RealismListLifecycle::Invalidate();
    if (!o_RealismReset || DetourTransactionBegin() != NO_ERROR) return;
    if (DetourUpdateThread(GetCurrentThread()) != NO_ERROR ||
        DetourDetach(&(PVOID&)o_RealismReset, hkRealismReset) != NO_ERROR)
    {
        DetourTransactionAbort(); return;
    }
    if (DetourTransactionCommit() == NO_ERROR) o_RealismReset = nullptr;
}
''')
u=replace(u,'            commandList->Close();\n            commandList->Release();','            InstallRealismReset(commandList);\n            commandList->Close();\n            commandList->Release();')
u=replace(u,'static void UnhookDevice()\n{\n    LOG_FUNC();','static void UnhookDevice()\n{\n    LOG_FUNC();\n    RemoveRealismReset();')
u=replace(u,'void D3D12Hooks::Unhook()\n{','void D3D12Hooks::Unhook()\n{\n    RemoveRealismReset();')
header.write_bytes((here/header.name).read_bytes())
fsr.write_text(s,encoding="utf-8")
track.write_text(t,encoding="utf-8")
hook.write_text(u,encoding="utf-8")
print("Instrumented opt-in actual Reset and existing Close/Execute lifecycle; no active renderer")
