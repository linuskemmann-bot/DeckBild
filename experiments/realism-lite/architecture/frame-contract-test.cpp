#include "frame-contract-v1.h"
#include <iostream>
#include <limits>
using namespace deckbild::neural;
int main(){
 Frame f{};Capabilities c{};Policy p{};
 auto check=[&](Decision d,int line){if(Choose(f,c,p).decision!=d){std::cerr<<"failed "<<line<<"\n";return false;}return true;};
 #define CHECK(d) if(!check(Decision::d,__LINE__))return 1
 CHECK(Bypass);
 p.mode=Mode::Observe;p.explicitConsent=true;CHECK(Bypass);
 f.session=1;f.frame=1;f.render={640,400};f.output={1280,800};f.input=f.render;CHECK(Observe);
 p.mode=Mode::SceneModel;CHECK(Bypass);
 f.model={320,200};f.encoding=Encoding::SceneLinear709;f.stage=Stage::PreUpscaleScene;f.kind=FrameKind::Native;
 f.encodingVerified=f.ownershipVerified=f.queueVerified=f.statesVerified=f.lifetimeVerified=f.colorReadable=f.preUIVerified=f.depthVerified=f.motionVerified=true;
 c.verifiedBackend=c.authorizedModel=c.hardwareMeasured=c.linear=c.sceneModel=c.requiresDepth=c.requiresMotion=c.preUpscale=true;
 c.maxModel={640,400};c.peakBytes=64ull*1024*1024;
 p.runtimeApproved=p.externalFGOff=true;p.availableBytes=128ull*1024*1024;p.correctionBudgetMs=2;p.measuredP95Ms=1;
 CHECK(Scene);
 if(Choose(f,c,p).resetHistory)return 2;
 p.sceneCutOrResize=true;if(!Choose(f,c,p).resetHistory)return 3;p.sceneCutOrResize=false;
 f.historyReset=true;if(!Choose(f,c,p).resetHistory)return 4;f.historyReset=false;
 f.motionVerified=false;CHECK(Bypass);f.motionVerified=true;
 f.depthVerified=false;CHECK(Bypass);f.depthVerified=true;
 f.preUIVerified=false;CHECK(Bypass);f.preUIVerified=true;
 f.kind=FrameKind::Generated;CHECK(Bypass);f.kind=FrameKind::Unknown;CHECK(Bypass);f.kind=FrameKind::Native;
 f.statesVerified=false;CHECK(Bypass);f.statesVerified=true;
 f.lifetimeVerified=false;CHECK(Bypass);f.lifetimeVerified=true;
 f.encoding=Encoding::Unknown;CHECK(Bypass);f.encoding=Encoding::SceneLinear709;
 f.input=f.output;CHECK(Bypass);f.input=f.render;
 f.model={641,400};CHECK(Bypass);f.model={320,200};
 f.exposure=std::numeric_limits<float>::quiet_NaN();CHECK(Bypass);f.exposure=1;
 c.authorizedModel=false;CHECK(Bypass);c.authorizedModel=true;
 c.hardwareMeasured=false;CHECK(Bypass);c.hardwareMeasured=true;
 p.externalFGOff=false;CHECK(Bypass);p.externalFGOff=true;
 p.availableBytes=1;CHECK(Bypass);p.availableBytes=128ull*1024*1024;
 p.measuredP95Ms=3;CHECK(Bypass);p.measuredP95Ms=0;CHECK(Bypass);p.measuredP95Ms=1;
 f.stage=Stage::Presentation;f.input=f.output;c.presentation=c.colorBaseline=true;c.sdr=true;f.encoding=Encoding::SdrCode;
 CHECK(Bypass);p.mode=Mode::ColorBaseline;CHECK(Bypass);p.hudAccepted=true;CHECK(Baseline);
 if(!Choose(f,c,p).resetHistory)return 5;
 p.runtimeApproved=false;CHECK(Bypass);p.mode=Mode::Observe;CHECK(Observe);
 std::cout<<"logical_frame_contract_v1_passed=1 fail_closed=1 no_gpu_work=1\n";
}
