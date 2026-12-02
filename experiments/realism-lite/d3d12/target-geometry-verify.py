"""Verify three exact FSR output geometries on software D3D12 WARP.
One reset frame per mode, real FSR 3.1.6, no device-performance claim.
Resample the pinned synthetic fixture, not user/game images.
"""
import array,hashlib,json,math,os,subprocess,sys
from pathlib import Path
probe,payload,sdk,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir()
env=os.environ.copy()
for key in ("DECKBILD_FSR_PHYSICAL_AMD","DECKBILD_TEST_PRIVATE_POOL","DECKBILD_TEST_PRIVATE_RECOVERY"):
    env.pop(key,None)
cases=((853,533,1280,800),(747,720,1120,1080),(1067,600,1600,900))
def floats(path,count):
    a=array.array("f")
    with path.open("rb") as f:a.fromfile(f,count);assert not f.read(1),path.name
    if sys.byteorder!="little":a.byteswap()
    assert len(a)==count and all(math.isfinite(x) for x in a),path.name
    return a
def resample(src,dst,w,h,channels):
    a=floats(src,96*64*channels)
    row_indices=[min(95,x*96//w)*channels for x in range(w)]
    rows=[]
    for y in range(64):
        row=array.array("f")
        for i in row_indices:row.extend(a[y*96*channels+i:y*96*channels+i+channels])
        if sys.byteorder!="little":row.byteswap()
        rows.append(row.tobytes())
    with dst.open("wb") as f:
        for y in range(h):f.write(rows[min(63,y*64//h)])
receipt=[]
for w,h,tw,th in cases:
    folder=out/f"{tw}x{th}";folder.mkdir()
    prefix=folder/"frame"
    for suffix,n in (("color",4),("depth",1),("motion",2),("old-color",4),("old-depth",1)):
        resample(payload/"data"/f"frame-0-{suffix}.f32",folder/f"frame-{suffix}.f32",w,h,n)
    env["DECKBILD_TEST_TARGET_EXTENT"]=f"{tw}x{th}"
    result_paths={}
    for mode in ("bypass","same-off","same-on"):
        target=folder/mode;log=folder/f"{mode}.txt"
        args=[str(probe),"exec",str(log),str(payload/"geometry-fsr.exe"),str(prefix),
              str(payload/"data/weights.f32" if mode!="bypass" else folder/"absent-weights.f32"),
              str(target),str(w),str(h),"1","pooled","1","4","guard-compact-texture-queued",
              str(sdk/"amd_fidelityfx_loader_dx12.dll"),mode]
        r=subprocess.run(args,cwd=payload,env=env,capture_output=True,timeout=240)
        raw=log.read_bytes()
        if r.returncode or b"probe_child_exit=0" not in raw:
            raise RuntimeError(raw.decode("utf-8","replace")[-6000:])
        assert b"available_provider=3.1.6 id=17700776140660019206" in raw
        assert b"physical_amd_requested=0" in raw
        assert f"geometry_input={w}x{h} target={tw}x{th}".encode() in raw
        assert b"direct_fsr_dispatch_rc=0" in raw
        if mode=="bypass":
            assert b"model_dispatches=0 model_allocations=0" in raw
        else:
            assert b"late_owner_frame=0 actual_queue=1 reset_gated=1 retired=1" in raw
            assert b"owner_dispatch_transaction=1 provider_calls=1 restored=1" in raw
            assert b"host_restore_frame=0 sealed_before_record=1 replay_after_fsr=1 consumer_dispatch=1" in raw
            assert b"private_recovery_frame=0 native=0 game_reset=1 descriptor_reset_unchanged=1" in raw
        result_paths[mode]=Path(str(target)+("-bypass.f32" if mode=="bypass" else "-queued-upscale.f32"))
    baseline,off,on=[floats(result_paths[m],tw*th*4) for m in ("bypass","same-off","same-on")]
    max_off=max(abs(a-b) for a,b in zip(baseline,off))
    max_delta=max(abs(a-b) for a,b in zip(off,on))
    assert max_off<=2e-5,(tw,th,max_off)
    assert max_delta>2e-5,(tw,th,max_delta)
    row={"render":[w,h],"target":[tw,th],"pixels":tw*th,
         "bypass_off_max_abs":max_off,"off_on_max_abs":max_delta,
         "output_sha256":{m:hashlib.sha256(p.read_bytes()).hexdigest() for m,p in result_paths.items()}}
    receipt.append(row)
    print("PASS",json.dumps(row),flush=True)
(out/"geometry-receipt.json").write_text(json.dumps({"schema":1,"software_test":True,"game_route":False,
    "provider":"FSR 3.1.6","cases":receipt},indent=2))
print("PASS: nine real FSR WARP dispatches at requested output dimensions; odd render input admitted; off identity within frozen threshold; finite on delta")
