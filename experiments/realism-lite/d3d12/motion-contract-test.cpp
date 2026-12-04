#include "runway-motion.h"
#include <cassert>
#include <limits>
#include <iostream>
using namespace realism::runway;
int main(){
 MotionTransform m{};
 assert(RawHistoryMotion(-2,3,.25f,-.5f,-.25f,.5f,false,false,m));
 assert(m.scaleX==-2&&m.scaleY==3&&m.jitterX==-.5f&&m.jitterY==1);
 // Known synthetic raster coordinate: p=(20,30), raw=(2,-1).
 assert(20+2*m.scaleX+m.jitterX==15.5f&&30-m.scaleY+m.jitterY==28.f);
 assert(RawHistoryMotion(-2,3,.25f,-.5f,-.25f,.5f,true,false,m));
 assert(m.jitterX==0&&m.jitterY==0);
 assert(20+2*m.scaleX==16.f&&30-m.scaleY==27.f);
 const float nan=std::numeric_limits<float>::quiet_NaN(),inf=std::numeric_limits<float>::infinity();
 assert(RawHistoryMotion(-2,3,.25f,-.5f,nan,inf,false,true,m));
 assert(m.jitterX==0&&m.jitterY==0);
 assert(!RawHistoryMotion(-2,3,.25f,-.5f,nan,inf,false,false,m));
 assert(!RawHistoryMotion(-2,3,1.01f,0,0,0,true,false,m));
 assert(!RawHistoryMotion(0,3,0,0,0,0,false,false,m));
 assert(!RawHistoryMotion(inf,3,0,0,0,0,false,false,m));
 std::cout<<"PASS raw raster motion, signed scale, SDK jitter cancellation, model-local reset and invalid-input rejection\n";
}
