"""Six changing actual input extents in one real FSR context; fixed target.
Separate disposable fixture. No game files or hooks.
"""
from pathlib import Path
import re,sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected geometry anchor "+a[:100])
    s=s.replace(a,b)
# Modify the copied fixture provider only. Keep the pinned original header intact.
provider=src.with_name("runway-fsr-provider.h").read_text(encoding="utf-8")
# The original fixture source is pinned separately from current headers.
# Use its exact provider implementation from the workflow's copied baseline.
if provider.count("u.maxRenderSize={w,h};")!=1:raise ValueError("provider context shape")
provider=provider.replace("u.maxRenderSize={w,h};","u.flags|=FFX_UPSCALE_ENABLE_DYNAMIC_RESOLUTION;u.maxRenderSize={w,h};")
dst.with_name("dynamic-provider.h").write_text(provider,encoding="utf-8")
rep('#include "runway-fsr-provider.h"','#include "dynamic-provider.h"')
s=re.sub(r'\bW\*2\b','TW',s);s=re.sub(r'\bH\*2\b','TH',s)
s=s.replace("UINT64(pixels)*64","UINT64(TW)*TH*16")
rep('const UINT pixels=W*H,Ch=11,N=16,B=2,F=2,lp=(W/F)*(H/F),size=lp*N,count=1107;',
    'const UINT TW=W*2,TH=H*2,Ch=11,N=16,B=2,F=2,count=1107;')
rep(' for(UINT frame=0;frame<frames;frame++){',''' req(frames==6&&(sameList||directBypass)&&W==96&&H==64,"dynamic sequence route");
 const UINT widths[]={96,80,80,96,96,80},heights[]={64,64,56,64,64,64};
 for(UINT frame=0;frame<frames;frame++){
 W=widths[frame];H=heights[frame];
 const UINT pixels=W*H,lp=(W/F)*(H/F),size=lp*N;
 const bool changedExtent=frame&&(W!=widths[frame-1]||H!=heights[frame-1]);
 std::cout<<"dynamic_frame="<<frame<<" render="<<W<<"x"<<H<<" target="<<TW<<"x"<<TH<<" changed="<<changedExtent<<"\\n";''')
rep('const bool gpuHistory=frames>1&&frame>0;','const bool gpuHistory=frames>1&&frame>0&&!changedExtent;')
rep('if(!recycled){auto desc=fresh->GetDesc();','if(!recycled||recycled->GetDesc().Width!=fresh->GetDesc().Width||recycled->GetDesc().Height!=fresh->GetDesc().Height){auto desc=fresh->GetDesc();')
rep('const bool privateRecovery=GetEnvironmentVariableA("DECKBILD_TEST_PRIVATE_RECOVERY",recoveryOpt,8)==1&&recoveryOpt[0]==\'1\';','const bool privateRecovery=true;')
rep('const UINT64 native=privateRecovery?UINT64(frame)*2:UINT64(frame);','const UINT64 native=UINT64(frame);')
rep('const bool poolPrivate=privateRecovery&&GetEnvironmentVariableA("DECKBILD_TEST_PRIVATE_POOL",poolOpt,8)==1&&poolOpt[0]==\'1\';','const bool poolPrivate=false;')
# This is a separate geometry test; budget intentionally disabled because a
# prior geometry's cost is not a valid predictor. Model still collects timing.
rep('alpha.budget={true,true,1000.0,0.0,256ull*1024*1024};','alpha.budget={};')
rep('req(alphaOwner.LastBudgetDecision()==(frame==0?BudgetDecision::Probe:BudgetDecision::Allow),"unexpected budget policy");','req(alphaOwner.LastBudgetDecision()==BudgetDecision::Unrestricted,"unexpected geometry budget policy");')
rep('    // OptiScaler can send cameraFar as the physical near plane in reversed Z.','''    if(changedExtent&&!reset){
        req(!attempt(current,own,generation,native,true,false),"old geometry reused without private recovery");
        req(!recorder.Busy(),"denied geometry reserved work");
        std::cout<<"dynamic_history_restart_required=1\\n";
    }
    // OptiScaler can send cameraFar as the physical near plane in reversed Z.''')
# Preserve exact flags actually used by the fixture provider, including dynamic resolution.
rep('const UINT flags=FFX_UPSCALE_ENABLE_DEPTH_INVERTED;', 'const UINT flags=FFX_UPSCALE_ENABLE_DEPTH_INVERTED|FFX_UPSCALE_ENABLE_HIGH_DYNAMIC_RANGE|FFX_UPSCALE_ENABLE_AUTO_EXPOSURE|FFX_UPSCALE_ENABLE_DYNAMIC_RESOLUTION;')
dst.write_text(s,encoding="utf-8")
