#include "runway-dispatch-transaction.h"
#include <cassert>
#include <iostream>
using namespace realism::runway;
struct Desc { unsigned color,output,reset; };
int main(){
 const Desc original{1,2,7};
 unsigned records=0,dispatches=0,restores=0,expected=0;
 bool permitRecord=false,restoreOK=false;
 int rc=0;
 auto record=[&](const Desc& src,Desc& candidate) noexcept {
   ++records;assert(src.color==1&&src.output==2&&src.reset==7);
   candidate.color=9;return permitRecord;
 };
 auto dispatch=[&](const Desc& d) noexcept {
   ++dispatches;assert(d.color==expected&&d.output==2&&d.reset==7);return rc;
 };
 auto restore=[&]() noexcept {++restores;assert(dispatches==1);return restoreOK;};
 for(bool admitted:{false,true})for(bool accepted:{false,true})for(bool restored:{false,true})for(int status:{0,17}){
   records=dispatches=restores=0;permitRecord=accepted;restoreOK=restored;rc=status;
   const bool recorded=admitted&&accepted;expected=recorded?9:1;
   auto r=InvokeHostDispatch(original,admitted,record,dispatch,restore);
   assert(records==unsigned(admitted)&&dispatches==1&&restores==unsigned(recorded));
   assert(r.status==status&&r.disposition==(recorded?(restored?DispatchDisposition::RecordedRestored:DispatchDisposition::RecordedRestoreFailed):DispatchDisposition::Bypass));
   assert(original.color==1&&original.output==2&&original.reset==7);
 }
 std::cout<<"PASS 16 host dispatch transactions: exactly one dispatch, no retry after recording, status and original descriptor preserved\n";
}
