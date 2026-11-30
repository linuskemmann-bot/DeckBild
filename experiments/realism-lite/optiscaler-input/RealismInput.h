// SPDX-License-Identifier: GPL-3.0-or-later
// Read-only resource description probe, intended for the pinned OptiScaler FFX input.
// No textures read, retained, modified or uploaded. No resource barriers or commands.
// Compiled as a template against the actual upstream FFX descriptor types.
#pragma once
#include <windows.h>
#include <d3d12.h>
#include <atomic>
#include <cmath>
#include <cstdio>
namespace RealismInput {
struct Texture {
    unsigned width=0,height=0,format=0,mips=0,arraySize=0,samples=0;
    bool present=false,texture2d=false,shaderReadable=false;
};
inline Texture Describe(ID3D12Resource* resource) noexcept {
    Texture t;
    if(!resource)return t;
    const auto d=resource->GetDesc();
    t.present=true;t.texture2d=d.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D;
    if(d.Width<=16384&&d.Height<=16384){t.width=static_cast<unsigned>(d.Width);t.height=d.Height;}
    t.format=static_cast<unsigned>(d.Format);t.mips=d.MipLevels;t.arraySize=d.DepthOrArraySize;t.samples=d.SampleDesc.Count;
    t.shaderReadable=(d.Flags&D3D12_RESOURCE_FLAG_DENY_SHADER_RESOURCE)==0;
    return t;
}
inline bool CompatibleColor(const Texture& t,unsigned w,unsigned h) noexcept {
    return t.present&&t.texture2d&&t.shaderReadable&&t.width==w&&t.height==h&&
        t.mips==1&&t.arraySize==1&&t.samples==1&&
        (t.format==DXGI_FORMAT_R16G16B16A16_FLOAT||t.format==DXGI_FORMAT_R32G32B32A32_FLOAT);
}
inline std::atomic<unsigned long long> last{0};
inline bool Enabled() noexcept {
    // Opt-in via a future approved test profile; no game change by default.
    char app[32]={},opt[8]={};
    return GetEnvironmentVariableA("SteamAppId",app,32)==6&&
        app[0]=='2'&&app[1]=='9'&&app[2]=='2'&&app[3]=='0'&&app[4]=='3'&&app[5]=='0'&&
        GetEnvironmentVariableA("DECKBILD_REALISM_INSPECT",opt,8)==1&&opt[0]=='1';
}
template<class Dispatch,class Log>
void Inspect(const Dispatch& d,bool hdrFlag,bool reverseDepth,bool displayMotion,bool jitterMotion,Log log) noexcept {
    const auto now=GetTickCount64();auto old=last.load(std::memory_order_relaxed);
    if(now-old<5000||!last.compare_exchange_strong(old,now,std::memory_order_relaxed))return;
    if(!Enabled())return;
    const unsigned w=d.renderSize.width,h=d.renderSize.height;
    if(!w||!h||w>16384||h>16384)return;
    const auto color=Describe(static_cast<ID3D12Resource*>(d.color.resource));
    const auto depth=Describe(static_cast<ID3D12Resource*>(d.depth.resource));
    const auto motion=Describe(static_cast<ID3D12Resource*>(d.motionVectors.resource));
    const auto output=Describe(static_cast<ID3D12Resource*>(d.output.resource));
    const bool expOK=std::isfinite(d.preExposure)&&d.preExposure>=1.f/1024&&d.preExposure<=1024;
    const bool motionScaleOK=std::isfinite(d.motionVectorScale.x)&&std::isfinite(d.motionVectorScale.y);
    // FFX creation flags are declared by the engine; they do not prove color
    // primaries, pre-exposure convention, resource state, or absence of UI.
    // Even a compatible texture must not enable Realism until those are verified.
    char text[1024]={};
    int n=snprintf(text,sizeof(text),
      "render=%ux%u target=%ux%u color=%ux%u dxgi=%u compatible=%u depth=%ux%u dxgi=%u motion=%ux%u dxgi=%u output=%ux%u dxgi=%u hdr_declared=%u depth_inverted=%u mv_display=%u mv_jittered=%u exposure_valid=%u pre_exposure=%.6g motion_scale_valid=%u mv_scale=%.6g,%.6g reset=%u status=metadata_only",
      w,h,d.upscaleSize.width,d.upscaleSize.height,
      color.width,color.height,color.format,unsigned(CompatibleColor(color,w,h)),
      depth.width,depth.height,depth.format,motion.width,motion.height,motion.format,
      output.width,output.height,output.format,unsigned(hdrFlag),unsigned(reverseDepth),unsigned(displayMotion),unsigned(jitterMotion),
      unsigned(expOK),expOK?double(d.preExposure):0.0,unsigned(motionScaleOK),
      motionScaleOK?double(d.motionVectorScale.x):0.0,motionScaleOK?double(d.motionVectorScale.y):0.0,unsigned(d.reset!=0));
    if(n>0&&n<static_cast<int>(sizeof(text)))try{log(text);}catch(...){}
}
}
