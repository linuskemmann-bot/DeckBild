#include "conditioned-weights.h"
#include <cassert>
#include <limits>
#include <iostream>
using namespace realism::conditioning;
int main(){
 std::array<float,SourceCount> w{};
 for(size_t i=0;i<w.size();i++)w[i]=float(int(i%17)-8)*.03125f;
 assert(!Fold(w,{},false).enabled);
 assert(!Fold(w,{true,-1,0},false).enabled);
 assert(!Fold(w,{true,0,std::numeric_limits<float>::quiet_NaN()},false).enabled);
 assert(!Fold(w,{true,0,0},true).enabled);
 for(auto h:{Hints{true,1,1},Hints{true,.5f,.25f},Hints{true,0,0}}){
  auto r=Fold(w,h,false);assert(r.enabled&&r.strength==1);
  for(size_t c=0;c<16;c++){
   float ref=w[16*13+c],actual=r.coefficients[16*11+c];
   for(size_t i=0;i<11;i++){
    float f=float(i)*.125f;ref+=w[c*13+i]*f;actual+=r.coefficients[c*11+i]*f;
   }
   ref+=w[c*13+11]*h.transport+w[c*13+12]*h.softness;
   assert(std::abs(ref-actual)<1e-6);
  }
  for(size_t i=224;i<w.size();i++)assert(w[i]==r.coefficients[i-32]);
 }
 auto r=Fold(w,{true,.5f,.25f},true);assert(r.enabled&&r.strength==.5f);
 w[11]=64;w[12]=64;assert(!Fold(w,{true,1,1},true).enabled);
 w[11]=std::numeric_limits<float>::infinity();assert(!Fold(w,{true,1,1},true).enabled);
 std::cout<<"conditioning_fold_contract=passed missing_invalid_bypass=1 folded_stem=1 unchanged_tail=1 gate=1\n";
}
