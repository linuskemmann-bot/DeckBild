"""Separate opt-in SDK motion test; never change frozen reference comparison."""
from pathlib import Path
import array,json,math,os,subprocess,sys
probe,payload,sdk,out,reference=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir()
env=os.environ.copy()
for key in ("DECKBILD_FSR_PHYSICAL_AMD","DECKBILD_TEST_HALF_IO","DECKBILD_TEST_PRIVATE_POOL",
            "DECKBILD_TEST_PRIVATE_RECOVERY","DECKBILD_TEST_TARGET_EXTENT"):
    env.pop(key,None)
env["DECKBILD_TEST_SDK_MOTION"]="1"
def data(path):
    v=array.array("f");v.frombytes(path.read_bytes())
    if sys.byteorder!="little":v.byteswap()
    assert len(v)==96*64*16 and all(math.isfinite(x) for x in v)
    return v
frames={}
for mode in ("bypass","same-off","same-on"):
    target=out/mode;log=out/f"{mode}.txt"
    args=[str(probe),"exec",str(log),str(payload/"direct-fsr.exe"),
          str(payload/"data/frame"),str(payload/"data/weights.f32" if mode!="bypass" else out/"absent-weights.f32"),
          str(target),"96","64","1","pooled","1","4","guard-compact-texture-queued",
          str(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
    r=subprocess.run(args,cwd=payload,env=env,capture_output=True,timeout=240)
    raw=log.read_bytes()
    if r.returncode or b"probe_child_exit=0" not in raw:
        raise RuntimeError(raw.decode("utf-8","replace")[-6000:])
    assert b"available_provider=3.1.6 id=17700776140660019206" in raw
    assert b"physical_amd_requested=0" in raw and b"sequence_contexts=1 completed_frames=6" in raw
    frames[mode]=[]
    for i in range(6):
        reset=int(i in (0,3))
        if mode!="bypass":
            assert f"alpha_sdk_motion_frame={i} raw_history=1 explicit_owner=1".encode() in raw
            assert f"late_owner_frame={i} actual_queue=1 reset_gated=1 retired=1".encode() in raw
            assert f"same_list_fsr=1 frame={i} reset={reset}".encode() in raw
        path=Path(f"{target}-{i}-"+("bypass" if mode=="bypass" else "queued-upscale")+".f32")
        if mode!="same-on":
            assert path.read_bytes()==(reference/path.name).read_bytes(),path.name
        frames[mode].append(data(path))
receipt=[]
for i in range(6):
    a,b,c=[frames[m][i] for m in ("bypass","same-off","same-on")]
    off=max(abs(x-y) for x,y in zip(a,b));delta=max(abs(x-y) for x,y in zip(b,c))
    assert off<=2e-5 and delta>2e-5,(i,off,delta)
    receipt.append({"frame":i,"off_max_abs":off,"on_max_abs":delta})
(out/"sdk-motion-receipt.json").write_text(json.dumps({"software_test":True,"actual_game_route":False,
    "nonzero_jitter_gpu_qualified":False,"frames":receipt},indent=2))
print("PASS: 18 separate SDK motion FSR frames, exact original bypass/off, finite active correction")
