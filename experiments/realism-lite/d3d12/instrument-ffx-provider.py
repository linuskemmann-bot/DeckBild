"""Instrument one pinned AMD SDK source tree for an isolated compile experiment.
No edits to ABI-stable structures or public interfaces. No installed DLL is
patched/replaced and no release asset is produced. Only SDK2 default compositor.
"""
import argparse,subprocess
from pathlib import Path
PIN='7539ae8b6568ad29ed78a753404351daf3b5cca7'
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('unexpected exact SDK anchor '+a[:120])
    return s.replace(a,b)
def patch(root):
    sha=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    if sha!=PIN:raise ValueError('wrong SDK source')
    base=root/'Kits/FidelityFX/framegeneration/fsr3/dx12'
    header=base/'FrameInterpolationSwapchainDX12.h'
    h=header.read_text(encoding='utf-8-sig')
    h=once(h,'#include "../../../backend/dx12/ffx_dx12.h"','#include "../../../backend/dx12/ffx_dx12.h"\n#include "ffx-provider-scene.h"\n#include <type_traits>')
    anchor='struct FrameinterpolationPresentInfoExt : public TFrameInterpolationPresentInfo<32, FfxApiResource, FrameInterpolationPacingDataExt>\n{'
    h=once(h,anchor,anchor+'\n    realism::FfxProviderScene realismScene;')
    src=base/'FrameInterpolationSwapchainDX12.cpp'
    s=src.read_text(encoding='utf-8-sig')
    # The published SDK source references an unavailable internal
    # ffxProviderExternal definition in ffx_provider.h. For this OBJECT-ONLY
    # check, extract the sole declaration actually used by this translation
    # unit. No replacement implementation, fabricated ABI, or DLL link.
    backend=(base/'../../../api/internal/ffx_backends.h').resolve()
    header_text=backend.read_text(encoding='utf-8-sig')
    declaration='FfxErrorCode GetResourceSizeFromDescription(FfxDevice device, const FfxCreateResourceDescription* createResourceDescription, uint64_t* sizeInBytes, uint64_t* alignment = nullptr);'
    if header_text.count(declaration)!=1:raise ValueError('SDK declaration changed')
    if s.count('GetResourceSizeFromDescription(')!=3:raise ValueError('SDK dependency changed')
    for symbol in ('CreateBackend(', 'MustCreateBackend(', 'GetBackendContextGpuMemoryUsage('):
        if symbol in s:raise ValueError('additional backend dependency '+symbol)
    s=once(s,'#include "../../../api/internal/ffx_backends.h"',
           '// Object-only compile isolation: original SDK declaration, no body.\\n'+declaration)
    s=once(s,'        pacingEntry->presentCallback(reinterpret_cast<ffxCallbackDescFrameGenerationPresent*> (&desc), pacingEntry->presentCallbackContext);',
        '''        UINT64 realismTicket=0;
        if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt> &&
                      std::is_same_v<PresentCallbackType, ffxCallbackDescFrameGenerationPresent>)
        {
            const unsigned mask=(pacingEntry->frames[FrameType::Real].doPresent?1u:0u)|
                                (pacingEntry->frames[FrameType::Interpolated_1].doPresent?2u:0u);
            const auto result=presenter->realismScene.Compose(&desc,pacingEntry->presentCallback,
                pacingEntry->presentCallbackContext,presenter->presentQueue,presenter->compositionFenceGPU,
                pacingEntry->numFramesSentForPresentationBase,frameInfo.presentIndex,mask,
                pacingEntry->frames[FrameType::Real].resource,pacingEntry->frames[FrameType::Interpolated_1].resource,
                !pacingEntry->drawDebugPacingLines &&
                pacingEntry->presentCallback==ffxFrameInterpolationUiCompositionWrapper<ffxCallbackDescFrameGenerationPresent>);
            realismTicket=result.ticket;
        }
        else
            pacingEntry->presentCallback(reinterpret_cast<ffxCallbackDescFrameGenerationPresent*> (&desc), pacingEntry->presentCallbackContext);''')
    s=once(s,'        presenter->presentQueue->Signal(presenter->compositionFenceGPU, frameInfo.presentIndex);',
        '''        const HRESULT realismSignal=presenter->presentQueue->Signal(presenter->compositionFenceGPU, frameInfo.presentIndex);
        if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt>)
            presenter->realismScene.Complete(realismTicket,presenter->compositionFenceGPU,frameInfo.presentIndex,realismSignal);''')
    s=once(s,'    presentCallback(reinterpret_cast<ffxCallbackDescFrameGenerationPresent*> (&desc), presentCallbackContext);\n\n    uiCompositionList->execute(true);',
        '''    UINT64 realismTicket=0;
    if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt> &&
                  std::is_same_v<PresentCallbackType, ffxCallbackDescFrameGenerationPresent>)
    {
        const auto result=presentInfo.realismScene.Compose(&desc,presentCallback,presentCallbackContext,
            presentInfo.presentQueue,presentInfo.compositionFenceGPU,framesSentForPresentation,framesSentForPresentation+1,
            1u,desc.currentBackBuffer,FfxApiResource{},
            presentCallback==ffxFrameInterpolationUiCompositionWrapper<ffxCallbackDescFrameGenerationPresent>);
        realismTicket=result.ticket;
    }
    else
        presentCallback(reinterpret_cast<ffxCallbackDescFrameGenerationPresent*> (&desc), presentCallbackContext);

    uiCompositionList->execute(true);''')
    anchor='    uiCompositionList->execute(true);'
    pos=s.index(anchor);tail=s[pos:]
    old='    presentInfo.presentQueue->Signal(presentInfo.compositionFenceGPU, framesSentForPresentation);'
    k=tail.index(old);tail=tail[:k]+'''    const HRESULT realismSignal=presentInfo.presentQueue->Signal(presentInfo.compositionFenceGPU, framesSentForPresentation);
    if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt>)
        presentInfo.realismScene.Complete(realismTicket,presentInfo.compositionFenceGPU,framesSentForPresentation,realismSignal);'''+tail[k+len(old):]
    s=s[:pos]+tail
    s=once(s,'    return real()->SetColorSpace1(ColorSpace);','''    const HRESULT result=real()->SetColorSpace1(ColorSpace);
    if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt>)
        presentInfo.realismScene.Color(ColorSpace,result);
    return result;''')
    s=once(s,'    return real()->SetFullscreenState(Fullscreen, pTarget);','''    if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt>)
        presentInfo.realismScene.Stop();
    return real()->SetFullscreenState(Fullscreen, pTarget);''')
    s=once(s,'    // reset counters used in buffer management','''    if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt>)
        presentInfo.realismScene.DrainBeforeFenceReset();

    // reset counters used in buffer management''')
    # This additional provider route bypasses its UI compositor. Do not mix
    # corrected and uncorrected frames if that path is selected.
    anchor='::presentPassthrough(UINT SyncInterval, UINT Flags)\n{'
    s=once(s,anchor,anchor+'''
    if constexpr (std::is_same_v<PresentType, FrameinterpolationPresentInfoExt>)
        presentInfo.realismScene.Stop();''')
    header.write_text(h,encoding='utf-8');src.write_text(s,encoding='utf-8')
    print('exact_sdk2_source_overlay_applied=1 original_compositor_retained=1 post_execute_fence=1 sdk1_abi_unchanged=1')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('sdk',type=Path);a=p.parse_args();patch(a.sdk)
