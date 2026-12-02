// SPDX-License-Identifier: GPL-3.0-or-later
// Read-only resource description probe, intended for the pinned OptiScaler FFX input.
// No textures read, retained, modified or uploaded. No resource barriers or commands.
// Compiled as a template against the actual upstream FFX descriptor types.
#pragma once
#include <windows.h>
#include <d3d12.h>
#include <ffx_upscale.h>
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
// Independent throttling for the before-evaluation route. Descriptors are
// declarations, not actual GPU state/ownership or temporal-history evidence.
inline std::atomic<unsigned long long> routeLast{0};
template<class Dispatch,class Log>
void InspectRouteBefore(const Dispatch& d,bool displayMotion,bool jitterMotion,Log log) noexcept {
    if(!Enabled())return;
    const auto now=GetTickCount64();auto old=routeLast.load(std::memory_order_relaxed);
    if(now-old<5000||!routeLast.compare_exchange_strong(old,now,std::memory_order_relaxed))return;
    const unsigned w=d.renderSize.width,h=d.renderSize.height;
    const auto color=Describe(static_cast<ID3D12Resource*>(d.color.resource));
    const auto depth=Describe(static_cast<ID3D12Resource*>(d.depth.resource));
    const auto motion=Describe(static_cast<ID3D12Resource*>(d.motionVectors.resource));
    const auto output=Describe(static_cast<ID3D12Resource*>(d.output.resource));
    auto exact=[&](const Texture& t,unsigned f){
        return t.present&&t.texture2d&&t.shaderReadable&&t.width==w&&t.height==h&&
               t.mips==1&&t.arraySize==1&&t.samples==1&&t.format==f;
    };
    const bool distinct=d.color.resource&&d.depth.resource&&d.motionVectors.resource&&d.output.resource&&
        d.color.resource!=d.depth.resource&&d.color.resource!=d.motionVectors.resource&&
        d.depth.resource!=d.motionVectors.resource&&d.output.resource!=d.color.resource&&
        d.output.resource!=d.depth.resource&&d.output.resource!=d.motionVectors.resource;
    const bool validExtent=w>=4&&h>=4&&w<=1280&&h<=800;
    const bool expOK=std::isfinite(d.preExposure)&&d.preExposure>=1.f/1024&&d.preExposure<=1024;
    const bool mvOK=std::isfinite(d.motionVectorScale.x)&&std::isfinite(d.motionVectorScale.y)&&
        d.motionVectorScale.x!=0&&d.motionVectorScale.y!=0;
    const bool plain=d.header.pNext==nullptr;
    const bool declaredRead=d.color.state==FFX_API_RESOURCE_STATE_COMPUTE_READ&&
        d.depth.state==FFX_API_RESOURCE_STATE_COMPUTE_READ&&d.motionVectors.state==FFX_API_RESOURCE_STATE_COMPUTE_READ;
    const bool shapeCandidate=validExtent&&exact(color,DXGI_FORMAT_R32G32B32A32_FLOAT)&&
        exact(depth,DXGI_FORMAT_R32_FLOAT)&&exact(motion,DXGI_FORMAT_R32G32_FLOAT)&&
        !displayMotion&&expOK&&mvOK&&distinct&&plain&&declaredRead&&d.commandList;
    char text[1024]={};
    int n=snprintf(text,sizeof(text),
      "stage=before_evaluate render=%ux%u target=%ux%u output=%ux%u color_fmt=%u depth_fmt=%u motion_fmt=%u output_fmt=%u extent_ok=%u color_exact=%u depth_exact=%u motion_exact=%u states_declared_read=%u distinct_ptrs=%u no_extension_chain=%u mv_display=%u mv_jittered=%u exposure_valid=%u motion_scale_nonzero=%u reset=%u shape_candidate=%u actual_states_verified=0 ownership_verified=0 history_verified=0 pre_ui_verified=0 execution=0",
      w,h,d.upscaleSize.width,d.upscaleSize.height,output.width,output.height,
      color.format,depth.format,motion.format,output.format,unsigned(validExtent),
      unsigned(exact(color,DXGI_FORMAT_R32G32B32A32_FLOAT)),unsigned(exact(depth,DXGI_FORMAT_R32_FLOAT)),
      unsigned(exact(motion,DXGI_FORMAT_R32G32_FLOAT)),unsigned(declaredRead),unsigned(distinct),
      unsigned(plain),unsigned(displayMotion),unsigned(jitterMotion),unsigned(expOK),unsigned(mvOK),
      unsigned(d.reset!=0),unsigned(shapeCandidate));
    if(n>0&&n<static_cast<int>(sizeof(text)))try{log(text);}catch(...){}
}
// The actual selected FSR backend entry, after its existing barriers and
// optional exposure setup. Observe only, never replace the descriptor.
inline std::atomic<unsigned long long> backendLast{0};
template<class Dispatch,class Log>
void InspectBackend(const Dispatch& d,ID3D12Device* device,ID3D12GraphicsCommandList* list,
                    unsigned long long frame,bool fgOff,Log log) noexcept {
    if(!Enabled())return;
    const auto now=GetTickCount64();auto old=backendLast.load(std::memory_order_relaxed);
    if(now-old<5000||!backendLast.compare_exchange_strong(old,now,std::memory_order_relaxed))return;
    auto c=Describe(static_cast<ID3D12Resource*>(d.color.resource));
    auto z=Describe(static_cast<ID3D12Resource*>(d.depth.resource));
    auto m=Describe(static_cast<ID3D12Resource*>(d.motionVectors.resource));
    auto o=Describe(static_cast<ID3D12Resource*>(d.output.resource));
    const bool direct=list&&list->GetType()==D3D12_COMMAND_LIST_TYPE_DIRECT&&d.commandList==list;
    const bool deviceOK=device&&SUCCEEDED(device->GetDeviceRemovedReason());
    const bool stateRead=d.color.state==FFX_API_RESOURCE_STATE_COMPUTE_READ&&d.depth.state==FFX_API_RESOURCE_STATE_COMPUTE_READ&&d.motionVectors.state==FFX_API_RESOURCE_STATE_COMPUTE_READ;
    char text[1024]={};
    int n=snprintf(text,sizeof(text),
      "stage=actual_fsr_before_dispatch feature_frame=%llu render=%ux%u target=%ux%u color_fmt=%u depth_fmt=%u motion_fmt=%u output_fmt=%u color_size=%ux%u depth_size=%ux%u motion_size=%ux%u output_size=%ux%u color_state=%u depth_state=%u motion_state=%u output_state=%u declared_read=%u direct_list=%u device_ok=%u fg_config_off=%u exposure_present=%u reactive_present=%u composition_present=%u reset=%u extension_chain=%u pre_exposure=%.6g motion_scale=%.6g,%.6g jitter=%.6g,%.6g native_id_verified=0 actual_states_verified=0 queue_verified=0 pre_ui_verified=0 execution=0",
      frame,d.renderSize.width,d.renderSize.height,d.upscaleSize.width,d.upscaleSize.height,
      c.format,z.format,m.format,o.format,c.width,c.height,z.width,z.height,m.width,m.height,o.width,o.height,
      unsigned(d.color.state),unsigned(d.depth.state),unsigned(d.motionVectors.state),unsigned(d.output.state),
      unsigned(stateRead),unsigned(direct),unsigned(deviceOK),unsigned(fgOff),
      unsigned(d.exposure.resource!=nullptr),unsigned(d.reactive.resource!=nullptr),unsigned(d.transparencyAndComposition.resource!=nullptr),
      unsigned(d.reset!=0),unsigned(d.header.pNext!=nullptr),double(d.preExposure),double(d.motionVectorScale.x),double(d.motionVectorScale.y),
      double(d.jitterOffset.x),double(d.jitterOffset.y));
    if(n>0&&n<static_cast<int>(sizeof(text)))try{log(text);}catch(...){}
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
