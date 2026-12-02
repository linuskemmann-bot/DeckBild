#pragma once
// Research-only host-side fold. Caller must independently establish matching
// renderer/quality semantics and model provenance; a bool is not evidence.
#include <array>
#include <cmath>
#include <algorithm>
#include <cstddef>
namespace realism::conditioning {
constexpr std::size_t SourceCount=1139,RuntimeCount=1107;
struct Hints { bool verified=false; float transport=0,softness=0; };
struct Folded { std::array<float,RuntimeCount> coefficients{}; float strength=0; bool enabled=false; };
inline Folded Fold(const std::array<float,SourceCount>& source,Hints h,bool gated){
 Folded result{};
 if(!h.verified||!std::isfinite(h.transport)||!std::isfinite(h.softness)||
    h.transport<0||h.transport>1||h.softness<0||h.softness>1)return result;
 for(float x:source)if(!std::isfinite(x)||std::abs(x)>64)return result;
 const float strength=gated?std::max(h.transport,h.softness):1.f;
 if(strength==0)return result;
 // Weight ABI: output-major 13-channel stem, then 16 biases, then
 // all remaining depthwise, pointwise and head coefficients unchanged.
 for(std::size_t c=0;c<16;c++){
    for(std::size_t i=0;i<11;i++)result.coefficients[c*11+i]=source[c*13+i];
    const float b=source[16*13+c]+source[c*13+11]*h.transport+source[c*13+12]*h.softness;
    if(!std::isfinite(b)||std::abs(b)>64)return {};
    result.coefficients[16*11+c]=b;
 }
 for(std::size_t i=16*14;i<SourceCount;i++)result.coefficients[i-32]=source[i];
 result.strength=strength;result.enabled=true;return result;
}
}
