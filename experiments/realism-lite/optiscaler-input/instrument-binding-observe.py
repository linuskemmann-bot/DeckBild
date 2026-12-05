"""Connect the passive binding journal to pinned existing OptiScaler hooks.
No new GPU commands; no Seal, Replay or neural recording in this build."""
from pathlib import Path
import sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
def replace(s,a,b,n=1):
    if s.count(a)!=n:raise ValueError("unexpected upstream layout: "+a)
    return s.replace(a,b)
hook=root/"hooks/D3D12_Hooks.cpp"
track=root/"resource_tracking/ResTrack_dx12.cpp"
fsr=root/"upscalers/fsr31/FSR31Feature_Dx12.cpp"
u=hook.read_text(encoding="utf-8-sig")
t=track.read_text(encoding="utf-8-sig")
s=fsr.read_text(encoding="utf-8-sig")
for name in ("RealismBindingObserve.h","runway-host-restore.h","runway-root-constants.h","runway-d3d12-identity.h"):
    dest=root/"inputs"/name
    if dest.exists():raise ValueError("already instrumented")
    src=(here if name.startswith("Realism") else here.parent/"d3d12")/name
    dest.write_bytes(src.read_bytes())
for filename in ("u","t","s"):
    if filename=="u":u=replace(u,'#include "../inputs/RealismListLifecycle.h"','#include "../inputs/RealismListLifecycle.h"\n#include "../inputs/RealismBindingObserve.h"')
    elif filename=="t":t=replace(t,'#include "../inputs/RealismListLifecycle.h"','#include "../inputs/RealismListLifecycle.h"\n#include "../inputs/RealismBindingObserve.h"')
    else:s=replace(s,'#include "../../inputs/RealismListLifecycle.h"','#include "../../inputs/RealismListLifecycle.h"\n#include "../../inputs/RealismBindingObserve.h"')
u=replace(u,'    RealismListLifecycle::Reset(list, hr,','    RealismBindingObserve::Observe([&](auto& j){j.Reset(list,state,hr,GetTickCount64());});\n    RealismListLifecycle::Reset(list, hr,')
u=replace(u,'    RealismListLifecycle::Close(commandList, result);','    RealismListLifecycle::Close(commandList, result);\n    RealismBindingObserve::Observe([&](auto& j){j.Close(commandList);});')
t=replace(t,'    RealismListLifecycle::Close(This, result);','    RealismListLifecycle::Close(This, result);\n    RealismBindingObserve::Observe([&](auto& j){j.Close(This);});')
t=replace(t,'    RealismListLifecycle::Invalidate();','    RealismListLifecycle::Invalidate();\n    RealismBindingObserve::Observe([](auto& j){j.Clear();});')
u=replace(u,'    RealismListLifecycle::Invalidate();','    RealismListLifecycle::Invalidate();\n    RealismBindingObserve::Observe([](auto& j){j.Clear();});')
# Observe the actual serialized blob sent to the device (including sampler
# overrides), not the original request or a guessed root layout.
start='VALIDATE_HOOK(hkCreateRootSignature, PFN_CreateRootSignature)\nstatic HRESULT hkCreateRootSignature('
a=u.index(start)
b=u.index('// Swapchain buffers get the HDR format on resize, their views must match it',a)
original=u[a:b]
assert original.count('o_CreateRootSignature(')==5
original=original.replace('o_CreateRootSignature(','RealismCreateObservedRootSignature(')
helper='''static HRESULT RealismCreateObservedRootSignature(ID3D12Device* device, UINT nodeMask, const void* blob,
                                                    SIZE_T length, REFIID riid, void** output)
{
    auto hr=o_CreateRootSignature(device,nodeMask,blob,length,riid,output);
    if(SUCCEEDED(hr)&&output&&*output&&blob&&length&&riid==__uuidof(ID3D12RootSignature))
        RealismBindingObserve::Observe([&](auto& j){
            Microsoft::WRL::ComPtr<ID3D12VersionedRootSignatureDeserializer> parser;
            auto fn=D3d12Proxy::D3D12CreateVersionedRootSignatureDeserializer_();
            if(fn&&SUCCEEDED(fn(blob,length,IID_PPV_ARGS(&parser)))&&parser){
                auto* desc=parser->GetUnconvertedRootSignatureDesc();
                if(desc)j.Created(static_cast<ID3D12RootSignature*>(*output),RealismBindingObserve::Parse(*desc));
            }
        });
    return hr;
}

'''
u=u[:a]+helper+original+u[b:]
# Existing detours were gated by unrelated OptiScaler Restore settings.
# Enable installation for the existing opt-in passive observer without
# changing the actual upstream RestoreRoot configuration or any GPU calls.
a=u.index('void D3D12Hooks::HookToCommandListLate(')
b=u.index('static void UnhookAll()',a)
install=u[a:b]
for setting in ('RestoreComputeSignature','RestoreGraphicSignature','ExtendedStateRestore'):
    old='Config::Instance()->'+setting+'.value_or_default();'
    assert install.count(old)==(1 if setting=='RestoreComputeSignature' else 2),setting
    install=install.replace(old,'(Config::Instance()->'+setting+'.value_or_default() || RealismBindingObserve::Enabled());')
