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
    before='    auto evalResult = NVSDK_NGX_D3D12_EvaluateFeature((ID3D12GraphicsCommandList*) dispatchDesc->commandList, handle,'
    if src.count(before)!=1:raise ValueError('unexpected pre-evaluate route')
    route='''    if (RealismInput::Enabled())
    {
        const auto routeFlags = _initParams[*context].flags;
        RealismInput::InspectRouteBefore(*dispatchDesc,
            (routeFlags & FFX_UPSCALE_ENABLE_DISPLAY_RESOLUTION_MOTION_VECTORS) != 0,
            (routeFlags & FFX_UPSCALE_ENABLE_MOTION_VECTORS_JITTER_CANCELLATION) != 0,
            [](const char* msg) { LOG_INFO("DeckBild Realism route: {}", msg); });
    }
'''
    return src.replace(INCLUDE,INCLUDE+'\n#include "RealismInput.h"',1).replace(before,route+before,1).replace(ANCHOR,HOOK,1)

def replace_once(src,anchor,replacement):
    if src.count(anchor)!=1:raise ValueError('unexpected host layout: '+anchor)
    return src.replace(anchor,replacement,1)

def instrument_fsr_backend(src):
    src=replace_once(src,'#include "FSR31Feature_Dx12.h"','#include "FSR31Feature_Dx12.h"\n#include "../../inputs/RealismInput.h"')
    anchor='    auto result = FfxApiProxy::D3D12_Dispatch(&_context, &params.header);'
    return replace_once(src,anchor,'''    // Metadata only: actual chosen FSR backend, after upstream barriers.
    if (RealismInput::Enabled())
        RealismInput::InspectBackend(params, Device, InCommandList,
            static_cast<unsigned long long>(_frameCount),
            State::Instance().activeFgOutput == FGOutput::NoFG &&
            State::Instance().currentFG == nullptr && !Config::Instance()->FGEnabled.value_or_default(),
            [](const char* msg) { LOG_INFO("DeckBild Realism backend: {}", msg); });
'''+anchor)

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
    const bool realismEligible = willPresent && isCurrent && !isUWP && pPresentParameters == nullptr &&
        pSwapChain == State::Instance().currentRealSwapchain &&
        !isD3D11 && (RealismHost::DualRequested() || (!State::Instance().isHdrActive && !Config::Instance()->ForceHDR.value_or_default())) &&
        State::Instance().activeFgOutput == FGOutput::NoFG &&
        State::Instance().currentFG == nullptr && !Config::Instance()->FGEnabled.value_or_default() &&
        !State::Instance().isRunningOnDXVK;
    RealismHost::PresentPreview(pSwapChain, cq, realismEligible,
        Flags, [](const char* msg) { spdlog::info("DeckBild Realism managed: {}", msg); });
    // swapchain present
