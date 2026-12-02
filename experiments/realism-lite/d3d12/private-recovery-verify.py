"""Exercise true FSR dispatch with deliberate gaps in model-native IDs.
The ordinary test remains bit-exact to the frozen reference. This second
pass tests the explicit recovery route; no game enablement or hardware claims.
"""
import os,subprocess,sys,struct,math
from pathlib import Path
probe,payload,sdk,baseline,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
out.mkdir()
env=os.environ.copy()
env.pop("DECKBILD_FSR_PHYSICAL_AMD",None)
env["DECKBILD_TEST_PRIVATE_RECOVERY"]="1"
frames={}
for pooled in (False,True):
    env["DECKBILD_TEST_PRIVATE_POOL"]="1" if pooled else "0"
    for mode in ("same-off","same-on"):
        target=out/(("pool-" if pooled else "")+mode)
        log=target.with_suffix(".txt")
        args=[str(probe),"exec",str(log),str(payload/"direct-fsr.exe"),str(payload/"data/frame"),
              str(payload/"data/weights.f32"),str(target),"96","64","1","pooled","1","4",
              "guard-compact-texture-queued",str(sdk/"amd_fidelityfx_loader_dx12.dll"),mode,"6"]
        result=subprocess.run(args,cwd=payload,env=env,capture_output=True,timeout=180)
        raw=log.read_bytes()
        if result.returncode or b"probe_child_exit=0" not in raw:
            raise RuntimeError(raw.decode("utf-8","replace")[-4000:])
        assert b"available_provider=3.1.6 id=17700776140660019206" in raw
        assert b"sequence_contexts=1 completed_frames=6" in raw
        frames[pooled,mode]=[]
        for i in range(6):
            reset=int(i in (0,3))
            marker=f"private_recovery_frame={i} native={i*2} game_reset={reset} descriptor_reset_unchanged=1"
            assert marker.encode() in raw
            assert f"late_owner_frame={i} actual_queue=1 reset_gated=1 retired=1".encode() in raw
            assert f"host_restore_frame={i} sealed_before_record=1 replay_after_fsr=1 consumer_dispatch=1".encode() in raw
            data=Path(f"{target}-{i}-queued-upscale.f32").read_bytes()
            assert len(data)==96*64*64
            if mode=="same-off":
                assert data==(baseline/f"same-off-{i}-queued-upscale.f32").read_bytes()
            if pooled:
                assert f"private_pool_frame={i} scratch_reuses={i} history_reuses={max(0,i-1)}".encode() in raw
                assert data==(out/f"{mode}-{i}-queued-upscale.f32").read_bytes()
            values=struct.unpack("<"+"f"*(len(data)//4),data)
            assert all(math.isfinite(x) for x in values)
            frames[pooled,mode].append(values)
for pooled in (False,True):
    for i in range(6):
        assert any(abs(x-y)>2e-5 for x,y in zip(frames[pooled,"same-off"][i],frames[pooled,"same-on"][i]))
print("PASS: 24 actual FSR frames with private restart, original game resets preserved, exact off and pooled/unpooled parity, finite corrected delta; five scratch and four history reuses per sequence")
