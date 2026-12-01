// Explicit full-range BT.2020 PQ -> linear Rec.709 model bridge.
// Outside the model gamut: reject, never clip. Absolute scale: 80 nits = 1.
#include "pq-common.hlsli"
#include "hdr-common.hlsli"
bool pqPrepare(float3 src,out float3 code){
 code=0;
 if(!pqValid(src))return false;
 float3 n=pqDecode(src)/80.0;
 float3 rgb=mul(float3x3(1.660491,-.587641,-.072850,
                         -.124550,1.132900,-.008349,
                         -.018151,-.100579,1.118730),n);
 if(any(rgb<-.00001))return false;
 return prepare(max(rgb,0),1,code);
}
