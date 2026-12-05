"""Exact reviewed production DLL loaded and called under Wine.
No fabricated provider identity marker, no game or physical GPU acceptance.
"""
import hashlib,os,selectors,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace
from live_module_identity import backing_file
target=Path(sys.argv[1]).resolve();proxy=target/"dxgi.dll"
assert proxy.is_symlink()
sha=sys.argv[2];assert hashlib.sha256(proxy.read_bytes()).hexdigest()==sha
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
            if b"wine-production-loader.exe" not in (path/"cmdline").read_bytes():continue
            out[int(path.name)]=(path,ticks(path),None,None)
        except (OSError,ValueError,IndexError):continue
    return out
rt=SimpleNamespace(owned_proxy=lambda *a:proxy,processes=lambda app:list(samples()),snapshot=lambda *a:samples(),start_ticks=ticks,matches_app=matching)
env={**os.environ,"SteamAppId":"292030","DECKBILD_REALISM_INSPECT":"1","DECKBILD_REALISM_SUBMIT_OBSERVE":"1","WINEDLLOVERRIDES":"dxgi=n,b","WINEDEBUG":"-all"}
p=subprocess.Popen(["/usr/lib/wine/wine64","wine-production-loader.exe"],cwd=target,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=sys.stderr)
sel=selectors.DefaultSelector();sel.register(p.stdout,selectors.EVENT_READ)
pending=b"";seen=set()
try:
    end=time.monotonic()+120
    while time.monotonic()<end:
        while b"\n" in pending:
            line,pending=pending.split(b"\n",1)
            line=line.rstrip(b"\r")
            if line in (b"PRODUCTION_DLL_LOADED",b"REAL_DXGI_FACTORY_AND_ADAPTER"):
                seen.add(line);print(line.decode(),flush=True)
            if line.startswith((b"LOAD_FAILED",b"FACTORY_FAILED")):raise AssertionError(line)
        if b"REAL_DXGI_FACTORY_AND_ADAPTER" in seen:break
        if not sel.select(max(0,end-time.monotonic())):break
        chunk=os.read(p.stdout.fileno(),4096)
        if not chunk:break
        pending+=chunk
    assert len(seen)==2,"production load or DXGI forwarding not confirmed"
    module=backing_file(rt,"292030",{},target,sha)
    print("PRODUCTION_MAPPING",module,flush=True)
    assert module["status"]=="matched_backing_file",module
    assert not module["loaded_bytes_verified"]
    p.stdin.write(b"quit\n");p.stdin.flush();assert p.wait(timeout=30)==0
    print("PASS exact reviewed production DLL load, DXGI forwarding and executable backing identity under Wine",flush=True)
    print("PROVIDER_DISPATCH_NOT_TESTED; RUNTIME_APPROVED=false",flush=True)
finally:
    sel.close()
    if p.poll() is None:p.kill();p.wait()
