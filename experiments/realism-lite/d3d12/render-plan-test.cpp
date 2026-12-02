#include "runway-render-plan.h"
#include <cassert>
#include <iostream>
using namespace realism::runway;
int main(){
 RenderPlan p{};
 for(auto q:{RenderPlan{853,533},RenderPlan{747,720},RenderPlan{1067,600},RenderPlan{1120,900},RenderPlan{1280,800},RenderPlan{1600,640}}){
    assert(PlanRender(q.width,q.height,p));
    assert(p.pixels==q.width*q.height&&p.lowPixels==(q.width/2)*(q.height/2));
    assert(p.scratchBytes+p.historyBytes<=1280ull*800*127);
 }
 assert(PlanRender(853,533,p)&&PlanOutput(p,1280,800));
 assert(PlanRender(747,720,p)&&PlanOutput(p,1120,1080));
 assert(PlanRender(1067,600,p)&&PlanOutput(p,1600,900));
 assert(!PlanOutput(p,1601,900)&&!PlanOutput(p,900,900));
 auto before=p;
 for(auto q:{RenderPlan{0,800},RenderPlan{3,4},RenderPlan{1600,900},RenderPlan{1120,1080},RenderPlan{1601,4},RenderPlan{4,1081},RenderPlan{UINT32_MAX,UINT32_MAX}}){
    assert(!PlanRender(q.width,q.height,p));
    assert(p.width==before.width&&p.height==before.height&&p.pixels==before.pixels);
 }
 using H=HistoryAction;
 assert(PrivateHistory(false,false,0,0,false,false)==H::Deny);
 assert(PrivateHistory(false,false,0,0,false,true)==H::Restart);
 assert(PrivateHistory(false,false,0,0,true,false)==H::Restart);
 assert(PrivateHistory(true,true,6,7,false,true)==H::Continue);
 assert(PrivateHistory(true,true,6,9,false,false)==H::Deny);
 assert(PrivateHistory(true,true,6,9,false,true)==H::Restart);
 assert(PrivateHistory(true,false,6,7,false,true)==H::Restart);
 assert(PrivateHistory(true,true,6,7,true,true)==H::Restart);
 assert(PrivateHistory(true,true,6,6,true,true)==H::Deny);
 assert(PrivateHistory(true,true,6,5,false,true)==H::Deny);
 assert(PrivateHistory(true,true,UINT64_MAX,0,false,true)==H::Deny);
 std::cout<<"PASS bounded render plans and independent temporal restart decisions\n";
}
