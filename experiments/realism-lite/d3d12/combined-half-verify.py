"""Actual signed AMD FSR WARP, combined typed half inputs and exact alpha entry.
No physical AMD or actual game route claim.
"""
from pathlib import Path
import array,json,math,os,subprocess,sys
probe,payload,sdk,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir()
env=os.environ.copy()
for key in ("DECKBILD_FSR_PHYSICAL_AMD","DECKBILD_TEST_PRIVATE_POOL",
            "DECKBILD_TEST_PRIVATE_RECOVERY","DECKBILD_TEST_TARGET_EXTENT"):
    env.pop(key,None)
env["DECKBILD_TEST_HALF_IO"]="1"
frames={}
for mode in ("bypass","same-off","same-on","pooled-on"):
    route="same-on" if mode=="pooled-on" else mode
    run_env=env.copy()
    if mode=="pooled-on":run_env.update(DECKBILD_TEST_PRIVATE_RECOVERY="1",DECKBILD_TEST_PRIVATE_POOL="1")
    target=out/mode;log=out/f"{mode}.txt"
    args=[str(probe),"exec",str(log),str(payload/"half-io-fsr.exe"),
          str(payload/"data/frame"),str(payload/"data/weights.f32" if route!="bypass" else out/"absent-weights.f32"),
          str(target),"96","64","1","pooled","1","4","guard-compact-texture-queued",
          str(sdk/"amd_fidelityfx_loader_dx12.dll"),route,"6"]
    r=subprocess.run(args,cwd=payload,env=run_env,capture_output=True,timeout=240)
    raw=log.read_bytes()
    if r.returncode or b"probe_child_exit=0" not in raw:
        raise RuntimeError(raw.decode("utf-8","replace")[-6000:])
    assert b"available_provider=3.1.6 id=17700776140660019206" in raw
    assert b"physical_amd_requested=0" in raw
    assert b"typed_color_format=10 typed_motion_format=34" in raw
    assert b"sequence_contexts=1 completed_frames=6" in raw
    if route!="bypass":
        assert raw.count(b"half_io_default_denied=1")==6
        assert raw.count(b"rejected_perceptual=1 stale_descriptors_denied=1 untouched=1")==6
        assert raw.count(b"exactly_one_provider=1 corrected_descriptor=1 restored=1")==6
    if route!="bypass":assert raw.count(b"history_copies=1 provider_excluded=1")==6
    frames[mode]=[]
    for i in range(6):
        reset=int(i in (0,3))
        if route=="bypass":
            assert f"bypass_frame={i} reset={reset} fence={i+1} model_dispatches=0 model_allocations=0".encode() in raw
        else:
            assert f"late_owner_frame={i} actual_queue=1 reset_gated=1 retired=1".encode() in raw
            assert f"host_restore_frame={i} sealed_before_record=1 replay_after_fsr=1 consumer_dispatch=1".encode() in raw
            assert f"alpha_context_frame={i} exact_epoch=1 stale_epoch_denied=1 retired=1 revoked={int(i==5)}".encode() in raw
            if mode=="pooled-on":
                assert f"alpha_pool_frame={i} scratch_reuses={i} history_reuses={max(0,i-1)} game_reset={reset}".encode() in raw
        path=Path(f"{target}-{i}-"+("bypass" if route=="bypass" else "queued-upscale")+".f32")
        data=array.array("f");data.frombytes(path.read_bytes())
        if sys.byteorder!="little":data.byteswap()
        assert len(data)==96*64*16 and all(math.isfinite(x) for x in data)
        frames[mode].append(data)
receipt=[]
for i in range(6):
    a,b,c,d=[frames[m][i] for m in ("bypass","same-off","same-on","pooled-on")]
    off=max(abs(x-y) for x,y in zip(a,b))
    delta=max(abs(x-y) for x,y in zip(b,c))
    pooled_delta=max(abs(x-y) for x,y in zip(b,d))
    assert off<=2e-5,(i,off)
    assert delta>2e-5 and pooled_delta>2e-5,(i,delta,pooled_delta)
    receipt.append({"frame":i,"reset":i in (0,3),"off_max_abs":off,"on_max_abs":delta,
                    "pooled_on_max_abs":pooled_delta})
(out/"half-io-receipt.json").write_text(json.dumps({
    "color_format":"DXGI_FORMAT_R16G16B16A16_FLOAT",
    "motion_format":"DXGI_FORMAT_R16G16_FLOAT",
    "corrected_color":"DXGI_FORMAT_R32G32B32A32_FLOAT",
    "software_test":True,"game_route":False,"frames":receipt},indent=2))
print("PASS: 24 actual FSR half-color/half-motion frames, off parity, active correction, independent history restart, bounded private pool")