''')
    src=replace_once(src,'    if (willPresent)\n        DeferredRelease::Process();','    RealismHost::AfterPreviewPresent(pSwapChain, cq, realismEligible, Flags, presentResult);\n    if (willPresent)\n        DeferredRelease::Process();')
    src=replace_once(src,'    return _real3->SetColorSpace1(ColorSpace);','''    auto result = _real3->SetColorSpace1(ColorSpace);
    RealismHost::ConfirmColorSpace(_real, ColorSpace, result);
    return result;''')
    # Existing wait also covers earlier shadow work on the same queue.
    # Do not release a live resource on timeout; failed resize can be retried.
    for marker in ('HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::ResizeBuffers(',
                   'HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::ResizeBuffers1('):
        start=src.index(marker)
        entry=src.index('{',start)+1
        same_queue='ppPresentQueue == nullptr' if marker.endswith('ResizeBuffers1(') else 'true'
        src=src[:entry]+'\n    RealismHost::BeginPreviewResize(_real, '+same_queue+');'+src[entry:]
        end=src.index('    WaitForGPUIdle(_device);',start)+len('    WaitForGPUIdle(_device);')
        src=src[:end]+'\n    RealismHost::RetirePreview();\n    if (RealismHost::ShadowOptIn()) RealismHost::RetireShadow();'+src[end:]
        # Both pinned methods join their actual resize-result paths here,
        # before OptiScaler may itself negotiate HDR on the original chain.
        anchor='    if (result == DXGI_ERROR_DEVICE_REMOVED && State::Instance().currentD3D12Device != nullptr)'
        pos=src.index(anchor,start)
        src=src[:pos]+'    RealismHost::FinishPreviewResize(_real, result);\n\n'+src[pos:]
    for marker in ('HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::ResizeBuffers(',
                   'HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::ResizeBuffers1('):
        start=src.index(marker);end=src.index('\nHRESULT ',start+1)
        body=src[start:end]
        body=replace_once(body,'                    result = _real3->SetColorSpace1(hdrCS);',
            '                    result = _real3->SetColorSpace1(hdrCS);\n                    if (RealismHost::DualRequested()) RealismHost::ConfirmColorSpace(_real, hdrCS, result);')
        src=src[:start]+body+src[end:]
    marker='            const bool isCurrent = IsCurrentSwapchain(this);'
    src=replace_once(src,marker,marker+'\n            RealismHost::StopPreview(_real);\n            if (RealismHost::PreviewOptIn()) RealismHost::RetirePreview();\n            if (RealismHost::ShadowOptIn()) { WaitForGPUIdle(_device); RealismHost::RetireShadow(); }')
    # A display-mode transition also ends the experimental session.
    marker='HRESULT STDMETHODCALLTYPE WrappedIDXGISwapChain4::SetFullscreenState('
    entry=src.index('{',src.index(marker))+1
    src=src[:entry]+'\n    RealismHost::StopPreview(_real);'+src[entry:]
    return src


def native_entry(src,marker,code):
    if src.count(marker)!=1:raise ValueError('unexpected native entry '+marker)
    pos=src.index('{',src.index(marker))+1
    return src[:pos]+'\n'+code+'\n'+src[pos:]

def instrument_native_startup(src):
    src=replace_once(src,'#include <hooks/Dxgi_Hooks.h>','#include <hooks/Dxgi_Hooks.h>\n#include "inputs/RealismNative.h"')
    anchor='        CheckForExcludedProcess();\n\n        if (_passThruMode)'
    src=replace_once(src,'        PrepareLogger();\n\n        spdlog::warn("{0} loaded", VER_PRODUCT_NAME);','''        // Opt-in managed effect gets the same dedicated local evidence log.
        if (RealismNative::ManagedEvidenceRequested())
        {
            Config::Instance()->LogToFile.set_volatile_value(true);
            Config::Instance()->LogFileName.set_volatile_value(
                (Util::ExePath().parent_path() / L"DeckBildRealism.log").wstring());
            Config::Instance()->LogLevel.set_volatile_value(2);
            Config::Instance()->LogAsync.set_volatile_value(false);
        }
        PrepareLogger();
        if (RealismNative::ManagedEvidenceRequested()) spdlog::info("DeckBild Realism managed: managed_startup=1");

        spdlog::warn("{0} loaded", VER_PRODUCT_NAME);''')
    return replace_once(src,anchor,'''        CheckForExcludedProcess();

        // Separate native observation mode: use the existing original-DXGI
        // loader, then exit startup before ALL regular OptiScaler hooks.
        // No driver/upscaler proxies, spoofing, plugins or FG initialized.
        if (!_passThruMode && RealismNative::Requested() &&
            _wcsicmp(Util::DllPath().filename().wstring().c_str(), L"dxgi.dll") == 0)
        {
            // Native opt-in effect only: use a distinct local evidence log.
            // Config overrides are volatile; do not rewrite any user's INI.
            if (RealismNative::NativeStage() == RealismNative::Stage::Effect)
            {
                Config::Instance()->LogToFile.set_volatile_value(true);
                Config::Instance()->LogFileName.set_volatile_value(
                    (Util::ExePath().parent_path() / L"DeckBildRealism.log").wstring());
                Config::Instance()->LogLevel.set_volatile_value(2);
                Config::Instance()->LogAsync.set_volatile_value(false);
            }
            PrepareLogger();
            NtdllProxy::Init();
            KernelBaseProxy::Init();
            Kernel32Proxy::Init();
            _passThruMode = true;
            CheckWorkingMode();
            RealismNative::active = State::Instance().workingMode == WorkingMode::Dxgi &&
                                    DxgiProxy::Module() != nullptr;
            spdlog::info("DeckBild Realism native probe: {} stage={}", RealismNative::active ? "DXGI-only" : "bypass", static_cast<int>(RealismNative::NativeStage()));
            break;
        }

        if (_passThruMode)''')

def instrument_native_exports(src):
    src=replace_once(src,'#include <proxies/KernelBase_Proxy.h>','#include <proxies/KernelBase_Proxy.h>\n#include <wrapped/wrapped_factory.h>\n#include "../inputs/RealismNative.h"')
    marker='HRESULT WINAPI _CreateDXGIFactory(REFIID riid, IDXGIFactory** ppFactory)'
    helper='''// Only wrap known DXGI factory interfaces; keep original HRESULT and
