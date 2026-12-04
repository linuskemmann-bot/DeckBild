"""Bind the exact owner fixture to actual resource creations and barriers.
Separate test owner only; never infer states from descriptor fields.
"""
import sys
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("state fixture anchor "+a[:80])
    s=s.replace(a,b)
rep('struct Fixture{','struct Fixture{\n StateLedger states;UINT64 stateGeneration=0;')
rep('#include "runway-host-recorder.h"','#include "runway-host-recorder.h"\n#include "runway-state-ledger.h"')
rep('check(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&r)));return r;',
'''check(d->CreateCommittedResource(&h,D3D12_HEAP_FLAG_NONE,&desc,state,nullptr,IID_PPV_ARGS(&r)));
  if(states.Open()&&desc.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D)
      req(states.Register(r.Get(),state,true),"known texture creation ledger");
  return r;''')
rep('l->ResourceBarrier(1,&b);\n }\n Res tex','''l->ResourceBarrier(1,&b);
  if(states.Open())req(states.AfterBarriers(l.Get(),stateGeneration,1,&b),"actual barrier ledger");
 }
 Res tex''')
rep(' stage("upload_color");auto color=t.tex(W,H,',''' if(sameList){
    t.stateGeneration=frame+1;
    req(t.states.Begin(t.d.Get(),t.l.Get(),t.stateGeneration,true),"owner state generation");
 }
 stage("upload_color");auto color=t.tex(W,H,''')
rep('        else t.transition(recycled,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);',
'''        else {
          // Fixture owns the allocation; its immediately preceding actual
          // execution is retired and the exact final source state is known.
          req(frame&&t.fence->GetCompletedValue()>=frame&&t.states.Register(recycled.Get(),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,true),"retired recycled texture import");
          t.transition(recycled,D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,D3D12_RESOURCE_STATE_COPY_DEST);
        }''')
rep('    alpha.measureCost=true;','''    alpha.measureCost=true;
    req(t.states.Matches(current,t.l.Get(),generation),"actual resource state proof missing");
    // All negative calls use a stub provider; no invalid GPU submission.
    unsigned stateFallbacks=0;
    auto stateFallback=[&](ffxContext* c,const ffxDispatchDescHeader* h){
       ++stateFallbacks;req(c==&ctx&&h==&current.header,"state fallback pointer");
       return static_cast<ffxReturnCode_t>(124);
    };
    auto missingState=alpha;missingState.stateLedger=nullptr;
    req(alphaOwner.Dispatch(&ctx,1,current,t.l.Get(),missingState,restored,hostDeps,true,true,stateFallback)==static_cast<ffxReturnCode_t>(124),"missing ledger admitted");
    StateLedger other;
    req(other.Begin(t.d.Get(),t.l.Get(),generation+1,true),"negative ledger setup");
    missingState.stateLedger=&other;
    req(alphaOwner.Dispatch(&ctx,1,current,t.l.Get(),missingState,restored,hostDeps,true,true,stateFallback)==static_cast<ffxReturnCode_t>(124),"stale ledger admitted");
    req(other.Begin(t.d.Get(),t.l.Get(),generation+2,true),"negative ledger generation");
    req(other.Register(static_cast<ID3D12Resource*>(current.color.resource),D3D12_RESOURCE_STATE_COPY_DEST,true),"negative state register");
    auto forged=current;forged.color.state=FFX_API_RESOURCE_STATE_COMPUTE_READ;
    req(!other.Matches(forged,t.l.Get(),generation+2),"descriptor alone proved state");
    req(stateFallbacks==2&&!alphaOwner.Pending(),"denied state changed recorder");
    // All four resources have just been proved by the real fixture ledger.
    // Use a separate owner snapshot for stub-only budget denial. The actual
    // provider must consume the real ledger, not the synthetic control.
    StateLedger budgetLedger;
    req(budgetLedger.Begin(t.d.Get(),t.l.Get(),generation,true),"budget ledger setup");
    for(const auto* input:{&current.color,&current.depth,&current.motionVectors})
       req(budgetLedger.Register(static_cast<ID3D12Resource*>(input->resource),D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE,true),"budget input import");
    req(budgetLedger.Register(static_cast<ID3D12Resource*>(current.output.resource),D3D12_RESOURCE_STATE_UNORDERED_ACCESS,true),"budget output import");
    req(budgetLedger.Matches(current,t.l.Get(),generation),"budget ledger incomplete");
    // Test malformed/split barriers only as synthetic metadata, not on GPU.
    D3D12_RESOURCE_BARRIER split{};
    split.Type=D3D12_RESOURCE_BARRIER_TYPE_TRANSITION;split.Flags=D3D12_RESOURCE_BARRIER_FLAG_BEGIN_ONLY;
    split.Transition.pResource=static_cast<ID3D12Resource*>(current.color.resource);
    split.Transition.StateBefore=D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE;
    split.Transition.StateAfter=D3D12_RESOURCE_STATE_COPY_SOURCE;
    split.Transition.Subresource=D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    StateLedger ambiguous;
    req(ambiguous.Begin(t.d.Get(),t.l.Get(),generation,true)&&ambiguous.Register(split.Transition.pResource,split.Transition.StateBefore,true),"split control setup");
    req(!ambiguous.AfterBarriers(t.l.Get(),generation,1,&split)&&!ambiguous.Open(),"split state admitted");''')
rep('auto budgetDenied=alpha;budgetDenied.budget={true,true,10.0,1.0,1};','auto budgetDenied=alpha;budgetDenied.budget={true,true,10.0,1.0,1};budgetDenied.stateLedger=&budgetLedger;')
rep('    const auto rc=alphaOwner.Dispatch(&ctx,1,current,t.l.Get(),alpha,restored,hostDeps,true,true,','''    req(!budgetLedger.Open(),"bypass reused opaque provider state");
    alpha.stateLedger=&t.states;
    const auto rc=alphaOwner.Dispatch(&ctx,1,current,t.l.Get(),alpha,restored,hostDeps,true,true,''')
rep('    req(rc==FFX_API_RETURN_OK&&providerCalls==1&&changed&&!alphaSession.Faulted(),','''    req(!t.states.Open()&&!t.states.Matches(current,t.l.Get(),generation),"state receipt reused after provider");
    std::cout<<"alpha_state_frame="<<frame<<" actual_barriers=1 missing_denied=1 stale_denied=1 consumed=1\\n";
    req(rc==FFX_API_RETURN_OK&&providerCalls==1&&changed&&!alphaSession.Faulted(),''')
dst.write_text(s,encoding="utf-8")
