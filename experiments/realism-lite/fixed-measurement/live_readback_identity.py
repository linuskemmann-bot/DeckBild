"""Strict local audit of a native build-revision witness; never runtime approval."""
import re
MARKER=b"DeckBild Realism live identity: stage=live_readback_identity "
ID=re.compile(rb"run=([0-9a-f]{32}) build=([0-9a-f]{40})")
HEX=re.compile(r"[0-9a-f]{40}")
RUN=re.compile(r"[0-9a-f]{32}")
def assess(raw,run,expected):
    if type(raw) is not bytes or len(raw)>16*1024*1024 or type(run) is not str or not RUN.fullmatch(run) or type(expected) is not str or not HEX.fullmatch(expected):
        raise ValueError("invalid identity audit input")
    found=set();count=0;malformed=0;stale=0
    # The input must be a session-bounded safe log slice from the host.
    # An incomplete trailing record is never accepted as evidence.
    for line in raw.split(b"\n")[:-1]:
        if MARKER not in line:continue
        payload=line.split(MARKER,1)[1]
        m=ID.fullmatch(payload.rstrip(b"\r"))
        if m is None:malformed+=1;continue
        if m[1]!=run.encode("ascii"):stale+=1;continue
        count+=1
        if count>32:malformed+=1;break
        found.add(m[2].decode("ascii"))
    status=("invalid" if malformed else "conflict" if len(found)>1 else
        "missing" if not found else "matched_revision" if found=={expected} else "wrong_revision")
    return {"schema":"deckbild-live-identity-v1","status":status,"revision":next(iter(found)) if len(found)==1 else None,
            "matched":status=="matched_revision","witnesses":min(count,32),"malformed":malformed,
            "stale":stale,"loaded_bytes_verified":False,"runtime_approved":False}
def selftest():
    run="a"*32;expected="b"*40
    def line(r=run,b=expected):return MARKER+f"run={r} build={b}\n".encode()
    def status(raw):return assess(raw,run,expected)["status"]
    assert status(line())=="matched_revision"
    assert status(line()+line())=="matched_revision"
    assert status(line("c"*32))=="missing"
    assert status(line(b="d"*40))=="wrong_revision"
    assert status(line()+line(b="d"*40))=="conflict"
    assert status(line().rstrip(b"\n"))=="missing"
    assert status(line()+MARKER+b"run=bad build=bad\n")=="invalid"
    assert status(line()*33)=="invalid"
    assert status(line()+line("c"*32,"d"*40))=="matched_revision"
    assert not assess(line(),run,expected)["loaded_bytes_verified"]
    assert not assess(line(),run,expected)["runtime_approved"]
    print("PASS 11 identity witness checks")
if __name__=="__main__":selftest()
