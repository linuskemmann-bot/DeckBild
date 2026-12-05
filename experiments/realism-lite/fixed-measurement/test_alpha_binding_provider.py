"""Real production provider path in Wine, with native-only measurement evidence.
Synthetic graphics inputs on software Vulkan; never a physical game test.
"""
import hashlib,os,re,selectors,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
from live_measurement_lease import renew,revoke,NAME
from live_module_identity import backing_file,combine
from live_readback_identity import assess
from live_readback_parser import reduce_live
RUN="a"*32
BUILD=sys.argv[4]
assert re.fullmatch(r"[a-f0-9]{40}",BUILD)
target=Path(sys.argv[1]).resolve();mode=sys.argv[2];sha=sys.argv[3]
assert mode in ("control","measured")
proxy=target/"dxgi.dll";log=target/"DeckBildFSRObservation.log"
assert proxy.is_symlink() and hashlib.sha256(proxy.read_bytes()).hexdigest()==sha
assert not log.exists() and not (target/NAME).exists()
def ticks(path):return int((path/"stat").read_text().rsplit(")",1)[1].split()[19])
def matching(path,app):
    try:return (b"SteamAppId="+app.encode()) in (path/"environ").read_bytes().split(b"\0")
    except OSError:return False
def samples():
    out={}
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():continue
        try:
            if not matching(path,"292030"):continue
            if b"production-dispatch.exe" not in (path/"cmdline").read_bytes():continue
            out[int(path.name)]=(path,ticks(path),None,None)
        except (OSError,ValueError,IndexError):continue
    return out
rt=SimpleNamespace(owned_proxy=lambda *a:proxy,processes=lambda app:list(samples()),snapshot=lambda *a:samples(),start_ticks=ticks,matches_app=matching)
env={**os.environ,"SteamAppId":"292030","DECKBILD_REALISM_INSPECT":"1","DECKBILD_REALISM_SUBMIT_OBSERVE":"1" if mode=="measured" else "0",
     "WINEDLLOVERRIDES":"d3d12,d3d12core,dxgi=n","WINEDEBUG":"-all"}
if mode=="measured":renew(target,RUN)
p=subprocess.Popen(["/usr/lib/wine/wine64","production-dispatch.exe","amd_fidelityfx_loader_dx12.dll","output"],cwd=target,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=sys.stderr)
sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ)
pending=b"";rounds=0;ready=False;selected_id=None
try:
    end=time.monotonic()+240;refresh=time.monotonic()
    while time.monotonic()<end:
        if mode=="measured" and time.monotonic()>=refresh:
            renew(target,RUN);refresh=time.monotonic()+3
        while b"\n" in pending:
            line,pending=pending.split(b"\n",1)
            line=line.rstrip(b"\r")
            print(line.decode("utf-8","replace"),flush=True)
            if line.startswith(b"PRODUCTION_SELECTED_ID "):selected_id=int(line.split()[1])
            if line.startswith(b"PRODUCTION_DISPATCH_COMPLETE "):rounds+=1
            if line==b"PRODUCTION_READY_FOR_IDENTITY":ready=True
        if ready:break
        if not sel.select(1):
            if p.poll() is not None:break
            continue
        chunk=os.read(p.stdout.fileno(),4096)
        if not chunk:break
        pending+=chunk
    # Emit only bounded native provider diagnostics even if execution stopped early.
    raw=log.read_bytes() if log.exists() else b""
    assert len(raw)<=16*1024*1024
    marker=b"DeckBild Realism native provider version: "
    native=[line.split(marker,1)[1].rstrip(b"\r") for line in raw.splitlines() if marker in line]
    print("NATIVE_PROVIDER_VERSION_RECEIPTS",native[:16],flush=True)
    assert ready and rounds==4,("dispatch incomplete",rounds,p.poll())
    assert selected_id
    expected=f"id={selected_id} name=3.1.6".encode()
    if mode=="measured":
        assert len(native)==4 and all(line==expected for line in native),(expected,native)
    else:
        assert not native,native
    binding_marker=b"stage=fsr_provider_binding_probe "
    records=[]
    for line in raw.splitlines():
        if binding_marker not in line:continue
        row=dict(x.split(b"=",1) for x in line.split(binding_marker,1)[1].rstrip(b"\r").split())
        assert set(row)=={b"sequence",b"binding_generation",b"reset_observed",b"bindings_known",b"reason",b"mask",b"owner_verified",b"lifetime_verified",b"restore_verified",b"execution"},row
        records.append({k.decode():int(v) for k,v in row.items()})
    print("NATIVE_PROVIDER_BINDINGS",records,flush=True)
    if mode=="control":assert not records
    else:
        assert [x["sequence"] for x in records]==[1,2,3,4],records
        assert [x["bindings_known"] for x in records]==[1,0,1,1],records
        assert [x["mask"] for x in records]==[127,95,127,127],records
        assert len({x["binding_generation"] for x in records})==4
        assert all(x["binding_generation"]>0 and x["reset_observed"]==1 and x["reason"]==0 and not any(x[k] for k in ("owner_verified","lifetime_verified","restore_verified","execution")) for x in records),records
        print("PASS actual native binding detours at provider boundary, complete/partial/complete/complete; no active approval",flush=True)
    raw=log.read_bytes() if log.exists() else b"";assert len(raw)<=16*1024*1024
    evidence=reduce_live(raw,RUN);identity=assess(raw,RUN,BUILD);module=backing_file(rt,"292030",{},target,sha)
    print("PRODUCTION_IDENTITY",combine(identity,module),flush=True)
    print("PRODUCTION_EVIDENCE",evidence,flush=True)
    assert module["status"]=="matched_backing_file"
    if mode=="control":
        assert not evidence["rows"] and identity["status"]=="missing","unexpected native readback without lease"
    else:
        assert combine(identity,module)["corroborated"],identity
        assert evidence["malformed"]==0 and len(evidence["rows"])==3,evidence
        assert len({r["generation"] for r in evidence["rows"]})==3
        assert [r["counters"][4] for r in evidence["rows"]]==[6291328,8388480,10485632]
        assert all(r["counters"][3]==256 and r["native_depth_format"]==19 and r["fence_verified"] and r["reset_verified"] for r in evidence["rows"])
        assert sum(a["code"]==23 and a["lease_bound"] for a in evidence["admission"])==3
        revoke(target,RUN)
    p.stdin.write(b"quit\n");p.stdin.flush();assert p.wait(timeout=30)==0
    hashes=[]
    for i in range(4):
        path=target/f"output-{i}.bin";assert path.stat().st_size==1280*800*16
        hashes.append(hashlib.sha256(path.read_bytes()).hexdigest());path.unlink()
    print("PRODUCTION_OUTPUT_HASHES",*hashes,flush=True)
    print("PASS",mode,"production dispatch, native evidence and clean exit",flush=True)
finally:
    sel.close()
    if p.poll() is None:p.kill();p.wait()
    if (target/NAME).exists():revoke(target,RUN)
    for path in target.glob("output-*.bin"):path.unlink()
