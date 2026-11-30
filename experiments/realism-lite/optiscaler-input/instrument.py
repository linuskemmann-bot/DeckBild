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
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkout',type=pathlib.Path);a=p.parse_args()
    root=a.checkout.resolve()
    def git(*args):return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
    if git('rev-parse','HEAD')!=PIN or git('status','--porcelain'):raise SystemExit('wrong or dirty checkout')
    src=root/'OptiScaler/inputs/FfxApi_Dx12.cpp';header=src.with_name('RealismInput.h')
    if header.exists():raise SystemExit('already instrumented')
    new=instrument(src.read_text(encoding='utf-8-sig'))
    header.write_bytes(pathlib.Path(__file__).with_name('RealismInput.h').read_bytes())
    src.write_text(new,encoding='utf-8')
    print('Exact FFX hook patched for read-only inspection; no game injection or GPU commands.')
