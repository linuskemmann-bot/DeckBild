"""Use one explicit context owner in both exact alpha and combined-half fixtures."""
import sys
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("unexpected owner anchor "+a[:100])
    s=s.replace(a,b)
rep('#include "../optiscaler-input/RealismGameDispatch.h"','#include "../optiscaler-input/RealismGameDispatch.h"\n#include "../optiscaler-input/RealismOwnedContext.h"')
rep('HostRecorder recorder;OwnerDispatchSession alphaSession;Res recycledColor,recycledDepth;',
    'HostRecorder recorder;OwnerDispatchSession alphaSession;RealismGameDispatch::OwnedContext alphaOwner(recorder,alphaSession);Res recycledColor,recycledDepth;')
rep('if(sameList)req(recorder.Init(t.d.Get()),"host recorder init");',
'''if(sameList){
    req(!alphaOwner.Bind(&ctx,t.d.Get(),1,false),"unverified context admitted");
    req(alphaOwner.Bind(&ctx,t.d.Get(),1,true),"owner context initialization");
    req(!alphaOwner.Bind(&ctx,t.d.Get(),2,true),"context epoch rebound");
 }''')
rep('    RealismGameDispatch::OwnerCall owner{recorder,alphaSession,alpha,restored,hostDeps,true,true};',
'''    alpha.measureCost=true;
    // Explicit, impossible logical budget must take the unchanged path
    // without recording or consuming a warm-up probe.
    auto budgetDenied=alpha;budgetDenied.budget={true,true,10.0,1.0,1};
    req(alphaOwner.Dispatch(&ctx,1,current,t.l.Get(),budgetDenied,restored,hostDeps,true,true,fallback)==static_cast<ffxReturnCode_t>(123),
        "memory budget altered original provider");
    req(alphaOwner.LastBudgetDecision()==BudgetDecision::Memory&&fallbackCalls==3&&fallbackOriginal&&!alphaOwner.Pending(),
        "memory budget did not bypass before recording");
    req(alphaOwner.Dispatch(&ctx,2,current,t.l.Get(),alpha,restored,hostDeps,true,true,fallback)==static_cast<ffxReturnCode_t>(123),
        "stale context epoch changed provider status");
    req(fallbackCalls==4&&fallbackOriginal&&!alphaOwner.Pending(),"stale epoch reserved model work");''')
rep('    const auto rc=RealismGameDispatch::Invoke(&ctx,current,t.l.Get(),&owner,',
    '    // Exercise a one-time permitted warm-up then use the exact retired
    // sample from the preceding pass. Very generous CI-only WARP budget.
    alpha.budget={true,true,1000.0,0.0,256ull*1024*1024};
    const auto rc=alphaOwner.Dispatch(&ctx,1,current,t.l.Get(),alpha,restored,hostDeps,true,true,')
rep('    req(recorder.Busy()&&!recorder.Retire()&&!recorder.HistoryReady(native),"history promoted before submit");',
'''    req(alphaOwner.Pending()&&!alphaOwner.TryRetire()&&!recorder.HistoryReady(native)&&!recorder.LastCost().valid,"history or timing promoted before submit");
    if(frame+1==frames){
        alphaOwner.Revoke();
        req(!alphaOwner.OwnerDrained(),"revocation dropped outstanding work");
        req(alphaOwner.Dispatch(&ctx,1,current,t.l.Get(),alpha,restored,hostDeps,true,true,fallback)==static_cast<ffxReturnCode_t>(123),
            "revoked owner changed provider status");
        req(fallbackCalls==5&&fallbackOriginal,"revocation altered original fallback");
    }''')
rep('req(recorder.LateClosed(t.l.Get(),frame+1,hr),"late close denied");',
    'req(alphaOwner.Closed(1,t.l.Get(),frame+1,hr),"late close denied");')
rep('req(recorder.LateExecuted(t.q.Get(),1,batch,frame+1),"actual late queue receipt denied");',
    'req(alphaOwner.AfterExecute(1,t.q.Get(),1,batch,frame+1),"actual late queue receipt denied");')
rep('req(!recorder.Retire()&&recorder.Busy()&&!recorder.HistoryReady(native),"released before reset");',
    'req(!alphaOwner.TryRetire()&&alphaOwner.Pending()&&!recorder.HistoryReady(native),"released before reset");')
rep('req(recorder.LateReset(t.l.Get(),frame+1,hr),"late reset denied");',
    'req(alphaOwner.ResetObserved(1,t.l.Get(),frame+1,hr),"late reset denied");')
rep('req(recorder.Retire()&&!recorder.Busy()&&!recorder.Retire()&&recorder.HistoryReady(native),"host recorder retirement failed");',
'''req(alphaOwner.TryRetire()&&!alphaOwner.Pending()&&!alphaOwner.TryRetire()&&recorder.HistoryReady(native),"host recorder retirement failed");
    req(!alphaOwner.Faulted(),"context owner faulted unexpectedly");
    const auto cost=recorder.LastCost();
    req(alphaOwner.LastBudgetSample().valid&&alphaOwner.LastBudgetSample().frame==native,"budget sample not bound to retired frame");
    req(alphaOwner.LastBudgetDecision()==(frame==0?BudgetDecision::Probe:BudgetDecision::Allow),"unexpected budget policy");
    std::cout<<"alpha_budget_frame="<<frame<<" memory_denied=1 previous_cost="<<(frame!=0)<<"\\n";
    req(cost.valid&&cost.nativeFrame==native&&cost.ticks>0&&cost.frequency>0,"missing exact GPU timestamp");
    std::cout<<"alpha_gpu_cost_frame="<<frame<<" ticks="<<cost.ticks<<" frequency="<<cost.frequency<<" ms="<<cost.milliseconds<<" history_copies=1 provider_excluded=1\\n";
    if(frame+1==frames)req(alphaOwner.OwnerDrained(),"revoked owner not drained");
    std::cout<<"alpha_context_frame="<<frame<<" exact_epoch=1 stale_epoch_denied=1 retired=1 revoked="<<(frame+1==frames)<<"\\n";''')
dst.write_text(s,encoding="utf-8")
