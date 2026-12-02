#pragma once
// Research-only geometry and private temporal-history policy. No D3D calls.
// Limit raw render area to the previous 1280x800 budget, not the aspect ratio.
// Incomplete 2x2 pool tiles retain full-size RGB/validity; the CNN samples
// the complete low-resolution tiles. Odd-size GPU qualification is separate.
#include <cstdint>
namespace realism::runway {
struct RenderPlan {
 std::uint32_t width=0,height=0,pixels=0,lowPixels=0,featureElements=0;
 std::uint64_t scratchBytes=0,historyBytes=0;
};
inline bool PlanRender(std::uint32_t w,std::uint32_t h,RenderPlan& out) noexcept {
 constexpr std::uint64_t maxPixels=1280ull*800;
 const std::uint64_t pixels=std::uint64_t(w)*h,low=std::uint64_t(w/2)*(h/2);
 if(w<4||h<4||w>1600||h>1080||pixels>maxPixels||!low||
    (low*16+127)/128>65535||(pixels*3+127)/128>65535)return false;
 RenderPlan plan{w,h,std::uint32_t(pixels),std::uint32_t(low),std::uint32_t(low*16),
   (low*11+pixels*4)*4+low*16*2*4+pixels*3*4+pixels*16,
   pixels*20*2};
 out=plan;return true;
}
inline bool PlanOutput(const RenderPlan& p,std::uint32_t w,std::uint32_t h) noexcept {
 return p.pixels&&w>=p.width&&h>=p.height&&w<=1600&&h<=1080;
}
enum class HistoryAction { Deny, Continue, Restart };
inline HistoryAction PrivateHistory(bool havePrevious,bool compatible,std::uint64_t previous,
                                    std::uint64_t current,bool gameReset,bool recoveryAllowed) noexcept {
 if(havePrevious&&current<=previous)return HistoryAction::Deny;
 if(gameReset)return HistoryAction::Restart;
 if(havePrevious&&compatible&&previous!=UINT64_MAX&&current==previous+1)return HistoryAction::Continue;
 return recoveryAllowed?HistoryAction::Restart:HistoryAction::Deny;
}
}
