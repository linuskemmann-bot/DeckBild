// SPDX-License-Identifier: GPL-3.0-or-later
// Borrowed game-input descriptors, BEFORE OptiScaler routing. No GPU work,
// no pointer export, no retained resources, no changes to caller state.
#pragma once
#include <windows.h>
#include <ffx_upscale.h>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <locale.h>
#include "RealismInput.h"
namespace DeckBildGameInput {
enum class Route : unsigned { FfxInput=1, FfxExe=2, FfxProvider=3 };
struct Sample {
    unsigned rw,rh,ow,oh,dw,dh,mw,mh,df,mf,ds,ms,flags;
    float sx,sy,jx,jy,exposure,nearPlane,farPlane,fov,world;
    unsigned reset,mask;
};
inline bool Extract(const ffxDispatchDescHeader* h,Sample& s) noexcept {
    // Official SDK layout only. No arbitrary extension traversal or dereferencing
    // of borrowed GPU resource handles. Declared metadata is not actual GPU state.
    __try {
        if(!h||h->type!=FFX_API_DISPATCH_DESC_TYPE_UPSCALE)return false;
        const auto& d=*reinterpret_cast<const ffxDispatchDescUpscale*>(h);
        const auto& z=d.depth.description;const auto& m=d.motionVectors.description;
        if(!d.commandList||!d.depth.resource||!d.motionVectors.resource||
            d.depth.resource==d.motionVectors.resource||!d.color.resource||!d.output.resource||
            z.type!=FFX_API_RESOURCE_TYPE_TEXTURE2D||m.type!=FFX_API_RESOURCE_TYPE_TEXTURE2D||
            !z.width||!z.height||!m.width||!m.height||
            z.width>16384||z.height>16384||m.width>16384||m.height>16384||
            !d.renderSize.width||!d.renderSize.height||d.renderSize.width>16384||d.renderSize.height>16384||
            d.upscaleSize.width>16384||d.upscaleSize.height>16384||
            !std::isfinite(d.motionVectorScale.x)||!std::isfinite(d.motionVectorScale.y)||
            std::abs(d.motionVectorScale.x)>16384||std::abs(d.motionVectorScale.y)>16384)return false;
        s={d.renderSize.width,d.renderSize.height,d.upscaleSize.width,d.upscaleSize.height,
           z.width,z.height,m.width,m.height,z.format,m.format,d.depth.state,d.motionVectors.state,d.flags,
           d.motionVectorScale.x,d.motionVectorScale.y,d.jitterOffset.x,d.jitterOffset.y,d.preExposure,
           d.cameraNear,d.cameraFar,d.cameraFovAngleVertical,d.viewSpaceToMetersFactor,unsigned(d.reset),
           unsigned(d.exposure.resource!=nullptr)|(unsigned(d.reactive.resource!=nullptr)<<1)|
           (unsigned(d.transparencyAndComposition.resource!=nullptr)<<2)};
        return true;
    } __except(EXCEPTION_EXECUTE_HANDLER){return false;}
}
inline std::atomic<ULONGLONG> next[3]{};
inline std::atomic<unsigned long long> sequence[3]{};
inline _locale_t NumericLocale() noexcept {
    static _locale_t locale=_create_locale(LC_NUMERIC,"C");
    return locale;
}
inline void Number(char (&out)[32],float v,double lo,double hi,_locale_t locale) noexcept {
    if(std::isfinite(v)&&v>=lo&&v<=hi)_snprintf_l(out,sizeof(out),"%.9g",locale,double(v));
    else {out[0]='n';out[1]='u';out[2]='l';out[3]='l';out[4]=0;}
}
template<class Log>
void Observe(const ffxDispatchDescHeader* desc,Route route,Log log) noexcept {
    if(!RealismInput::Enabled())return;
    Sample s{};if(!Extract(desc,s))return;
    const unsigned i=unsigned(route)-1;if(i>=3)return;
    const auto now=GetTickCount64();auto n=next[i].load(std::memory_order_relaxed);
    if(now<n||!next[i].compare_exchange_strong(n,now+5000,std::memory_order_relaxed))return;
    auto locale=NumericLocale();if(!locale)return;
    char jx[32],jy[32],e[32],np[32],fp[32],fov[32],world[32];
    Number(jx,s.jx,-16,16,locale);Number(jy,s.jy,-16,16,locale);Number(e,s.exposure,0.000001,100000,locale);
    Number(np,s.nearPlane,-1e9,1e9,locale);Number(fp,s.farPlane,-1e9,1e9,locale);
    Number(fov,s.fov,0,3.141593,locale);Number(world,s.world,0,1e9,locale);
    char line[1024]{};
    const int size=_snprintf_l(line,sizeof(line),
      "stage=game_ffx_input route=%u sequence=%llu render=%ux%u target=%ux%u depth_size=%ux%u motion_size=%ux%u depth_fmt=%u motion_fmt=%u depth_state=%u motion_state=%u dispatch_flags=%u motion_scale=%.9g,%.9g jitter=%s,%s pre_exposure=%s camera_near=%s camera_far=%s vertical_fov=%s world_scale=%s reset=%u optional_mask=%u execution=0",
      locale,unsigned(route),sequence[i].fetch_add(1,std::memory_order_relaxed)+1,s.rw,s.rh,s.ow,s.oh,s.dw,s.dh,s.mw,s.mh,
      s.df,s.mf,s.ds,s.ms,s.flags,double(s.sx),double(s.sy),jx,jy,e,np,fp,fov,world,s.reset,s.mask);
    if(size>0&&size<int(sizeof(line)))try{log(line);}catch(...){}
}
}