u=u[:a]+install+u[b:]
# Both early and late paths are observed, but not twice when the existing
# late detour calls the early one. Internal upscaler writes are not host state.
calls={"SetPipelineState":"j.Pipeline(commandList,pPipelineState,GetTickCount64())",
       "SetDescriptorHeaps":"j.Heaps(commandList,NumDescriptorHeaps,ppDescriptorHeaps,GetTickCount64())"}
for stage,compute in (("Compute","true"),("Graphics","false")):
    p="Set"+stage+"Root"
    calls[p+"Signature"]=f"j.Signature(commandList,{compute},pRootSignature,GetTickCount64())"
    calls[p+"DescriptorTable"]=f"j.Address(commandList,{compute},RootParameterIndex,RealismBindingObserve::K::Table,BaseDescriptor.ptr,GetTickCount64())"
    calls[p+"32BitConstants"]=f"j.Constants(commandList,{compute},RootParameterIndex,DestOffsetIn32BitValues,Num32BitValuesToSet,static_cast<const UINT*>(pSrcData),GetTickCount64())"
    calls[p+"32BitConstant"]=f"j.Constants(commandList,{compute},RootParameterIndex,DestOffsetIn32BitValues,1,&SrcData,GetTickCount64())"
    for suffix,kind in (("ConstantBufferView","CBV"),("ShaderResourceView","SRV"),("UnorderedAccessView","UAV")):
        calls[p+suffix]=f"j.Address(commandList,{compute},RootParameterIndex,RealismBindingObserve::K::{kind},BufferLocation,GetTickCount64())"
for name,call in calls.items():
    for variant in ("early","late"):
        anchor=f"    s_{name}.o_{variant}Hook(commandList,"
        cond="!isUpscalerActive"+(f" && !lateInProgress{name}" if variant=="early" else "")
        u=replace(u,anchor,f"    if ({cond})\n        RealismBindingObserve::Observe([&](auto& j){{{call};}});\n"+anchor)
u=replace(u,'void D3D12Hooks::SetRootSignatureTracking(bool enable) { isUpscalerActive = !enable; }','''void D3D12Hooks::SetRootSignatureTracking(bool enable)
{
    // Do not assume upstream's restoration covered all unknown internal writes.
    if (enable && isUpscalerActive)
        RealismBindingObserve::Observe([](auto& j){j.ClearLists();});
    isUpscalerActive = !enable;
}''')
s=replace(s,'    auto result = FfxApiProxy::D3D12_Dispatch(&_context, &params.header);','''    RealismBindingObserve::Inspect(InCommandList,static_cast<unsigned long long>(_frameCount),
        [](const char* msg){LOG_INFO("DeckBild Realism bindings: {}",msg);});
    auto result = FfxApiProxy::D3D12_Dispatch(&_context, &params.header);''')
hook.write_text(u,encoding="utf-8")
track.write_text(t,encoding="utf-8")
fsr.write_text(s,encoding="utf-8")
print("Instrumented 16 early/late host binding methods, actual root creation, reset and FSR inspection; observed-only")
