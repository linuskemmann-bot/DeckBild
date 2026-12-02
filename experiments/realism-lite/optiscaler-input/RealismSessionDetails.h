// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
// Passive scalar metadata only. No GPU work, raw addresses, paths, or images.
#include "RealismInput.h"
namespace RealismSessionDetails {
inline std::atomic<unsigned long long> last{0};
inline double Finite(float v) noexcept {return std::isfinite(v)?double(v):0.0;}
template<class Dispatch,class Log>
void Inspect(const Dispatch& d,unsigned long long frame,unsigned major,unsigned minor,unsigned patch,
             unsigned contextFlags,bool postScale,bool autoExposure,bool sharpening,bool overlay,Log log) noexcept {
    if(!RealismInput::Enabled())return;
    auto now=GetTickCount64(),old=last.load(std::memory_order_relaxed);
    if(now-old<5000||!last.compare_exchange_strong(old,now,std::memory_order_relaxed))return;
    const auto c=RealismInput::Describe(static_cast<ID3D12Resource*>(d.color.resource));
    const auto z=RealismInput::Describe(static_cast<ID3D12Resource*>(d.depth.resource));
    const auto m=RealismInput::Describe(static_cast<ID3D12Resource*>(d.motionVectors.resource));
    const auto o=RealismInput::Describe(static_cast<ID3D12Resource*>(d.output.resource));
    auto shape=[](const auto& t){return unsigned(t.texture2d)|unsigned(t.shaderReadable)<<1;};
    const bool cameraFinite=std::isfinite(d.cameraNear)&&std::isfinite(d.cameraFar)&&std::isfinite(d.cameraFovAngleVertical)&&std::isfinite(d.viewSpaceToMetersFactor);
    char line[1024]{};
    const int n=snprintf(line,sizeof(line),
      "stage=fsr_context_details feature_frame=%llu provider=%u.%u.%u context_flags=%u dispatch_flags=%u camera_finite=%u camera=%.8g,%.8g,%.8g,%.8g color_shape=%u,%u,%u,%u depth_shape=%u,%u,%u,%u motion_shape=%u,%u,%u,%u output_shape=%u,%u,%u,%u output_scaling=%u custom_exposure=%u sharpening=%u overlay_possible=%u execution=0",
      frame,major,minor,patch,contextFlags,unsigned(d.flags),unsigned(cameraFinite),
      Finite(d.cameraNear),Finite(d.cameraFar),Finite(d.cameraFovAngleVertical),Finite(d.viewSpaceToMetersFactor),
      c.mips,c.arraySize,c.samples,shape(c),z.mips,z.arraySize,z.samples,shape(z),
      m.mips,m.arraySize,m.samples,shape(m),o.mips,o.arraySize,o.samples,shape(o),
      unsigned(postScale),unsigned(autoExposure),unsigned(sharpening),unsigned(overlay));
    if(n>0&&n<int(sizeof(line)))try{log(line);}catch(...){}
}
}
