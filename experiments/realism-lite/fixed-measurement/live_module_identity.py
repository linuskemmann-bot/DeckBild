"""Read-only local proof of pinned backing-file identity, not memory attestation."""
import hashlib,os,re,stat
from pathlib import Path
from live_readback_identity import assess
MAX_FILE=64*1024*1024
MAX_MAPS=8*1024*1024
MAX_PIDS=64
SHA=re.compile(r"[0-9a-f]{64}")
def sig(s):
    return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns
def executable_mapping(proc,s):
    with (proc/"maps").open("rb") as f:raw=f.read(MAX_MAPS+1)
    if len(raw)>MAX_MAPS:return False
    for line in raw.splitlines():
        p=line.split(None,5)
        if len(p)<5 or len(p[1])!=4 or p[1][2:3]!=b"x":continue
        if len(p)==6 and p[5].endswith(b" (deleted)"):continue
        try:
            major,minor=(int(v,16) for v in p[3].split(b":"))
            if (major,minor,int(p[4]))==(os.major(s.st_dev),os.minor(s.st_dev),s.st_ino):return True
        except ValueError:continue
    return False
def backing_file(rt,app,profile,target,expected):
    if type(expected) is not str or SHA.fullmatch(expected) is None:raise ValueError("invalid digest")
    result={"status":"unavailable","file_digest_matched":False,"executable_mapping_matched":False,"loaded_bytes_verified":False}
    try:
        proxy=rt.owned_proxy(target,app,profile)
        if proxy is None:return result
        proxy=Path(proxy)
        # Only the existing ownership helper may authorize the installed
        # managed link. Do not follow arbitrary paths from the log or IPC.
        if proxy!=Path(target)/"dxgi.dll":return result
        proxy_before=proxy.lstat()
        if not (stat.S_ISREG(proxy_before.st_mode) or stat.S_ISLNK(proxy_before.st_mode)):return result
        link_text=os.readlink(proxy) if stat.S_ISLNK(proxy_before.st_mode) else None
        backing=proxy.resolve(strict=True)
        def stable():
            try:
                if Path(rt.owned_proxy(target,app,profile))!=proxy:return False
                if sig(proxy.lstat())!=sig(proxy_before):return False
                if link_text is not None and os.readlink(proxy)!=link_text:return False
                return proxy.resolve(strict=True)==backing and sig(backing.lstat())==sig(before)
            except (OSError,ValueError,TypeError):return False
        fd=os.open(backing,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,"rb") as f:
            before=os.fstat(f.fileno())
            if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=MAX_FILE:return result
            h=hashlib.sha256();n=0
            while True:
                data=f.read(1024*1024)
                if not data:break
                n+=len(data)
                if n>MAX_FILE:return result
                h.update(data)
            if n!=before.st_size or sig(os.fstat(f.fileno()))!=sig(before) or not stable():return result
            if h.hexdigest()!=expected:
                result["status"]="wrong_digest";return result
            result["file_digest_matched"]=True
            samples=rt.snapshot(rt.processes(app),app)
            if len(samples)>MAX_PIDS:return result
            matched=False
            for sample in samples.values():
                proc,ticks=sample[:2]
                try:
                    if rt.start_ticks(proc)!=ticks or not rt.matches_app(proc,app):continue
                    if not executable_mapping(proc,before):continue
                    if rt.start_ticks(proc)!=ticks or not rt.matches_app(proc,app):continue
                    if not executable_mapping(proc,before):continue
                    if rt.start_ticks(proc)!=ticks or not rt.matches_app(proc,app):continue
                    matched=True
                except (OSError,ValueError,TypeError):continue
            if sig(os.fstat(f.fileno()))!=sig(before) or not stable():
                result["file_digest_matched"]=False;return result
            result.update(status="matched_backing_file" if matched else "mapping_unconfirmed",executable_mapping_matched=matched)
            return result
    except (OSError,ValueError,TypeError,AttributeError,KeyError):return result
def combine(witness,module):
    # Both proofs must refer to the current session; neither asserts in-memory
    # executable pages are identical or establishes GPU/runtime approval.
    return {"schema":"deckbild-module-identity-v1","witness":witness,"module":module,
            "corroborated":witness["matched"] is True and module["status"]=="matched_backing_file",
            "loaded_bytes_verified":False,"runtime_approved":False}
