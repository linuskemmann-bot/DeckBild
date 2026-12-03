"""Actual FSR dynamic-resolution sequence with fixed target; WARP only."""
from pathlib import Path
import array,json,math,os,subprocess,sys
probe,payload,sdk,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir()
dims=[(96,64),(80,64),(80,56),(96,64),(96,64),(80,64)]
def resample(src,dst,w,h,channels):
    data=array.array("f");data.frombytes(src.read_bytes())
    if sys.byteorder!="little":data.byteswap()
    assert len(data)==96*64*channels
    result=array.array("f")
    for y in range(h):
        for x in range(w):
            i=(y*64//h*96+x*96//w)*channels
            result.extend(data[i:i+channels])
    if sys.byteorder!="little":result.byteswap()
    dst.write_bytes(result.tobytes())
for i,(w,h) in enumerate(dims):
    for suffix,n in (("color",4),("depth",1),("motion",2),("old-color",4),("old-depth",1)):
        # The pinned six-frame fixture ships explicit old color/depth only
        # for the first frame; later frames normally use retained GPU history.
        # At a geometry change the external preflight needs a same-size
        # synthetic prior. The actual owner uses its independently copied
        # history, never these resampled preflight resources.
        source=f"frame-{i}-{suffix}.f32"
        if i and suffix.startswith("old-"):
            source=f"frame-{i-1}-{suffix[4:]}.f32"
        resample(payload/"data"/source,out/f"frame-{i}-{suffix}.f32",w,h,n)
env=os.environ.copy()
for key in ("DECKBILD_FSR_PHYSICAL_AMD","DECKBILD_TEST_HALF_IO","DECKBILD_TEST_PRIVATE_POOL","DECKBILD_TEST_PRIVATE_RECOVERY"):
    env.pop(key,None)
frames={}
for mode in ("bypass","same-off","same-on"):
    target=out/mode;log=out/f"{mode}.txt"
    args=[str(probe),"exec",str(log),str(payload/"dynamic-fsr.exe"),
          str(out/"frame"),str(payload/"data/weights.f32" if mode!="bypass" else out/"absent-weights.f32"),
          str(target),"96","64","1","pooled","1","4","guard-compact-texture-queued",
          str(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
    r=subprocess.run(args,cwd=payload,env=env,capture_output=True,timeout=240)
    raw=log.read_bytes()
    if r.returncode or b"probe_child_exit=0" not in raw:
        raise RuntimeError(raw.decode("utf-8","replace")[-6000:])
    assert b"available_provider=3.1.6 id=17700776140660019206" in raw
    assert b"physical_amd_requested=0" in raw
    assert b"sequence_contexts=1 completed_frames=6" in raw
    assert raw.count(b"create_rc=0")==1
    if mode!="bypass":
        assert raw.count(b"dynamic_history_restart_required=1")==3
        assert raw.count(b"exactly_one_provider=1 corrected_descriptor=1 restored=1")==6
    frames[mode]=[]
    for i,(w,h) in enumerate(dims):
        assert f"dynamic_frame={i} render={w}x{h} target=192x128 changed={int(i>0 and dims[i]!=dims[i-1])}".encode() in raw
        reset=int(i in (0,3))
        if mode!="bypass":
            assert f"owned_history_frame={i} private_copy=1 recycled_engine_inputs=1 retired=1 reset={reset}".encode() in raw
        path=Path(f"{target}-{i}-"+("bypass" if mode=="bypass" else "queued-upscale")+".f32")
        data=array.array("f");data.frombytes(path.read_bytes())
        if sys.byteorder!="little":data.byteswap()
        assert len(data)==192*128*4 and all(math.isfinite(x) for x in data)
        frames[mode].append(data)
receipt=[]
for i,(w,h) in enumerate(dims):
    a,b,c=[frames[m][i] for m in ("bypass","same-off","same-on")]
    off=max(abs(x-y) for x,y in zip(a,b));delta=max(abs(x-y) for x,y in zip(b,c))
    assert off<=2e-5,(i,off)
    assert delta>2e-5,(i,delta)
    receipt.append({"frame":i,"render":[w,h],"target":[192,128],"game_reset":i in (0,3),"off_max_abs":off,"on_max_abs":delta})
(out/"dynamic-receipt.json").write_text(json.dumps({"software_test":True,"game_route":False,"context_count":1,"frames":receipt},indent=2))
print("PASS: 18 actual FSR frames across changing render extents, fixed output, one context per mode, private history recovery and unchanged game resets")
