#pragma once
#include <cmath>
namespace realism::runway {
// Opt-in exact FSR 3.1 convention, only for independently verified
// render-resolution current-to-previous vectors and raw jittered color.
// Does NOT establish actual engine sign, units, jitter or frame identity.
struct MotionTransform {float scaleX=0,scaleY=0,jitterX=0,jitterY=0;};
inline bool ValidJitter(float x,float y) noexcept{
 return std::isfinite(x)&&std::isfinite(y)&&std::abs(x)<=1&&std::abs(y)<=1;
}
inline bool RawHistoryMotion(float sx,float sy,float cx,float cy,float px,float py,
 bool jitteredVectors,bool modelReset,MotionTransform& out) noexcept{
 if(!std::isfinite(sx)||!std::isfinite(sy)||sx==0||sy==0||
    !ValidJitter(cx,cy)||(!modelReset&&!ValidJitter(px,py)))return false;
 // FSR's UV displacement is raw*scale/renderSize minus (prev-current)
 // jitter/renderSize when its jitter-cancellation flag is on. The neural
 // history is the raw raster grid, not the unjittered FSR accumulation.
 // Returning to that grid adds prev-current. Those terms cancel for
 // jittered vectors. On model-local reset, history is not read at all.
 MotionTransform result{sx,sy,0,0};
 if(!modelReset&&!jitteredVectors){result.jitterX=px-cx;result.jitterY=py-cy;}
 out=result;return true;
}
}
