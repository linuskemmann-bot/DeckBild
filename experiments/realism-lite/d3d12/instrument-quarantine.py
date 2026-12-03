"""Verify the actual context owner quarantines an ambiguous notification.
Run a separate disposable real FSR fixture, never an actual game.
"""
from pathlib import Path
import sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text(encoding="utf-8")
def rep(a,b):
    global s
    if s.count(a)!=1:raise ValueError("quarantine anchor "+a[:80])
    s=s.replace(a,b)
rep('    req(alphaOwner.Closed(1,t.l.Get(),frame+1,hr),"late close denied");',
'''    req(alphaOwner.Closed(1,t.l.Get(),frame+1,hr),"late close denied");''') if False else None
rep('    check(t.q->Signal(t.fence.Get(),++t.signal));t.wait();',
'''    check(t.q->Signal(t.fence.Get(),++t.signal));t.wait();
    if(frame+1==frames){
        // The real work has completed, but inject contradictory owner
        // metadata. This is not a GPU submission or state mutation.
        req(!alphaOwner.AfterExecute(2,t.q.Get(),1,batch,frame+1),"wrong epoch accepted");
        req(alphaOwner.Quarantined()&&alphaOwner.Faulted()&&alphaOwner.Pending(),"missing sticky quarantine");
        check(t.al->Reset());hr=t.l->Reset(t.al.Get(),nullptr);check(hr);
        req(!alphaOwner.ResetObserved(1,t.l.Get(),frame+1,hr),"quarantined slot reset accepted");
        req(!alphaOwner.TryRetire()&&!alphaOwner.OwnerDrained(),"ambiguous dependency retirement");
        std::cout<<"alpha_quarantine=1 later_reset_denied=1 owner_drained=0\\n";
        // Disposable process exits with the quarantined references retained.
        // Destroy the actual FSR context only after known fixture completion.
        req(provider->fn.DestroyContext(&ctx,nullptr)==FFX_API_RETURN_OK,"context destroy failed");
        return 0;
    }''')
dst.write_text(s,encoding="utf-8")
