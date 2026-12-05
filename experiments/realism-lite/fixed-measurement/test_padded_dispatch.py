"""Real production provider path in Wine, with native-only measurement evidence.
Synthetic graphics inputs on software Vulkan; never a physical game test.
"""
import hashlib,json,math,os,re,selectors,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
from live_measurement_lease import renew,revoke,NAME
from live_module_identity import backing_file,combine
from live_readback_identity import assess
from live_readback_parser import reduce_live
RUN="a"*32
BUILD="163d06ecba04ce2ab8a5d5bd757f08815f4aa35f"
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
env={**os.environ,"SteamAppId":"292030","DECKBILD_REALISM_INSPECT":"1","DECKBILD_REALISM_SUBMIT_OBSERVE":"1",
     "WINEDLLOVERRIDES":"d3d12,d3d12core,dxgi=n","WINEDEBUG":"-all"}
if mode=="measured":renew(target,RUN)
p=subprocess.Popen(["/usr/lib/wine/wine64","production-dispatch.exe","amd_fidelityfx_loader_dx12.dll","output"],cwd=target,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=sys.stderr)
sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ)
CASES=[(853,533,936,584,1280,800),(747,720,800,768,1120,1080),(1067,600,1152,640,1600,900),(853,533,936,584,1280,800)]
pending=b"";rounds=0;ready=False;selected_id=None;extents={};timings={};footprints={}
try:
    end=time.monotonic()+240;refresh=time.monotonic()
    while time.monotonic()<end:
        if mode=="measured" and time.monotonic()>=refresh:
            renew(target,RUN);refresh=time.monotonic()+3
        while b"\n" in pending:
            line,pending=pending.split(b"\n",1)
            line=line.rstrip(b"\r")
            print(line.decode("utf-8","replace"),flush=True)
            if line.startswith(b"PRODUCTION_EXTENT "):
                idx,*dims=map(int,line.split()[1:]);assert idx not in extents;extents[idx]=tuple(dims)
            if line.startswith(b"PRODUCTION_FOOTPRINT "):
                idx,pitch,rows,row_bytes,total=map(int,line.split()[1:])
                assert idx not in footprints
                footprints[idx]=(pitch,rows,row_bytes,total)
            if line.startswith(b"PRODUCTION_TIMING "):
                idx,cpu,submit=map(int,line.split()[1:]);assert idx not in timings and cpu>=0 and submit>=0;timings[idx]=(cpu,submit)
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
    assert [extents[i] for i in range(1,5)]==CASES and set(timings)=={1,2,3,4}
    assert set(footprints)=={1,2,3,4}
    for idx,(pitch,rows,row_bytes,total) in footprints.items():
        w,h,pw,ph,ow,oh=CASES[idx-1]
        assert pitch%256==0 and rows==ph and row_bytes==4*pw and pitch>=row_bytes
        assert pitch*(ph-1)+row_bytes<=total<=pitch*ph
    print("PRODUCTION_FOOTPRINT_SUMMARY",json.dumps([footprints[i] for i in range(1,5)]),flush=True)
    assert selected_id and len(native)==4,native
    expected=f"id={selected_id} name=3.1.6".encode()
    assert all(line==expected for line in native),(expected,native)
    print("PASS four context-specific native backend version receipts",flush=True)
    raw=log.read_bytes();assert len(raw)<=16*1024*1024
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
        for i,(r,case) in enumerate(zip(evidence["rows"],CASES[:3])):
            w,h,pw,ph,ow,oh=case
            assert r["render"]==[w,h] and r["depth"]==r["motion"]==[pw,ph],r
            assert r["scale"]==[w,h],r
            q=lambda x:math.floor(x+.5)
            lo=.125*(i+1);hi=.5+lo
            x=w/256;y=-h/128;mag=math.hypot(x,y)
            c=[0]*45;c[:4]=[256]*4
            c[4]=128*(q(lo*65535)+q(hi*65535));c[5]=256*q(mag*32)
            c[6]=q(hi*65535);c[7]=65535-q(lo*65535);c[8]=q(mag*32)
            c[9+int(lo*16)]=128;c[9+int(hi*16)]=128
            c[25+int(math.log2(1+mag))]=256;c[41]=256*q(x*32);c[44]=256*q(-y*32)
            assert r["counters"]==c,("padding sentinel contamination or incorrect scale",i,r["counters"],c)
            zp=footprints[i+1][0];mp=(4*w+255)&~255;stride=(mp+511)&~511
            expected=((zp*ph+511)&~511)+16*stride
            assert r["depth_row_pitch"]==zp and r["readback_bytes"]==expected and r["copy_bytes"]==4*pw*ph+16*4*w,r
            assert expected<=8*1024*1024
            print("PADDED_REGION_PASS",json.dumps({"case":i+1,"active":[w,h],"allocation":[pw,ph],"output":[ow,oh],"readback_bytes":expected,"valid_pairs":256,"depth_mean":c[4]/(65535*256),"motion_mean_px":c[5]/8192}),flush=True)
        assert all(r["counters"][3]==256 and r["native_depth_format"]==19 and r["fence_verified"] and r["reset_verified"] for r in evidence["rows"])
        assert sum(a["code"]==23 and a["lease_bound"] for a in evidence["admission"])==3
        revoke(target,RUN)
    p.stdin.write(b"quit\n");p.stdin.flush();assert p.wait(timeout=30)==0
    hashes=[]
    for i in range(4):
        path=target/f"output-{i}.bin";assert path.stat().st_size==CASES[i][4]*CASES[i][5]*16
        data=path.read_bytes()
        digest=hashlib.sha256(data).hexdigest()
        assert digest!=hashlib.sha256(bytes(len(data))).hexdigest(),"all-zero output"
        hashes.append(digest);path.unlink()
    print("PRODUCTION_OUTPUT_HASHES",*hashes,flush=True)
    print("PRODUCTION_TIMING_SUMMARY",json.dumps({"mode":mode,"unit":"us","cpu_dispatch_and_submit_to_fence":[timings[i] for i in range(1,5)],"software_vulkan_only":True}),flush=True)
    print("PASS",mode,"production dispatch, native evidence and clean exit",flush=True)
finally:
    sel.close()
    if p.poll() is None:p.kill();p.wait()
    if (target/NAME).exists():revoke(target,RUN)
    for path in target.glob("output-*.bin"):path.unlink()