// ownership when an allocation fails or an unsupported IID is requested.
template<class T>
static HRESULT NativeFactoryResult(HRESULT result, REFIID riid, T** ppFactory)
{
    if (!RealismNative::WrapRequested() || FAILED(result) || !ppFactory || !*ppFactory)
        return result;
    if (riid != __uuidof(IDXGIFactory) && riid != __uuidof(IDXGIFactory1) &&
        riid != __uuidof(IDXGIFactory2) && riid != __uuidof(IDXGIFactory3) &&
        riid != __uuidof(IDXGIFactory4) && riid != __uuidof(IDXGIFactory5) &&
        riid != __uuidof(IDXGIFactory6) && riid != __uuidof(IDXGIFactory7))
        return result;
    try {
        auto wrapper = new (std::nothrow) WrappedIDXGIFactory7(reinterpret_cast<IDXGIFactory*>(*ppFactory));
        if (wrapper) *ppFactory = reinterpret_cast<T*>(wrapper);
    } catch (...) {}
    return result;
}

'''
    src=replace_once(src,marker,helper+marker)
    for name,args in [('CreateDxgiFactory_', 'riid, ppFactory'),('CreateDxgiFactory1_', 'riid, ppFactory'),('CreateDxgiFactory2_Hooked','flags, riid, ppFactory')]:
        anchor=f'    return DxgiProxy::{name}()({args});'
        src=replace_once(src,anchor,f'    return NativeFactoryResult(DxgiProxy::{name}()({args}), riid, ppFactory);')
    return src

def instrument_native_factory(src):
    src=replace_once(src,'#include "wrapped_factory.h"','#include "wrapped_factory.h"\n#include "wrapped_swapchain.h"\n#include "../inputs/RealismNative.h"')
    anchor='static UINT fCount = 0;'
    helper='''template<class T>
static HRESULT NativeSwapchainResult(HRESULT result, IUnknown* device, HWND window, T** output)
{
    if (FAILED(result) || !device || !window || !output || !*output)
        return result;
    Microsoft::WRL::ComPtr<ID3D12CommandQueue> queue;
    if (FAILED(device->QueryInterface(IID_PPV_ARGS(&queue))) ||
        queue->GetDesc().Type != D3D12_COMMAND_LIST_TYPE_DIRECT)
        return result;
    DXGI_SWAP_CHAIN_DESC desc{};
    if (FAILED((*output)->GetDesc(&desc)) || desc.BufferDesc.Width < 640 || desc.BufferDesc.Height < 360)
        return result;
    try {
        auto wrapper = new (std::nothrow) WrappedIDXGISwapChain4(*output, device, window, desc.Flags, false, *output);
        if (wrapper) { *output = static_cast<T*>(wrapper); spdlog::info("DeckBild Realism native: native_swapchain wrapped=1"); }
    } catch (...) {}
    return result;
}

