"""Verify the explicit FP16 motion route on actual FSR, preserving original input semantics."""
from pathlib import Path
import array,hashlib,json,math,os,subprocess,sys
probe,payload,sdk,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir()
env=os.environ.copy()
for key in ("DECKBILD_FSR_PHYSICAL_AMD","DECKBILD_TEST_TARGET_EXTENT",
            "DECKBILD_TEST_PRIVATE_POOL","DECKBILD_TEST_PRIVATE_RECOVERY"):
    env.pop(key,None)
env["DECKBILD_TEST_HALF_MOTION"]="1"
frames={}
for mode in ("bypass","same-off","same-on"):
    target=out/mode;log=out/f"{mode}.txt"
    args=[str(probe),"exec",str(log),str(payload/"half-motion-fsr.exe"),
          str(payload/"data/frame"),str(payload/"data/weights.f32" if mode!="bypass" else out/"absent-weights.f32"),
          str(target),"96","64","1","pooled","1","4","guard-compact-texture-queued",
          str(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
    r=subprocess.run(args,cwd=payload,env=env,capture_output=True,timeout=180)
    raw=log.read_bytes()
    if r.returncode or b"probe_child_exit=0" not in raw:
        raise RuntimeError(raw.decode("utf-8","replace")[-6000:])
    assert b"available_provider=3.1.6 id=17700776140660019206" in raw
    assert b"physical_amd_requested=0" in raw
    assert b"typed_motion_format=34" in raw
    assert b"sequence_contexts=1 completed_frames=6" in raw
    if mode!="bypass":
        assert raw.count(b"half_motion_default_denied=1")==6
        assert raw.count(b"owner_dispatch_transaction=1 provider_calls=1 restored=1")==6
    frames[mode]=[]
    for i in range(6):
        reset=int(i in (0,3))
        if mode=="bypass":
            assert f"bypass_frame={i} reset={reset} fence={i+1} model_dispatches=0 model_allocations=0".encode() in raw
        else:
            assert f"late_owner_frame={i} actual_queue=1 reset_gated=1 retired=1".encode() in raw
            assert f"host_restore_frame={i} sealed_before_record=1 replay_after_fsr=1 consumer_dispatch=1".encode() in raw
        path=Path(f"{target}-{i}-"+("bypass" if mode=="bypass" else "queued-upscale")+".f32")
        data=array.array("f");data.frombytes(path.read_bytes())
        if sys.byteorder!="little":data.byteswap()
        assert len(data)==96*64*64//4 and all(math.isfinite(x) for x in data)
        frames[mode].append(data)
receipt=[]
for i in range(6):
    a,b,c=[frames[m][i] for m in ("bypass","same-off","same-on")]
    off=max(abs(x-y) for x,y in zip(a,b))
    delta=max(abs(x-y) for x,y in zip(b,c))
    assert off<=2e-5,(i,off)
    assert delta>2e-5,(i,delta)
    receipt.append({"frame":i,"reset":i in (0,3),"off_max_abs":off,"on_max_abs":delta})
(out/"half-motion-receipt.json").write_text(json.dumps({
    "motion_format":"DXGI_FORMAT_R16G16_FLOAT","software_test":True,"game_route":False,
    "frames":receipt},indent=2))
print("PASS: 18 FSR frames using actual RG16_FLOAT motion, including four non-reset frames per mode; default denial and parity verified")
