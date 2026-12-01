"""Pin-verified read-only FFX input adapter; never install or modify game resources."""
import argparse,pathlib,subprocess
PIN='90d9568d576d93ebb2d6c1c207596d21e9900651'
INCLUDE='#include "FfxApi_Dx12.h"'
ANCHOR='    if (evalResult == NVSDK_NGX_Result_Success)\n        return FFX_API_RETURN_OK;'
HOOK='''    if (evalResult == NVSDK_NGX_Result_Success)
    {
        const auto flags = _initParams[*context].flags;
        RealismInput::Inspect(*dispatchDesc,
            (flags & FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE) != 0,
            (flags & FFX_UPSCALE_ENABLE_DEPTH_INVERTED) != 0,
            (flags & FFX_UPSCALE_ENABLE_DISPLAY_RESOLUTION_MOTION_VECTORS) != 0,
            (flags & FFX_UPSCALE_ENABLE_MOTION_VECTORS_JITTER_CANCELLATION) != 0,
            [](const char* msg) { LOG_INFO("DeckBild Realism input: {}", msg); });
        return FFX_API_RETURN_OK;
    }'''
def instrument(src):
    if src.count(INCLUDE)!=1 or src.count(ANCHOR)!=1 or 'RealismInput' in src:
        raise ValueError('unexpected upstream layout')
    return src.replace(INCLUDE,INCLUDE+'\n#include "RealismInput.h"',1).replace(ANCHOR,HOOK,1)

def replace_once(src,anchor,replacement):
    if src.count(anchor)!=1:raise ValueError('unexpected host layout: '+anchor)
    return src.replace(anchor,replacement,1)

def instrument_common(src):
    src=replace_once(src,'#include "NVNGX_Parameter.h"','#include "NVNGX_Parameter.h"\n#include "RealismHost.h"')
    anchor='        evalResult = deviceContext->feature->Evaluate(InCmdList, InParameters);'
    return replace_once(src,anchor,anchor+'''
        if (evalResult)
            RealismHost::ObserveScene(InParameters, [](const char* msg) { LOG_INFO("DeckBild Realism host: {}", msg); });''')

def instrument_present(src):
    src=replace_once(src,'#include "wrapped_swapchain.h"','#include "wrapped_swapchain.h"\n#include "../inputs/RealismHost.h"')
    anchor='    auto fg = State::Instance().currentFG;\n    if (willPresent && fg != nullptr)'
    src=replace_once(src,anchor,'''    auto fg = State::Instance().currentFG;
    if (willPresent && isCurrent)
        RealismHost::ObservePresent(pSwapChain, cq, isD3D11 ? device : nullptr,
            State::Instance().isHdrActive,
            State::Instance().activeFgOutput != FGOutput::NoFG || Config::Instance()->FGEnabled.value_or_default(),
            fg != nullptr && fg->IsActive(), pPresentParameters != nullptr,
            Flags, [](const char* msg) { LOG_INFO("DeckBild Realism host: {}", msg); });
    if (willPresent && fg != nullptr)''')
    # Visible preview strictly at the final ordinary DXGI Present boundary.
    src=replace_once(src,'    // swapchain present\n'.replace('\\n','\n'),'''    // Experimental SDR color-only preview, disabled by default.
    RealismHost::PresentPreview(pSwapChain, cq,
        willPresent && isCurrent && !isUWP && pPresentParameters == nullptr &&
        pSwapChain == State::Instance().currentRealSwapchain &&
        !State::Instance().isHdrActive && !Config::Instance()->ForceHDR.value_or_default() &&
        State::Instance().activeFgOutput == FGOutput::NoFG &&
        State::Instance().currentFG == nullptr && !Config::Instance()->FGEnabled.value_or_default() &&
        !State::Instance().isRunningOnDXVK,
        Flags, [](const char* msg) { LOG_INFO("DeckBild Realism host: {}", msg); });
    // swapchain present
''')
    src=replace_once(src,'    return _real3->SetColorSpace1(ColorSpace);','''    auto result = _real3->SetColorSpace1(ColorSpace);
    RealismHost::ConfirmColorSpace(_real, ColorSpace, result);
    return result;''')
    # Existing wait also covers earlier shadow work on the same queue.
    # Do not release a live resource on timeout; failed resize can be retried.
    for marker in ('HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::ResizeBuffers(',
                   'HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::ResizeBuffers1('):
        start=src.index(marker)
        entry=src.index('{',start)+1
        src=src[:entry]+'\n    RealismHost::StopPreview(_real);'+src[entry:]
        end=src.index('    WaitForGPUIdle(_device);',start)+len('    WaitForGPUIdle(_device);')
        src=src[:end]+'\n    RealismHost::RetirePreview();\n    if (RealismHost::ShadowOptIn()) RealismHost::RetireShadow();'+src[end:]
    marker='            const bool isCurrent = IsCurrentSwapchain(this);'
    src=replace_once(src,marker,marker+'\n            RealismHost::StopPreview(_real);\n            if (RealismHost::PreviewOptIn()) { WaitForGPUIdle(_device); RealismHost::RetirePreview(); }\n            if (RealismHost::ShadowOptIn()) { WaitForGPUIdle(_device); RealismHost::RetireShadow(); }')
    # A display-mode transition also ends the experimental session.
    marker='HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::SetFullscreenState('
    entry=src.index('{',src.index(marker))+1
    src=src[:entry]+'\n    RealismHost::StopPreview(_real);'+src[entry:]
    return src

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkout',type=pathlib.Path);a=p.parse_args()
    root=a.checkout.resolve()
    def git(*args):return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
    if git('rev-parse','HEAD')!=PIN or git('status','--porcelain'):raise SystemExit('wrong or dirty checkout')
    src=root/'OptiScaler/inputs/FfxApi_Dx12.cpp';header=src.with_name('RealismInput.h')
    if header.exists():raise SystemExit('already instrumented')
    common=src.with_name('NVNGX_DLSS_Dx12.cpp')
    present=root/'OptiScaler/wrapped/wrapped_swapchain.cpp'
    host=src.with_name('RealismHost.h')
    if host.exists():raise SystemExit('host already instrumented')
    changes={src:instrument(src.read_text(encoding='utf-8-sig')),
             common:instrument_common(common.read_text(encoding='utf-8-sig')),
             present:instrument_present(present.read_text(encoding='utf-8-sig'))}
    kernel=src.parent/'realism-kernel'
    if kernel.exists():raise SystemExit('kernel already exists')
    source=pathlib.Path(__file__).resolve().parent.parent/'d3d12'
    kernel_files={name:(source/name).read_bytes() for name in ('scene-contract.h','frame-runtime.h','pipeline-factory.h','shadow-record.h','shadow-job.h','presentation-queue.h')}
    kernel_files['embedded-kernel.h']=(source/'build/embedded-kernel.h').read_bytes()
    kernel.mkdir()
    for name,data in kernel_files.items():(kernel/name).write_bytes(data)
    for path in (header,host):
        path.write_bytes(pathlib.Path(__file__).with_name(path.name).read_bytes())
    for path,content in changes.items():path.write_text(content,encoding='utf-8')
    print('Pinned FFX, common scene and native presentation observation entry points patched. GPU shadow diagnostic default off; no game installation.')
