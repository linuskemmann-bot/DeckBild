#pragma once
#include <cmath>
#include <algorithm>
namespace realism::runway {
// FSR 3.1.6 canonicalizes camera planes by magnitude/order and uses unit
// scale when viewSpaceToMetersFactor is unset (zero). The owner must still
// independently prove projection semantics; this is descriptor normalization,
// not evidence of physical camera units or actual resource contents.
inline bool NormalizePlanes(float first,float second,float factor,bool infinite,float& nearM,float& farM) noexcept {
 if(!std::isfinite(first)||!std::isfinite(second)||first<=0||second<=0||first==second||
    !std::isfinite(factor)||factor<0)return false;
 const float scale=factor==0?1.f:factor;
 const float n=(std::min)(first,second)*scale;
 const float f=infinite?0.f:(std::max)(first,second)*scale;
 if(!std::isfinite(n)||n<=0||(!infinite&&(!std::isfinite(f)||f<=n)))return false;
 nearM=n;farM=f;return true;
}
}
