#pragma once
// Pure optional policy, not authorization or a performance guarantee.
// Owner supplies a verified per-frame budget; never infer GPU headroom
// from FPS, overall GPU utilization, a different GPU or an unrelated frame.
#include "runway-render-plan.h"
#include <cmath>
#include <cstdint>
namespace realism::runway {
struct BudgetKey {
 std::uint32_t width=0,height=0,targetWidth=0,targetHeight=0,contextFlags=0,variant=0;
 bool operator==(const BudgetKey& b)const noexcept{
    return width==b.width&&height==b.height&&targetWidth==b.targetWidth&&targetHeight==b.targetHeight&&contextFlags==b.contextFlags&&variant==b.variant;
 }
};
struct ModelBudget {
 bool enabled=false,allowFirstProbe=false;
 double availableMs=0,reserveMs=0;
 std::uint64_t maxLogicalBytes=0;
};
struct BudgetSample {
 BudgetKey key{};std::uint64_t frame=0;double milliseconds=0;bool valid=false;
};
enum class BudgetDecision { Unrestricted, Allow, Probe, Invalid, Memory, NoSample, Stale, Time };
inline BudgetDecision DecideBudget(const ModelBudget& b,const BudgetKey& k,std::uint64_t frame,
 const BudgetSample& sample,bool probeUsed) noexcept {
 if(!b.enabled)return BudgetDecision::Unrestricted;
 RenderPlan plan{};
 if(!PlanRender(k.width,k.height,plan)||!PlanOutput(plan,k.targetWidth,k.targetHeight)||
 !std::isfinite(b.availableMs)||!std::isfinite(b.reserveMs)||b.availableMs<=0||
 b.availableMs>1000||b.reserveMs<0||b.reserveMs>=b.availableMs||!b.maxLogicalBytes)
     return BudgetDecision::Invalid;
 // Logical payload only: not committed allocation size, residency or available VRAM.
 if(plan.scratchBytes+plan.historyBytes>b.maxLogicalBytes)return BudgetDecision::Memory;
 if(!sample.valid||!(sample.key==k)||!std::isfinite(sample.milliseconds)||sample.milliseconds<=0){
    return b.allowFirstProbe&&!probeUsed?BudgetDecision::Probe:BudgetDecision::NoSample;
 }
 // Only a prior completed, nearby frame of this exact configuration.
 if(sample.frame>=frame||frame-sample.frame>8)return BudgetDecision::Stale;
 return sample.milliseconds<=b.availableMs-b.reserveMs?BudgetDecision::Allow:BudgetDecision::Time;
}
inline bool Permitted(BudgetDecision d)noexcept{
 return d==BudgetDecision::Unrestricted||d==BudgetDecision::Allow||d==BudgetDecision::Probe;
}
}
