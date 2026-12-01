#include "fg-admission.h"
#include <iostream>
#include <stdexcept>
using namespace realism;
void require(bool v){if(!v)throw std::runtime_error("FG admission invariant");}
int main(){
 FGAdmission gate;
 FGFrameEvidence e{FGProvider::XeFG,FrameKind::Native,1,0,10,20,30,true,true,true,true,true,true,true,true};
 require(!gate.Admit(e));
 require(!gate.Begin(1,FGProvider::External,10,30,true));
 require(!gate.Begin(1,FGProvider::XeFG,10,30,false));
 require(gate.Begin(1,FGProvider::XeFG,10,30,true));
 auto q=e;q.kind=FrameKind::Generated;require(!gate.Admit(q));
 q=e;q.kind=FrameKind::Unknown;require(!gate.Admit(q));
 q=e;q.resource=0;require(!gate.Admit(q));
 q=e;q.context=11;require(!gate.Admit(q));
 q=e;q.queue=31;require(!gate.Admit(q));
 q=e;q.epoch=2;require(!gate.Admit(q));
 q=e;q.provider=FGProvider::FSRFG;require(!gate.Admit(q));
 bool FGFrameEvidence::* flags[]={&FGFrameEvidence::beforeInterpolation,&FGFrameEvidence::identityVerified,
   &FGFrameEvidence::resourceVerified,&FGFrameEvidence::orderVerified,&FGFrameEvidence::lifetimeVerified,
   &FGFrameEvidence::hudSeparated,&FGFrameEvidence::encodingVerified,&FGFrameEvidence::coherentFGInputs};
 for(auto flag:flags){q=e;q.*flag=false;require(!gate.Admit(q));}
 require(gate.Admit(e));require(!gate.Admit(e)); // frame zero legal once
 require(gate.IsCurrent(e));
 q=e;q.resource++;require(!gate.IsCurrent(q));
 q=e;q.hudSeparated=false;require(!gate.IsCurrent(q));
 e.frame=3;require(gate.Admit(e));
 q=e;q.frame=2;require(!gate.Admit(q));
 q=e;q.resource=21;require(!gate.Admit(q));
 auto old=e;
 e.frame=4;e.resource=21;require(gate.Admit(e));
 require(!gate.IsCurrent(old)&&gate.IsCurrent(e));
 gate.Stop();require(!gate.IsCurrent(e));e.frame=5;require(!gate.Admit(e));
 require(!gate.Begin(1,FGProvider::XeFG,10,30,true));
 require(!gate.Begin(2,FGProvider::FSRFG,11,31,false));
 require(gate.Begin(2,FGProvider::FSRFG,11,31,true));
 require(!gate.Admit(e));
 e.provider=FGProvider::FSRFG;e.epoch=2;e.context=11;e.queue=31;e.frame=0;
 require(gate.Admit(e));require(!gate.Admit(e));
 e.frame=UINT64_MAX;require(gate.Admit(e));e.frame=0;require(!gate.Admit(e));
 gate.Stop();require(gate.Begin(3,FGProvider::XeFG,10,30,true));
 std::cout<<"fg_admission_invariants=passed synthetic_evidence_only=1\n";
}
