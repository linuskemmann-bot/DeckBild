#include "runway-projection.h"
#include <cassert>
#include <limits>
#include <iostream>
using realism::runway::NormalizePlanes;
int main(){
 float n=-1,f=-1;
 for(float scale:{0.f,1.f,2.f}){
    float a=0,b=0,c=0,d=0;
    assert(NormalizePlanes(.1f,100.f,scale,false,a,b));
    assert(NormalizePlanes(100.f,.1f,scale,false,c,d));
    assert(a==c&&b==d&&a==.1f*(scale==0?1.f:scale)&&b==100.f*(scale==0?1.f:scale));
    assert(NormalizePlanes(100.f,.1f,scale,true,c,d)&&c==a&&d==0);
 }
 const float inf=std::numeric_limits<float>::infinity(),nan=std::numeric_limits<float>::quiet_NaN(),max=std::numeric_limits<float>::max();
 for(float x:{0.f,-1.f,inf,nan}){assert(!NormalizePlanes(x,100.f,1.f,false,n,f));assert(n==-1&&f==-1);}
 assert(!NormalizePlanes(.1f,.1f,1.f,false,n,f));
 for(float x:{-1.f,inf,nan})assert(!NormalizePlanes(.1f,100.f,x,false,n,f));
 assert(!NormalizePlanes(.1f,max,2.f,false,n,f));
 assert(NormalizePlanes(max,.1f,2.f,true,n,f)&&n==.2f&&f==0);
 std::cout<<"PASS plane ordering, SDK zero-unit default, infinite geometry and fail-closed invalid inputs\n";
}
