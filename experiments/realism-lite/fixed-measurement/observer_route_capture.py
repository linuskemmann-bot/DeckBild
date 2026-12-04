"""Read-only process/module and log marker census; exports only bounded aggregates."""
from observer_route_schema import canonical,empty
MAX_ENV=1024*1024
def process_poll(r,rt,app,p,target):
    r=canonical(r)
    if r["polls"]>=256:return r
    r["polls"]+=1
    try:
        # Reuse the existing strict start-time/app attribution and inode checks.
        samples=rt.snapshot(rt.processes(app),app)
        proxy=rt.owned_proxy(target,app,p)
        mapped=rt.mapped_pids(samples,[proxy]) if proxy else set()
        ffx=rt.mapped_pids(samples,[target/"amd_fidelityfx_dx12.dll"])
        if samples:r["strict_process_polls"]+=1
        if proxy:r["proxy_owned_polls"]+=1
        if mapped:r["proxy_mapped_polls"]+=1
        if any("dx12" in samples[pid][3] for pid in mapped):r["dx12_proxy_polls"]+=1
        if mapped&ffx:r["ffx_proxy_polls"]+=1
        readable=appid_ok=inspect_ok=gate=False
        for pid in mapped:
            path,ticks,_,_=samples[pid]
            try:
                if rt.start_ticks(path)!=ticks or not rt.matches_app(path,app):continue
                with (path/"environ").open("rb") as f:raw=f.read(MAX_ENV+1)
                if len(raw)>MAX_ENV or rt.start_ticks(path)!=ticks or not rt.matches_app(path,app):continue
                fields=raw.split(b"\0")
                # Only test the two literal values required by the compiled gate.
                # Never store environment values, process IDs, or file paths.
                ids=[x for x in fields if x.startswith(b"SteamAppId=")]
                flags=[x for x in fields if x.startswith(b"DECKBILD_REALISM_INSPECT=")]
                a=ids==[b"SteamAppId="+app.encode()]
                b=flags==[b"DECKBILD_REALISM_INSPECT=1"]
                readable=True;appid_ok|=a;inspect_ok|=b;gate|=a and b
            except (OSError,ValueError,TypeError):continue
        for k,v in (("proxy_env_readable_polls",readable),("proxy_appid_exact_polls",appid_ok),
                    ("proxy_inspect_exact_polls",inspect_ok),("proxy_gate_exact_polls",gate)):
            if v:r[k]+=1
    except (OSError,ValueError,TypeError,AttributeError,KeyError):
        # Absence of readable evidence is not evidence that a module is absent.
        pass
    return canonical(r)

def log_census(r,raw,report):
    r["log_read"]=True
    # The existing safe reader restricts the session and excludes incomplete lines.
    # A marker that fails strict parsing is not a valid backend dispatch.
    backend=other=0
    for line in raw.splitlines():
        if b"DeckBild Realism " not in line:continue
        if b"stage=actual_fsr_before_dispatch " in line:backend+=1
        else:other+=1
    valid=report["sample_counts"]["actual_fsr_before_dispatch"]
    # A parser-confirmed record necessarily has the exact marker.
    for k,v in (("backend_marker_max",max(backend,valid)),("backend_valid_max",valid),
                ("other_marker_max",other),("malformed_max",report["malformed"])):
        r[k]=max(r[k],v)
    canonical(r)
