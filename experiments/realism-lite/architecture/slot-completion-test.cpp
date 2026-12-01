#include "slot-completion-v1.h"
#include <cassert>
using namespace deckbild::neural;
struct Receipt {const void* slot=nullptr;uint64_t submitted=0,retired=0,timing=0;double gpuMs=0;bool pending=false,signaled=false,retained=false,faulted=false,deviceLost=false;};
struct Fixture {
 SessionGuard g;SlotCompletion bridge;Frame f{};Capabilities c{};Policy p{};int slot=0;
 Fixture(){
   assert(g.Begin(1));for(uint64_t i=1;i<=120;i++)g.Presented(1,i,true);
   f.session=1;f.frame=1;f.render=f.output=f.input=f.model={1280,800};
   f.encoding=Encoding::SdrCode;f.stage=Stage::Presentation;f.kind=FrameKind::Native;
   f.encodingVerified=f.ownershipVerified=f.queueVerified=f.statesVerified=f.lifetimeVerified=f.colorReadable=true;
   c.verifiedBackend=c.authorizedModel=c.hardwareMeasured=c.sdr=c.colorBaseline=c.presentation=true;
   c.maxModel=f.model;c.peakBytes=1024;
   p.mode=Mode::ColorBaseline;p.explicitConsent=p.runtimeApproved=p.hudAccepted=p.externalFGOff=true;
   p.availableBytes=2048;p.correctionBudgetMs=4;p.measuredP95Ms=2;
 }
 Receipt Idle(){return {&slot,0,0,0,0,false,false,false,false,false};}
 Receipt Pending(){return {&slot,1,0,0,0,true,true,true,false,false};}
 Receipt Done(){return {&slot,1,1,1,2,false,true,false,false,false};}
 Ticket Admit(){return g.Admit(f,c,p);}
};
int main(){
 {Fixture x;auto t=x.Admit();assert(t);assert(x.bridge.Bind(x.g,t,x.Idle(),x.Pending()));
  assert(!x.bridge.Poll(x.g,x.Pending()));auto wrong=x.Done();int other=0;wrong.slot=&other;assert(!x.bridge.Poll(x.g,wrong));
  auto retained=x.Done();retained.retained=true;assert(!x.bridge.Poll(x.g,retained));
  auto old=x.Done();old.submitted=0;assert(!x.bridge.Poll(x.g,old));assert(x.g.InFlight());
  assert(x.bridge.Poll(x.g,x.Done()));assert(!x.g.InFlight()&&!x.g.Stopped());assert(!x.bridge.Poll(x.g,x.Done()));}
 {Fixture x;auto t=x.Admit();assert(x.bridge.Bind(x.g,t,x.Idle(),x.Pending()));auto r=x.Done();r.timing=0;
  assert(x.bridge.Poll(x.g,r));assert(x.g.Stopped()&&!x.g.InFlight());}
 {Fixture x;auto t=x.Admit();auto pending=x.Pending();pending.signaled=false;pending.faulted=true;
  assert(x.bridge.Bind(x.g,t,x.Idle(),pending));assert(x.g.Stopped()&&x.g.InFlight());
  assert(!x.bridge.Poll(x.g,pending));assert(x.bridge.Poll(x.g,x.Done()));assert(!x.g.InFlight());}
 {Fixture x;auto t=x.Admit();assert(x.bridge.Bind(x.g,t,x.Idle(),x.Pending()));auto r=x.Done();r.deviceLost=true;
  assert(!x.bridge.Poll(x.g,r));assert(x.g.Stopped()&&x.g.InFlight());assert(!x.g.Begin(2));}
 {Fixture x;auto t=x.Admit();assert(x.bridge.Bind(x.g,t,x.Idle(),x.Pending()));auto r=x.Done();r.submitted=2;r.retired=2;r.timing=2;
  assert(!x.bridge.Poll(x.g,r));assert(x.g.Stopped()&&x.g.InFlight());}
 {Fixture x;auto t=x.Admit();auto r=x.Pending();r.submitted=2;assert(!x.bridge.Bind(x.g,t,x.Idle(),r));assert(x.g.Stopped()&&x.g.InFlight());}
}
