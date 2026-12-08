"""Paired, repeated *fixture* benchmark for unchanged FP32 model/ABI.
No game activation, raw game capture or production timing-budget override.
Run from the existing fixture working directory with pinned compiled executables.
"""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import tempfile
from pathlib import Path

PROFILES = {"800p": (853, 533, 1280, 800),
            "glasses": (747, 720, 1120, 1080), "900p": (1067, 600, 1600, 900)}
WARMUP = 4
SAMPLES = 20
FRAMES = WARMUP + SAMPLES
ORDER = (("reference", "candidate"), ("candidate", "reference"))
TIMING = ("model_ms", "fsr_ms", "cost_ms", "model_plus_fsr_ms")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def summary(values):
    require(len(values) >= SAMPLES and all(math.isfinite(x) and x > 0 for x in values),
            "insufficient or invalid warm samples")
    ordered = sorted(values)
    return {"count": len(values), "median_ms": statistics.median(values),
            "p95_ms": ordered[math.ceil(0.95 * len(ordered)) - 1],
            "min_ms": ordered[0], "max_ms": ordered[-1]}


def fields(line):
    tokens = [x.split("=", 1) for x in line.split()]
    require(all(len(x) == 2 and x[0] and x[1] for x in tokens), "malformed fields")
    result = dict(tokens)
    require(len(result) == len(tokens), "duplicate fields")
    return result


def parse_log(log, dims, physical=False):
    require(log.count("ALPHA_SEQUENCE_PASS mode=on frames=24 fixture_only=1 runtime_approved=0") == 1,
            "missing or repeated completion marker")
    adapters = re.findall(r"^adapter_vendor=(\d+) adapter_device=(\d+) physical_amd_requested=([01])\s*$",
                          log, re.M)
    require(len(adapters) == 1, "adapter identity")
    vendor, device, requested = map(int, adapters[0])
    require(requested == int(physical) and (vendor == 0x1002 if physical else vendor == 0x1414),
            "wrong adapter or software fallback")
    data = [fields(line) for line in re.findall(r"^ALPHA_FRAME (.+)$", log, re.M)]
    require(len(data) == FRAMES, "missing or extra frames")
    result = []
    for i, d in enumerate(data):
        require(d["mode"] == "on" and int(d["frame"]) == i and int(d["cost_frame"]) == i,
                "frame order or stale cost")
        require(d["reset"] == str(int(i in (0, 2))), "reset pattern")
        require(d["render"] == f"{dims[0]}x{dims[1]}" and d["output"] == f"{dims[2]}x{dims[3]}",
                "profile identity")
        require(d["native_formats"] == "10,19,34,10" and d["motion_flags"] == "37",
                "feature contract")
        require(all(d[k] == "1" for k in ("retired", "provider_calls", "model_recorded",
                    "alpha_restored", "model_initialized", "cost_valid")), "inactive or unretired frame")
        require(int(d["scratch_reuses"]) >= max(0, i - 1), "scratch not warm")
        t = {k: float(d[k]) for k in TIMING[:3]}
        require(all(math.isfinite(v) and v > 0 for v in t.values()), "invalid GPU timing")
        t["model_plus_fsr_ms"] = t["model_ms"] + t["fsr_ms"]
        result.append(t)
    return {"vendor": vendor, "device": device, "physical_amd_requested": bool(requested)}, result


def hash_frames(prefix, dims):
    # Synthetic fixture output only. Do not retain raw frames in the receipt.
    import numpy as np
    result = []
    for i in range(FRAMES):
        path = prefix.parent / f"{prefix.name}-{i}.f32"
        require(path.stat().st_size == dims[2] * dims[3] * 16, "frame extent")
        a = np.fromfile(path, dtype="<f4").reshape(-1, 4)
        require(np.isfinite(a).all() and np.any(a[:, :3] > 0), "invalid or empty frame")
        result.append(sha(path))
        path.unlink()
    return result


