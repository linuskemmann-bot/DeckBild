#include "runway-model-budget.h"
#include <cassert>
#include <limits>
#include <iostream>
using namespace realism::runway;
int main(){
 BudgetKey k{853,533,1280,800,8,7};
 ModelBudget b{true,false,5,1,128ull*1024*1024};
 BudgetSample s{k,10,3.8,true};
 using D=BudgetDecision;
 assert(DecideBudget(b,k,11,s,false)==D::Allow);
 s.milliseconds=4.1;assert(DecideBudget(b,k,11,s,false)==D::Time);
 s.milliseconds=4;assert(DecideBudget(b,k,11,s,false)==D::Allow);
 assert(DecideBudget(b,k,19,s,false)==D::Stale);
 assert(DecideBudget(b,k,10,s,false)==D::Stale);
 auto other=k;other.variant++;assert(DecideBudget(b,other,11,s,false)==D::NoSample);
 other=k;other.targetWidth++;assert(DecideBudget(b,other,11,s,false)==D::NoSample);
 other=k;other.contextFlags++;assert(DecideBudget(b,other,11,s,false)==D::NoSample);
 other=k;other.width=1067;assert(DecideBudget(b,other,11,s,false)==D::NoSample);
 b.allowFirstProbe=true;assert(DecideBudget(b,other,11,s,false)==D::Probe);
 assert(DecideBudget(b,other,11,s,true)==D::NoSample);
 assert(DecideBudget(b,k,19,s,false)==D::Stale);
 b.maxLogicalBytes=1;assert(DecideBudget(b,k,11,s,false)==D::Memory);
 b.availableMs=std::numeric_limits<double>::quiet_NaN();assert(DecideBudget(b,k,11,s,false)==D::Invalid);
 b.enabled=false;assert(DecideBudget(b,k,11,s,false)==D::Unrestricted);
 std::cout<<"PASS bounded model budget, exact configuration, fresh timing and one explicit warm-up\n";
}
