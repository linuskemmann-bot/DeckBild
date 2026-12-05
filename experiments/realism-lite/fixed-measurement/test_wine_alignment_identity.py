"""Actual Wine LoadLibrary + real host lease file + /proc executable mapping.
Isolated PE fixture, not OptiScaler, actual game, or hardware GPU test.
"""
import hashlib,os,selectors,struct,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
from live_measurement_lease import renew,revoke,NAME
from live_module_identity import backing_file,combine
from live_readback_identity import assess
BUILD="0123456789abcdef0123456789abcdef01234567"
RUN="a"*32;NEXT="b"*32
target=Path(sys.argv[1]).resolve();proxy=target/"dxgi.dll"
assert proxy.is_symlink() and not (target/NAME).exists()
image=proxy.read_bytes();sha=hashlib.sha256(image).hexdigest()
pe=struct.unpack_from("<I",image,60)[0]
assert image[:2]==b"MZ" and image[pe:pe+4]==b"PE\0\0"
opt=pe+24
assert struct.unpack_from("<H",image,opt)[0]==0x20b
alignment=struct.unpack_from("<I",image,opt+36)[0]
print("PE_FILE_ALIGNMENT",alignment,flush=True)
mode=sys.argv[2] if len(sys.argv)>2 else "strict"
assert mode in ("strict","diagnostic")
if mode=="strict":assert alignment==4096
def ticks(path):
    return int((path/"stat").read_text().rsplit(")",1)[1].split()[19])
def matching(path,app):
    try:return (b"SteamAppId="+app.encode()) in (path/"environ").read_bytes().split(b"\0")
    except OSError:return False
def samples():
    out={}
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():continue
        try:
            if not matching(path,"292030"):continue
            if b"wine-lease-loader.exe" not in (path/"cmdline").read_bytes():continue
            out[int(path.name)]=(path,ticks(path),None,None)
        except (OSError,ValueError,IndexError):continue
    return out
rt=SimpleNamespace(owned_proxy=lambda *a:proxy,processes=lambda app:list(samples()),snapshot=lambda *a:samples(),start_ticks=ticks,matches_app=matching)
env={**os.environ,"SteamAppId":"292030","DECKBILD_REALISM_INSPECT":"1","DECKBILD_REALISM_SUBMIT_OBSERVE":"1","WINEDLLOVERRIDES":"dxgi=n","WINEDEBUG":"-all"}
p=subprocess.Popen(["/usr/lib/wine/wine64","wine-lease-loader.exe"],cwd=target,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=sys.stderr)
sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ)
pending=b"";log=b""
def read_until(prefix):
    global pending,log
    end=time.monotonic()+60
    while time.monotonic()<end:
        while b"\n" in pending:
            line,pending=pending.split(b"\n",1)
            line=line.rstrip(b"\r")
            if line.startswith(b"DeckBild Realism live identity: "):log+=line+b"\n"
            if line.startswith(prefix):return line
        if not sel.select(max(0,end-time.monotonic())):break
        chunk=os.read(p.stdout.fileno(),4096)
        if not chunk:break
        pending+=chunk
    raise AssertionError("Wine fixture did not produce expected response: "+repr(prefix))
def probe(expected):
    p.stdin.write(b"probe\n");p.stdin.flush()
    assert read_until(b"PERMIT ")==b"PERMIT "+expected.encode()
try:
    assert read_until(b"READY")==b"READY"
    probe("none")
    renew(target,RUN);probe(RUN)
    module=backing_file(rt,"292030",{},target,sha)
    print("WINE_MAPPING",module,flush=True)
    # Diagnose real Wine mappings without exposing paths, PIDs or environment.
    # Retain exact executable-inode gate; non-executable mappings are diagnostic only.
    st=proxy.stat();counts={"matching_app":0,"selected_processes":0,"any_backing_mapping":0,
        "executable_backing_mapping":0,"selected_backing_mapping":0,"selected_executable_mapping":0}
    selected=samples();counts["selected_processes"]=len(selected)
    for path in Path("/proc").iterdir():
        if not path.name.isdecimal():continue
        try:
            if not matching(path,"292030"):continue
            counts["matching_app"]+=1
            for line in (path/"maps").read_bytes().splitlines():
                parts=line.split(None,5)
                if len(parts)<5:continue
                major,minor=(int(v,16) for v in parts[3].split(b":"))
                if (major,minor,int(parts[4]))!=(os.major(st.st_dev),os.minor(st.st_dev),st.st_ino):continue
                counts["any_backing_mapping"]+=1
                chosen=int(path.name) in selected
                if chosen:counts["selected_backing_mapping"]+=1
                if parts[1][2:3]==b"x":
                    counts["executable_backing_mapping"]+=1
                    if chosen:counts["selected_executable_mapping"]+=1
        except (OSError,ValueError,TypeError):continue
    print("WINE_MAP_CENSUS",counts,flush=True)
    identity_ok=combine(assess(log,RUN,BUILD),module)["corroborated"]
    probe(RUN);assert assess(log,RUN,BUILD)["witnesses"]==1
    revoke(target,RUN);probe("none")
    renew(target,RUN,now=int(time.time())-30);probe("none")
    renew(target,RUN,now=int(time.time())+60);probe("none")
    revoke(target,RUN)
    renew(target,NEXT);probe(NEXT)
    assert assess(log,NEXT,BUILD)["matched"]
    assert assess(log,NEXT,BUILD)["stale"]==1
    revoke(target,NEXT);probe("none")
    p.stdin.write(b"quit\n");p.stdin.flush();assert p.wait(timeout=20)==0
    print("PASS actual Wine PE load, host lease, expiry, revocation and native revision witness",flush=True)
    if mode=="strict":assert identity_ok,"executable inode mapping remains unconfirmed"
    print("WINE_IDENTITY_RESULT", "matched" if identity_ok else "unconfirmed",flush=True)
finally:
    sel.close()
    if p.poll() is None:p.kill();p.wait()
    (target/NAME).unlink(missing_ok=True)
