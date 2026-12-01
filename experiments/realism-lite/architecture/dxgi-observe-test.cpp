#include "dxgi-observe-v1.h"
#include "session-guard-v1.h"
#include <cassert>
using namespace deckbild::neural;
int main(){
    DxgiPresentationEvidence e{1,1,1280,800,true,true,true};
    assert(AcceptDxgiObservation(e));
    const auto f=ObserveDxgi(e);
    assert(f.output.width==1280&&f.output.height==800&&f.input.width==1280);
    assert(!f.render.Valid()&&!f.model.Valid()&&f.stage==Stage::Presentation);
    assert(f.kind==FrameKind::Unknown&&f.encoding==Encoding::Unknown);
    assert(!f.queueVerified&&!f.ownershipVerified&&!f.statesVerified&&!f.lifetimeVerified&&!f.colorReadable&&!f.preUIVerified);
    for(int i=0;i<3;i++){auto bad=e;if(i==0)bad.directQueue=false;if(i==1)bad.sameDevice=false;if(i==2)bad.texture2D=false;assert(!AcceptDxgiObservation(bad));}
    auto bad=e;bad.width=UINT64_MAX;assert(!AcceptDxgiObservation(bad));
    bad=e;bad.frame=0;assert(!AcceptDxgiObservation(bad));
    bad=e;bad.height=0;assert(!AcceptDxgiObservation(bad));
    Policy p{};p.mode=Mode::Observe;assert(Choose(f,{},p).decision==Decision::Bypass);
    p.explicitConsent=true;assert(Choose(f,{},p).decision==Decision::Observe);
    auto partial=f;partial.render.width=1;assert(Choose(partial,{},p).decision==Decision::Bypass);
    auto mismatch=f;mismatch.input.height=1;assert(Choose(mismatch,{},p).decision==Decision::Bypass);
    auto scene=f;scene.stage=Stage::PreUpscaleScene;assert(Choose(scene,{},p).decision==Decision::Bypass);
    Capabilities c{};c.verifiedBackend=c.authorizedModel=c.hardwareMeasured=c.sdr=c.colorBaseline=c.presentation=true;
    c.maxModel={1280,800};c.peakBytes=1024;
    p.runtimeApproved=p.hudAccepted=p.externalFGOff=true;p.availableBytes=2048;p.correctionBudgetMs=4;p.measuredP95Ms=2;
    SessionGuard g;assert(g.Begin(1));for(uint64_t i=1;i<=120;i++)g.Presented(1,i,true);
    p.mode=Mode::ColorBaseline;assert(Choose(f,c,p).decision==Decision::Bypass);assert(!g.Admit(f,c,p));
    p.mode=Mode::SceneModel;assert(Choose(f,c,p).decision==Decision::Bypass);
    assert(!g.InFlight());
}
