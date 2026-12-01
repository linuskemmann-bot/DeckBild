#include "session-guard-v1.h"
#include <cassert>
#include <limits>
using namespace deckbild::neural;
int main() {
    SessionGuard g;
    Frame f{}; f.session=1; f.frame=1;
    f.render=f.output=f.input=f.model={1280,800};
    f.encoding=Encoding::SdrCode; f.stage=Stage::Presentation; f.kind=FrameKind::Native;
    f.encodingVerified=f.ownershipVerified=f.queueVerified=f.statesVerified=f.lifetimeVerified=f.colorReadable=true;
    Capabilities c{}; c.verifiedBackend=c.authorizedModel=c.hardwareMeasured=c.sdr=c.colorBaseline=c.presentation=true;
    c.maxModel={1280,800}; c.peakBytes=1024;
    Policy p{}; p.mode=Mode::ColorBaseline;
    p.explicitConsent=p.runtimeApproved=p.hudAccepted=p.externalFGOff=true;
    p.availableBytes=2048; p.correctionBudgetMs=4; p.measuredP95Ms=2;
    assert(Choose(f,c,p).decision==Decision::Baseline);
    assert(!g.Admit(f,c,p)); assert(g.Begin(1)); assert(!g.Begin(1)); assert(!g.Begin(2));
    for(uint64_t i=1;i<=119;i++)g.Presented(1,i,true);
    assert(!g.Admit(f,c,p)); ++f.frame;
    g.Presented(1,120,false);
    for(uint64_t i=121;i<=239;i++)g.Presented(1,i,true);
    assert(!g.Admit(f,c,p)); ++f.frame;
    g.Presented(2,240,true); g.Presented(1,239,true); assert(!g.Admit(f,c,p)); ++f.frame;
    g.Presented(1,240,true);
    f.kind=FrameKind::Generated; assert(!g.Admit(f,c,p)); ++f.frame;
    f.kind=FrameKind::Native;
    p.externalFGOff=false; assert(!g.Admit(f,c,p)); ++f.frame; p.externalFGOff=true;
    auto t=g.Admit(f,c,p); assert(t && g.InFlight()); ++f.frame;
    assert(!g.Admit(f,c,p)); assert(!g.Begin(2));
    assert(!g.Report({2,t.frame},Completion::Completed,2));
    assert(!g.Report(t,Completion::Pending,2)); assert(g.InFlight());
    assert(g.Report(t,Completion::Completed,5)); assert(!g.InFlight());
    assert(!g.Report(t,Completion::Completed,2));
    assert(!g.Admit(f,c,p)); ++f.frame;
    auto u=g.Admit(f,c,p); assert(u); assert(g.Report(u,Completion::Completed,5));
    assert(!g.Admit(f,c,p)); ++f.frame;
    u=g.Admit(f,c,p); assert(u); assert(g.Report(u,Completion::Completed,5));
    assert(g.Stopped()); ++f.frame; assert(!g.Admit(f,c,p));
    assert(g.Begin(2)); f.session=2; f.frame=1;
    for(uint64_t i=1;i<=120;i++)g.Presented(2,i,true);
    t=g.Admit(f,c,p); assert(t); g.Stop(); assert(!g.Begin(3));
    assert(g.Report(t,Completion::Completed,2)); assert(g.Begin(3));
    f.session=3; f.frame=1;
    for(uint64_t i=1;i<=120;i++)g.Presented(3,i,true);
    t=g.Admit(f,c,p); assert(t);
    assert(g.Report(t,Completion::Completed,std::numeric_limits<double>::quiet_NaN()));
    assert(g.Stopped()); assert(g.Begin(4));
    f.session=4; f.frame=1;
    for(uint64_t i=1;i<=120;i++)g.Presented(4,i,true);
    t=g.Admit(f,c,p); assert(t);
    assert(!g.Report(t,Completion::DeviceLost,0)); assert(g.Stopped() && g.InFlight());
    assert(!g.Report(t,Completion::Completed,2)); assert(g.InFlight());
    assert(!g.Begin(5));
}