'''
    src=replace_once(src,anchor,helper+anchor)
    entries=[
      ('WrappedIDXGIFactory7::EnumAdapters(', '    if (RealismNative::Active()) return _real->EnumAdapters(Adapter, ppAdapter);'),
      ('WrappedIDXGIFactory7::EnumAdapters1(', '    if (RealismNative::Active()) return _real1 ? _real1->EnumAdapters1(Adapter, ppAdapter) : E_NOTIMPL;'),
      ('WrappedIDXGIFactory7::EnumAdapterByLuid(', '    if (RealismNative::Active()) return _real4 ? _real4->EnumAdapterByLuid(AdapterLuid, riid, ppvAdapter) : E_NOTIMPL;'),
      ('WrappedIDXGIFactory7::EnumWarpAdapter(', '    if (RealismNative::Active()) return _real4 ? _real4->EnumWarpAdapter(riid, ppvAdapter) : E_NOTIMPL;'),
      ('WrappedIDXGIFactory7::EnumAdapterByGpuPreference(', '    if (RealismNative::Active()) return _real6 ? _real6->EnumAdapterByGpuPreference(Adapter, GpuPreference, riid, ppvAdapter) : E_NOTIMPL;'),
      ('WrappedIDXGIFactory7::CreateSwapChain(', '''    if (RealismNative::Active()) {
        auto result = _real->CreateSwapChain(pDevice, pDesc, ppSwapChain);
        return NativeSwapchainResult(result, pDevice, pDesc ? pDesc->OutputWindow : nullptr, ppSwapChain);
    }'''),
      ('WrappedIDXGIFactory7::CreateSwapChainForHwnd(', '''    if (RealismNative::Active()) {
        if (!_real2) return E_NOTIMPL;
        auto result = _real2->CreateSwapChainForHwnd(pDevice, hWnd, pDesc, pFullscreenDesc, pRestrictToOutput, ppSwapChain);
        return NativeSwapchainResult(result, pDevice, hWnd, ppSwapChain);
    }'''),
      ('WrappedIDXGIFactory7::CreateSwapChainForCoreWindow(', '''    if (RealismNative::Active()) return _real2 ? _real2->CreateSwapChainForCoreWindow(pDevice, pWindow, pDesc, pRestrictToOutput, ppSwapChain) : E_NOTIMPL;''')]
    for marker,code in entries:src=native_entry(src,marker,code)
    return src

def instrument_native_present(src):
    src=replace_once(src,'#include "../inputs/RealismHost.h"','#include "../inputs/RealismHost.h"\n#include "../inputs/RealismNative.h"')
    entries=[
      ('WrappedIDXGISwapChain4::Present(', '''    if (RealismNative::Active()) {
        std::scoped_lock lock(RealismNative::Gate());
        RealismNative::Correct(_real, _device, _owner == _real, Flags, [](const char* msg) {
            spdlog::info("DeckBild Realism native: {}", msg);
        });
        RealismNative::Observe(_real, _device, Flags, [](UINT64 w, UINT h, UINT fmt, bool neutral) {
            spdlog::info("DeckBild Realism native probe: verified direct queue; buffer={}x{} format={} metadata_only=1 neutral_contract_observe={}", w, h, fmt, neutral ? 1 : 0);
        });
        auto hr=_real ? _real->Present(SyncInterval, Flags) : DXGI_ERROR_DEVICE_REMOVED;
        RealismNative::AfterPresent(_real,_device,Flags,hr);
        return hr;
    }'''),
      ('WrappedIDXGISwapChain4::Present1(', '''    if (RealismNative::Active()) {
        std::scoped_lock lock(RealismNative::Gate());
        // Present1 is not an output route; stop if a corrected session existed.
        if (RealismNative::OutputRequested()) {
            RealismNative::Output().Retire();
            RealismNative::Reason("present1_unsupported",[](const char* msg){spdlog::info("DeckBild Realism native: {}",msg);});
            RealismNative::Warmup().Stop();\n            RealismNative::Output().Transition(_real, 0);
        }
        return _real1 ? _real1->Present1(SyncInterval, Flags, pPresentParameters) : DXGI_ERROR_DEVICE_REMOVED;
    }'''),
      ('WrappedIDXGISwapChain4::ResizeBuffers(', '''    if (RealismNative::Active()) {
        std::scoped_lock lock(RealismNative::Gate());
        RealismNative::StopObservation();
        if (!RealismNative::BeforeResize(_real, true)) return DXGI_ERROR_WAS_STILL_DRAWING;
        auto result = _real->ResizeBuffers(BufferCount, Width, Height, NewFormat, SwapChainFlags);
        RealismNative::AfterResize(_real, result);
        return result;
    }'''),
      ('WrappedIDXGISwapChain4::ResizeBuffers1(', '''    if (RealismNative::Active()) {
        std::scoped_lock lock(RealismNative::Gate());
        RealismNative::StopObservation();
        if (!RealismNative::BeforeResize(_real, ppPresentQueue == nullptr)) return DXGI_ERROR_WAS_STILL_DRAWING;
        if (ppPresentQueue != nullptr) RealismNative::nativeQueueChanged = true;
        auto result = _real3 ? _real3->ResizeBuffers1(BufferCount, Width, Height, Format, SwapChainFlags, pCreationNodeMask, ppPresentQueue) : E_NOTIMPL;
        RealismNative::AfterResize(_real, result);
        return result;
    }'''),
      ('WrappedIDXGISwapChain4::SetFullscreenState(', '''    if (RealismNative::Active()) {
        std::scoped_lock lock(RealismNative::Gate());
        RealismNative::StopObservation();
        if (!RealismNative::BeforeTransition(_real)) return DXGI_ERROR_WAS_STILL_DRAWING;
        return _real->SetFullscreenState(Fullscreen, pTarget);
    }'''),
      ('WrappedIDXGISwapChain4::SetColorSpace1(', '''    if (RealismNative::Active()) {
        std::scoped_lock lock(RealismNative::Gate());
        auto result = _real3 ? _real3->SetColorSpace1(ColorSpace) : E_NOTIMPL;
        if (RealismNative::OutputRequested()) {
            RealismNative::Output().Color(_real, ColorSpace, result);
            spdlog::info("DeckBild Realism native: native_color observed={} value={}", SUCCEEDED(result)?1:0, static_cast<unsigned>(ColorSpace));
        }
        return result;
    }'''),
      ('WrappedIDXGISwapChain4::Release()', '''    if (RealismNative::Active()) {
        std::scoped_lock lock(RealismNative::Gate());
        ULONG remaining=InterlockedDecrement(&_refcount);
        if (!remaining) {
            // On a timeout the process-lifetime output retains in-flight resources.
            // Never destruct a live GPU allocation.
            RealismNative::BeforeTransition(_real);
            _owner->Release(); delete this;
        }
        return remaining;
    }''')]
    for marker,code in entries:src=native_entry(src,marker,code)
    # Retain the queue for the entire wrapper lifetime, including resize and
    # final release. Never apply this change to regular OptiScaler wrappers.
    src=replace_once(src,'    _device2 = _device;',
        '    _device2 = _device;\n    if (RealismNative::WrapRequested() && _device) _device->AddRef();')
    src=replace_once(src,'WrappedIDXGISwapChain4::~WrappedIDXGISwapChain4() {}',
        'WrappedIDXGISwapChain4::~WrappedIDXGISwapChain4() { if (RealismNative::WrapRequested() && _device) _device->Release(); }')
    return src

def instrument_xefg_observation(src):
    src=replace_once(src,'#include "XeFG_Dx12.h"','#include "XeFG_Dx12.h"\n#include "../../inputs/RealismFGObserve.h"')
    return replace_once(src,'    // When using Hudfix, we always copy hudless as swapchain size', '''    // Metadata only after the actual XeFG SetPresentId success. No GPU access.
    if (RealismFGObserve::Enabled() && RealismFGObserve::Due())
    {
        const auto hudless = GetResource(FG_ResourceType::HudlessColor, fIndex);
        RealismFGObserve::XeFG(willDispatchFrame, static_cast<unsigned>(fIndex),
            IsResourceReady(FG_ResourceType::Depth, fIndex),
            IsResourceReady(FG_ResourceType::Velocity, fIndex),
            IsResourceReady(FG_ResourceType::HudlessColor, fIndex),
            hudless.has_value(), _gameCommandQueue != nullptr, _swapChainContext != nullptr,
            [](const char* msg) { LOG_INFO("DeckBild Realism FG: {}", msg); });
        RealismFGObserve::Snapshot("xefg", willDispatchFrame, static_cast<unsigned>(fIndex),
            _resourceMutex[fIndex], _frameResources[fIndex], FG_ResourceType::HudlessColor,
            FG_ResourceType::Depth, FG_ResourceType::Velocity, FG_ResourceType::UIColor,
            [](const char* msg) { LOG_INFO("DeckBild Realism FG: {}", msg); });
    }

    // When using Hudfix, we always copy hudless as swapchain size''')