def aggregate(blocks):
    require(len(blocks) == 4, "four paired runs required")
    require([(r["block"], r["variant"]) for r in blocks] ==
            [(i, label) for i, order in enumerate(ORDER) for label in order], "counterbalanced order")
    first = blocks[0]
    for r in blocks:
        require(r["adapter"] == first["adapter"], "adapter changed between runs")
        require(len(r["frames"]) == FRAMES and len(r["output_hashes"]) == FRAMES,
                "incomplete run")
        require(r["output_hashes"] == first["output_hashes"], "full-frame parity failed")
    out = {}
    for label in ("reference", "candidate"):
        runs = [r for r in blocks if r["variant"] == label]
        out[label] = {"first_frame_per_process": [r["frames"][0] for r in runs],
                      "warmup_frames_per_run": WARMUP,
                      "per_block": [{k: summary([x[k] for x in r["frames"][WARMUP:]])
                                     for k in TIMING} for r in runs],
                      "pooled": {k: summary([x[k] for r in runs for x in r["frames"][WARMUP:]])
                                 for k in TIMING}}
    return out


def execute(args):
    dims = PROFILES[args.profile]
    paths = {label: Path(getattr(args, label)).resolve() for label in ("reference", "candidate")}
    loader = Path(args.loader).resolve()
    for path in (*paths.values(), loader):
        require(path.is_file() and not path.is_symlink(), "missing fixture or SDK loader")
    pins = {"reference": args.reference_sha256, "candidate": args.candidate_sha256,
            "loader": args.loader_sha256}
    for key, path in {**paths, "loader": loader}.items():
        require(re.fullmatch(r"[a-f0-9]{64}", pins[key]) and sha(path) == pins[key],
                "input digest mismatch: " + key)
    env = dict(os.environ)
    env.pop("DECKBILD_FSR_PHYSICAL_AMD", None)
    if args.physical_amd:
        env["DECKBILD_FSR_PHYSICAL_AMD"] = "1"
    output = Path(args.output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    report = {"schema": "deckbild-v2-warm-fixture-v1", "status": "pending", "profile": args.profile,
              "render": list(dims[:2]), "output": list(dims[2:]), "input_sha256": pins,
              "fixture_only": True, "game_benchmark": False, "runtime_approved": False,
              "physical_game_approved": False, "physical_hardware_attested": False,
              "timing_scope": "GPU model and provider timestamps; not end-to-end gameplay",
              "first_frame_scope": "first frame of each new process; not guaranteed cold driver cache",
              "conditions": {"power_profile": None, "temperature_c": None, "clocks_mhz": None,
                             "concurrent_gpu_load": None},
              "warmup": WARMUP, "samples_per_run": SAMPLES, "runs": []}
    def save():
        (output / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    save()
    try:
        for i, order in enumerate(ORDER):
            for label in order:
                with tempfile.TemporaryDirectory(prefix="deckbild-warm-") as tmp:
                    prefix = Path(tmp) / "frame"
                    cmd = [str(paths[label]), str(loader), str(prefix), *map(str, dims), "on", str(FRAMES)]
                    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=600)
                    # Keep logs for review, no frame content.
                    (output / f"block-{i}-{label}.log").write_text(p.stdout + "\n" + p.stderr)
                    require(p.returncode == 0, "fixture failed: " + label)
                    adapter, frames = parse_log(p.stdout, dims, args.physical_amd)
                    hashes = hash_frames(prefix, dims)
                    report["runs"].append({"block": i, "variant": label, "adapter": adapter,
                                          "frames": frames, "output_hashes": hashes})
                    save()
        report["summary"] = aggregate(report["runs"])
        report["status"] = "passed"
        save()
        print("V2_WARM_FIXTURE_PASS", FRAMES, 2 * SAMPLES, "per_variant", flush=True)
    except Exception as e:
        report["status"] = "failed"
        report["failure"] = str(e)
        save()
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("reference", "candidate", "loader"):
        p.add_argument("--" + key, required=True)
        p.add_argument("--" + key + "-sha256", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--profile", choices=PROFILES, required=True)
    p.add_argument("--physical-amd", action="store_true", help="explicit isolated AMD fixture, not device attestation")
    execute(p.parse_args())


if __name__ == "__main__":
    main()
