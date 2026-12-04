"""Exercise the actual production dispatch entry in an owned GPU fixture.

Not a game hook. No real-game authorization or production activation.
The owner fixture already proves its own list, bindings and dependencies.
Compare the same exact 24 reference frames through the production wrapper.
"""
import sys
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected fixture anchor "+a[:80])
    s=s.replace(a,b)
rep('#include "runway-host-recorder.h"','#include "runway-host-recorder.h"\n#include "../optiscaler-input/RealismGameDispatch.h"')
rep(' HostRecorder recorder;Res recycledColor,recycledDepth;',
    ' HostRecorder recorder;OwnerDispatchSession alphaSession;Res recycledColor,recycledDepth;')
start=s.index('    req(attempt(current,own,frame+1,native,true,privateRecovery),"host recorder denied valid frame");')
end=s.index('    HRESULT hr=t.l->Close();',start)
if s.count('    req(attempt(current,own,frame+1,native,true,privateRecovery),"host recorder denied valid frame");')!=1:
    raise ValueError("alpha boundary")
s=s[:start]+'''    // Negative format/semantic controls must not reserve or modify a list.
    auto invalid=current;invalid.flags=FFX_UPSCALE_FLAG_NON_LINEAR_COLOR_PQ;
    req(!attempt(invalid,own,generation,native,true,privateRecovery),"PQ admitted to linear model");
    invalid=current;invalid.flags=FFX_UPSCALE_FLAG_NON_LINEAR_COLOR_SRGB;
    req(!attempt(invalid,own,generation,native,true,privateRecovery),"sRGB admitted to linear model");
    invalid=current;invalid.flags=FFX_UPSCALE_FLAG_DRAW_DEBUG_VIEW;
    req(!attempt(invalid,own,generation,native,true,privateRecovery),"debug output admitted");
    invalid=current;invalid.motionVectors.description.mipCount=2;
    req(!attempt(invalid,own,generation,native,true,privateRecovery),"stale mip descriptor admitted");
    invalid=current;invalid.output.description.mipCount=2;
    req(!attempt(invalid,own,generation,native,true,privateRecovery),"stale output descriptor admitted");
    req(!recorder.TryRecordHistoryLateRestorable(current,t.l.Get(),generation,native,own,
       flags|FFX_UPSCALE_ENABLE_NON_LINEAR_COLORSPACE,-2,2,.25f,-.5f,restored,hostDeps,true,false,directOn,next),
       "nonlinear context admitted");
    req(!recorder.Busy()&&next.color.resource==current.color.resource,"denied descriptor changed recorder");
    if(frame&&!reset&&!privateRecovery)req(!recorder.TryRecordHistoryLateRestorable(current,t.l.Get(),generation,native,own,
       flags|FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE,-2,2,.25f,-.5f,restored,hostDeps,true,false,directOn,next),
       "incompatible prior color semantics admitted");
    std::cout<<"alpha_admission_frame="<<frame<<" rejected_perceptual=1 stale_descriptors_denied=1 untouched=1\\n";
    // OptiScaler can send cameraFar as the physical near plane in reversed Z.
    // Alternate descriptor order, and use the SDK default zero unit factor.
    // Both changes must preserve the baseline's actual FSR output.
    if(frame%2){const auto tmp=current.cameraNear;current.cameraNear=current.cameraFar;current.cameraFar=tmp;}
    current.viewSpaceToMetersFactor=0.f;
    OwnerDispatchFrame alpha{};
    alpha.generation=generation;alpha.nativeFrame=native;alpha.flags=flags;
    char sdkOpt[8]{};
    const bool sdkMotion=GetEnvironmentVariableA("DECKBILD_TEST_SDK_MOTION",sdkOpt,8)==1&&sdkOpt[0]=='1';
    alpha.scaleX=-2;alpha.scaleY=2;alpha.jitterX=.25f;alpha.jitterY=-.5f;
    if(sdkMotion){
       alpha.scaleX=current.motionVectorScale.x;alpha.scaleY=current.motionVectorScale.y;
       alpha.jitterX=0;alpha.jitterY=0;alpha.sdkRawMotion=true;
       MotionTransform transform{};
       req(RawHistoryMotion(alpha.scaleX,alpha.scaleY,0,0,0,0,false,false,transform)&&
           transform.scaleX==-2&&transform.scaleY==2&&transform.jitterX==0&&transform.jitterY==0,
           "SDK raw history motion fixture");
       std::cout<<"alpha_sdk_motion_frame="<<frame<<" raw_history=1 explicit_owner=1\\n";
    }
    alpha.evidence=own;alpha.enabled=true;alpha.exactComputeRead=true;
    alpha.corrected=directOn;alpha.privateRecovery=privateRecovery;
    alpha.extendedRender=privateRecovery;alpha.poolPrivate=privateRecovery&&poolPrivate;
    // Without an owner, or without a verified final binding boundary,
    // the exact descriptor pointer and the original API result must survive.
    unsigned fallbackCalls=0;bool fallbackOriginal=true;
    auto fallback=[&](ffxContext* c,const ffxDispatchDescHeader* h){
       ++fallbackCalls;fallbackOriginal &= c==&ctx&&h==&current.header;
       return static_cast<ffxReturnCode_t>(123);
    };
    req(RealismGameDispatch::Invoke(&ctx,current,t.l.Get(),nullptr,fallback)==static_cast<ffxReturnCode_t>(123),
        "null owner altered provider status");
    RealismGameDispatch::OwnerCall denied{recorder,alphaSession,alpha,restored,hostDeps,false,true};
    req(RealismGameDispatch::Invoke(&ctx,current,t.l.Get(),&denied,fallback)==static_cast<ffxReturnCode_t>(123),
        "denied owner altered provider status");
    req(fallbackCalls==2&&fallbackOriginal&&!recorder.Busy(),"denied path changed recorder");
    // All admission evidence is genuine ONLY for this fixture's owned list.
    RealismGameDispatch::OwnerCall owner{recorder,alphaSession,alpha,restored,hostDeps,true,true};
    unsigned providerCalls=0;bool changed=false;
    const auto rc=RealismGameDispatch::Invoke(&ctx,current,t.l.Get(),&owner,
       [&](ffxContext* c,const ffxDispatchDescHeader* h) noexcept {
           ++providerCalls;
           const auto* desc=reinterpret_cast<const ffxDispatchDescUpscale*>(h);
           changed=c==&ctx&&h!=&current.header&&desc->color.resource!=current.color.resource&&
             desc->output.resource==current.output.resource&&desc->commandList==current.commandList&&desc->reset==current.reset&&
             desc->cameraNear==current.cameraNear&&desc->cameraFar==current.cameraFar&&
             desc->viewSpaceToMetersFactor==current.viewSpaceToMetersFactor;
           return provider->fn.Dispatch(c,h);
       });
    std::cout<<"direct_fsr_dispatch_rc="<<rc<<"\\n";
    req(rc==FFX_API_RETURN_OK&&providerCalls==1&&changed&&!alphaSession.Faulted(),
        "alpha wrapper failed actual FSR dispatch");
    req(recorder.Busy()&&!recorder.Retire()&&!recorder.HistoryReady(native),"history promoted before submit");
    req(!attempt(current,own,frame+2,frame+1,true),"busy recorder reused");
    // Invoke already replayed the sealed original bindings. No manual second
    // restore here: the actual consumer GPU dispatch validates that replay.
    t.transition(target,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
    t.l->Dispatch((W*2+7)/8,(H*2+7)/8,1);
    t.transition(dst,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_COPY_SOURCE);t.l->CopyResource(rb.Get(),dst.Get());
    std::cout<<"alpha_entry_frame="<<frame<<" null_owner_original=1 denied_owner_original=1 exactly_one_provider=1 corrected_descriptor=1 restored=1\\n";
'''+s[end:]
if s.count("RealismGameDispatch::Invoke(")!=3:raise ValueError("dispatch seam count")
dst.write_text(s,encoding="utf-8")