def instrument_fsrfg_observation(src):
    src=replace_once(src,'#include "FSRFG_Dx12.h"','#include "FSRFG_Dx12.h"\n#include "../../inputs/RealismFGObserve.h"')
    src=replace_once(src,'    LOG_DEBUG("D3D12_Configure result: {0:X}, frame: {1}, fIndex: {2}", retCode, willDispatchFrame, fIndex);',
        '''    LOG_DEBUG("D3D12_Configure result: {0:X}, frame: {1}, fIndex: {2}", retCode, willDispatchFrame, fIndex);
    if (retCode == FFX_API_RETURN_OK && _isActive && RealismFGObserve::Enabled() &&
        RealismFGObserve::Due(RealismFGObserve::Stage::FSRConfigure))
    {
        RealismFGObserve::FSRConfigure(willDispatchFrame, static_cast<unsigned>(fIndex),
            IsResourceReady(FG_ResourceType::Depth, fIndex),
            IsResourceReady(FG_ResourceType::Velocity, fIndex),
            IsResourceReady(FG_ResourceType::HudlessColor, fIndex),
            fgConfig.HUDLessColor.resource != nullptr, _gameCommandQueue != nullptr, _fgContext != nullptr,
            [](const char* msg) { LOG_INFO("DeckBild Realism FG: {}", msg); });
        RealismFGObserve::Snapshot("fsrfg", willDispatchFrame, static_cast<unsigned>(fIndex),
            _resourceMutex[fIndex], _frameResources[fIndex], FG_ResourceType::HudlessColor,
            FG_ResourceType::Depth, FG_ResourceType::Velocity, FG_ResourceType::UIColor,
            [](const char* msg) { LOG_INFO("DeckBild Realism FG: {}", msg); });
    }''')
    return replace_once(src,'    auto dispatchResult = FfxApiProxy::D3D12_Dispatch(&_fgContext, &params->header);',
        '''    // After upstream duplicate/paused/reset checks, before generation dispatch.
    // The requested generated count is NOT an observed presented frame count.
    if (RealismFGObserve::Enabled() && RealismFGObserve::Due(RealismFGObserve::Stage::FSRCallback))
        RealismFGObserve::FSRCallback(params->frameID, static_cast<unsigned>(params->numGeneratedFrames),
            params->reset != 0, params->presentColor.resource != nullptr, params->commandList != nullptr,
            [](const char* msg) { LOG_INFO("DeckBild Realism FG: {}", msg); });
    auto dispatchResult = FfxApiProxy::D3D12_Dispatch(&_fgContext, &params->header);''')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkout',type=pathlib.Path);p.add_argument('--lab-bridge',type=pathlib.Path);a=p.parse_args()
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
             present:instrument_native_present(instrument_present(present.read_text(encoding='utf-8-sig')))}
    for rel,fn in [('upscalers/fsr31/FSR31Feature_Dx12.cpp',instrument_fsr_backend),('dllmain.cpp',instrument_native_startup),('exports/dxgi.h',instrument_native_exports),('wrapped/wrapped_factory.cpp',instrument_native_factory),('framegen/xefg/XeFG_Dx12.cpp',instrument_xefg_observation),('framegen/ffx/FSRFG_Dx12.cpp',instrument_fsrfg_observation)]:
        p=root/'OptiScaler'/rel
        changes[p]=fn(p.read_text(encoding='utf-8-sig'))
    if a.lab_bridge is not None:
        # Exact first-party telemetry producer. Opt-in CI builds only.
        # FFX successful dispatch observes metadata, never reads GPU buffers.
        probe=a.lab_bridge.resolve().read_bytes()
        if b'namespace DeckBildProbe' not in probe or b'"fsr_dispatch' not in probe:
            # C++ JSON literals contain escaped quotes.
            if b'namespace DeckBildProbe' not in probe or b'fsr_dispatch' not in probe:
                raise ValueError('wrong Lab producer')
        changes[src]=replace_once(changes[src],'#include "RealismInput.h"','#include "RealismInput.h"\n#include "DeckBildProbe.h"')
        lab_hook=HOOK.replace('        return FFX_API_RETURN_OK;', '''        DeckBildProbe::Observe(dispatchDesc->renderSize.width, dispatchDesc->renderSize.height,
            dispatchDesc->upscaleSize.width, dispatchDesc->upscaleSize.height,
            dispatchDesc->color.resource != nullptr, dispatchDesc->depth.resource != nullptr,
            dispatchDesc->motionVectors.resource != nullptr, dispatchDesc->exposure.resource != nullptr,
            reactive != nullptr);
        return FFX_API_RETURN_OK;''')
        changes[src]=replace_once(changes[src],HOOK,lab_hook)
        src.with_name('DeckBildProbe.h').write_bytes(probe)
    kernel=src.parent/'realism-kernel'
    if kernel.exists():raise SystemExit('kernel already exists')
    source=pathlib.Path(__file__).resolve().parent.parent/'d3d12'
    kernel_files={name:(source/name).read_bytes() for name in ('scene-contract.h','frame-runtime.h','pipeline-factory.h','shadow-record.h','shadow-job.h','presentation-queue.h','native-output.h','model-route.h','startup-guard.h')}
    architecture=source.parent/'architecture'
    for name in ('frame-contract-v1.h','dxgi-observe-v1.h'):
        kernel_files[name]=(architecture/name).read_bytes()
    kernel_files['embedded-kernel.h']=(source/'build/embedded-kernel.h').read_bytes()
    axial=source/'build/embedded-axial-candidate.h'
    if axial.is_file():kernel_files[axial.name]=axial.read_bytes()
    hdr=source/'build/embedded-hdr-direct.h'
    if hdr.is_file():kernel_files[hdr.name]=hdr.read_bytes()
    kernel.mkdir()
    for name,data in kernel_files.items():(kernel/name).write_bytes(data)
    for path in (header,host,src.with_name('RealismNative.h'),src.with_name('RealismFGObserve.h')):
        path.write_bytes(pathlib.Path(__file__).with_name(path.name).read_bytes())
    for path,content in changes.items():path.write_text(content,encoding='utf-8')
    print('Pinned FFX, common scene and native presentation observation entry points patched. GPU shadow diagnostic default off; no game installation.')
