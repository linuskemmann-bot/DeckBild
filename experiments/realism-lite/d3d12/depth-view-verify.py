"""Actual signed AMD FSR WARP on a real single-plane typeless depth resource."""
from pathlib import Path
import array,json,math,os,subprocess,sys
probe,payload,sdk,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir()
env=os.environ.copy()
for key in ("DECKBILD_FSR_PHYSICAL_AMD","DECKBILD_TEST_HALF_IO","DECKBILD_TEST_PRIVATE_POOL","DECKBILD_TEST_PRIVATE_RECOVERY"):
    env.pop(key,None)
frames={}
for mode in ("bypass","same-off","same-on"):
    target=out/mode;log=out/f"{mode}.txt"
    args=[str(probe),"exec",str(log),str(payload/"depth-view-fsr.exe"),
          str(payload/"data/frame"),str(payload/"data/weights.f32" if mode!="bypass" else out/"absent-weights.f32"),
          str(target),"96","64","1","pooled","1","4","guard-compact-texture-queued",
          str(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
    r=subprocess.run(args,cwd=payload,env=env,capture_output=True,timeout=240)
    raw=log.read_bytes()
    if r.returncode or b"probe_child_exit=0" not in raw:
        raise RuntimeError(raw.decode("utf-8","replace")[-6000:])
    assert b"available_provider=3.1.6 id=17700776140660019206" in raw
    assert b"physical_amd_requested=0" in raw
    assert b"sequence_contexts=1 completed_frames=6" in raw
    assert raw.count(b"typeless_depth=39 shader_view=41")==6
    if mode!="bypass":
        assert raw.count(b"typed_depth_default_denied=1")==6
        assert raw.count(b"actual_barriers=1 missing_denied=1 stale_denied=1 consumed=1")==6
        assert raw.count(b"exactly_one_provider=1 corrected_descriptor=1 restored=1")==6
    frames[mode]=[]
    for i in range(6):
        path=Path(f"{target}-{i}-"+("bypass" if mode=="bypass" else "queued-upscale")+".f32")
        data=array.array("f");data.frombytes(path.read_bytes())
        if sys.byteorder!="little":data.byteswap()
        assert len(data)==96*64*16 and all(math.isfinite(x) for x in data)
        frames[mode].append(data)
receipt=[]
for i in range(6):
    a,b,c=[frames[m][i] for m in ("bypass","same-off","same-on")]
    off=max(abs(x-y) for x,y in zip(a,b));delta=max(abs(x-y) for x,y in zip(b,c))
    assert off<=2e-5,(i,off)
    assert delta>2e-5,(i,delta)
    receipt.append({"frame":i,"off_max_abs":off,"on_max_abs":delta})
(out/"depth-view-receipt.json").write_text(json.dumps({"depth_resource":"R32_TYPELESS","depth_srv":"R32_FLOAT","private_history":"R32_FLOAT","software_test":True,"game_route":False,"frames":receipt},indent=2))
print("PASS: 18 actual FSR typeless depth frames, explicit typed view, same original FFX descriptor, finite correction and off parity")
