#pragma once
// Shared scene contract: no renderer or upscaler identifier is needed.
// Host attests each property using actual frame/resource evidence.
#include <cmath>
namespace realism {
enum class Encoding { Unknown, SdrCode, SceneLinear709PreExposed };
struct InputContract {
    Encoding encoding=Encoding::Unknown;
    bool enabled=false, nativeFrame=false, preUI=false, binaryMask=false, resourcesReadable=false;
    float exposure=1, strength=0;
    bool orderVerified=false, encodingVerified=false, resourceStatesVerified=false,
         lifetimeVerified=false, adapterVerified=false, geometryAligned=false;
};
inline bool Eligible(const InputContract& c){
    return c.enabled&&c.nativeFrame&&c.preUI&&c.binaryMask&&c.resourcesReadable&&
      c.orderVerified&&c.encodingVerified&&c.resourceStatesVerified&&
      c.lifetimeVerified&&c.adapterVerified&&c.geometryAligned&&
      (c.encoding==Encoding::SdrCode||(c.encoding==Encoding::SceneLinear709PreExposed&&
        std::isfinite(c.exposure)&&c.exposure>=1.f/1024&&c.exposure<=1024))&&
      std::isfinite(c.strength)&&c.strength>0&&c.strength<=1;
}
}
