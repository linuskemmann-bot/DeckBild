"""Extend the generated host fixture with exact output sizes (CI only).
Keep the original small reference route unchanged. No game code changes.
"""
from pathlib import Path
import re,sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected fixture anchor "+a[:100])
    s=s.replace(a,b)
# Apply the geometry substitution before introducing the default expressions.
s=re.sub(r'\bW\*2\b','TW',s)
s=re.sub(r'\bH\*2\b','TH',s)
if s.count("UINT64(pixels)*64")!=6:raise ValueError("unexpected output buffer count")
s=s.replace("UINT64(pixels)*64","UINT64(TW)*TH*16")
rep(' req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");', ''' UINT TW=W*2,TH=H*2;
 char extent[64]{};
 DWORD extentLen=GetEnvironmentVariableA("DECKBILD_TEST_TARGET_EXTENT",extent,sizeof(extent));
 const bool geometry=extentLen!=0;
 if(geometry){
   req(extentLen<sizeof(extent)&&(directBypass||sameList)&&frames==1,"invalid geometry fixture route");
   if(!strcmp(extent,"1280x800")){TW=1280;TH=800;}
   else if(!strcmp(extent,"1120x1080")){TW=1120;TH=1080;}
   else if(!strcmp(extent,"1600x900")){TW=1600;TH=900;}
   else req(false,"unknown target extent");
   RenderPlan plan{};
   req(PlanRender(W,H,plan)&&PlanOutput(plan,TW,TH),"render plan denied");
   std::cout<<"geometry_input="<<W<<"x"<<H<<" target="<<TW<<"x"<<TH<<"\\n";
 }else req(W>=4&&H>=4&&W<=128&&H<=128,"fixture bounds");''')
rep('ctx=provider->create(t.d.Get(),W,H);','ctx=provider->create(t.d.Get(),W,H,TW,TH);')
rep('e,f,flags,true,-2,2,.25f,-.5f,v);','e,f,flags,true,-2,2,.25f,-.5f,v,false,false,geometry);')
# The owner fixture's recovery option selects the extended admission contract.
# Geometry tests use one reset frame, so no change to temporal policy.
rep('const bool privateRecovery=GetEnvironmentVariableA','const bool privateRecovery=geometry||GetEnvironmentVariableA')
# Check the actual target descriptor, not just the requested dimensions.
rep('    auto rc=provider->fn.Dispatch(&ctx,&next.header);','''    req(next.upscaleSize.width==TW&&next.upscaleSize.height==TH&&target->GetDesc().Width==TW&&target->GetDesc().Height==TH,"target extent changed");
    auto rc=provider->fn.Dispatch(&ctx,&next.header);''')
# Exercise the typed production-shaped owner adapter on the isolated fixture.
rep('#include "runway-host-recorder.h"','#include "runway-host-recorder.h"\n#include "runway-owner-dispatch.h"')
rep(' HostRecorder recorder;Res recycledColor,recycledDepth;',
    ' HostRecorder recorder;OwnerDispatchSession dispatchSession;Res recycledColor,recycledDepth;')
start=s.index('    req(attempt(current,own,frame+1,native,true,privateRecovery),')
end=s.index('t.l->Dispatch((TW+7)/8,(TH+7)/8,1);',start)
s=s[:start]+'''    OwnerDispatchFrame owner{};
    owner.generation=generation;owner.nativeFrame=native;owner.flags=flags;
    owner.scaleX=-2;owner.scaleY=2;owner.jitterX=.25f;owner.jitterY=-.5f;
    owner.evidence=own;owner.enabled=true;owner.exactComputeRead=true;
    owner.corrected=directOn;owner.privateRecovery=privateRecovery;owner.extendedRender=geometry;owner.poolPrivate=poolPrivate;
    unsigned providerCalls=0;
    bool descriptorValid=false,busyBeforeDispatch=false;
    const auto result=dispatchSession.Invoke(recorder,current,t.l.Get(),owner,restored,hostDeps,
      [&](const ffxDispatchDescUpscale& desc) noexcept {
        ++providerCalls;
        descriptorValid=desc.color.resource!=current.color.resource&&desc.output.resource==current.output.resource&&
            desc.commandList==current.commandList&&desc.reset==current.reset&&
            desc.upscaleSize.width==TW&&desc.upscaleSize.height==TH&&target->GetDesc().Width==TW&&target->GetDesc().Height==TH;
        busyBeforeDispatch=recorder.Busy()&&!recorder.Retire()&&!recorder.HistoryReady(native);
        auto local=desc;
        auto code=provider->fn.Dispatch(&ctx,&local.header);
        // Owner-required post-dispatch operations precede the sealed replay.
        if(code==FFX_API_RETURN_OK)t.transition(target,D3D12_RESOURCE_STATE_UNORDERED_ACCESS,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
        return code;
      });
    req(providerCalls==1&&descriptorValid&&busyBeforeDispatch,"owner adapter did not record exactly once");
    req(result.disposition==DispatchDisposition::RecordedRestored&&!dispatchSession.Faulted(),"owner adapter restore failed");
    std::cout<<"direct_fsr_dispatch_rc="<<result.status<<"\\n";
    req(result.status==FFX_API_RETURN_OK,"owner adapter FSR dispatch failed");
    std::cout<<"owner_dispatch_transaction=1 provider_calls=1 restored=1\\n";
    if(privateRecovery)std::cout<<"private_recovery_frame="<<frame<<" native="<<native<<" game_reset="<<current.reset<<" descriptor_reset_unchanged=1\\n";
    '''+s[end:]
dst.write_text(s,encoding="utf-8")
