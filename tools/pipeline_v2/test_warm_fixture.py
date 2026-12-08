import copy
import math
import unittest
from warm_fixture import FRAMES, WARMUP, SAMPLES, ORDER, PROFILES, TIMING, parse_log, aggregate, summary


def log(vendor=5140, requested=0):
    lines = [f"adapter_vendor={vendor} adapter_device=140 physical_amd_requested={requested}"]
    for i in range(FRAMES):
        lines.append(f"ALPHA_FRAME mode=on frame={i} reset={int(i in (0,2))} "
                     "native_formats=10,19,34,10 motion_flags=37 render=853x533 output=1280x800 "
                     "model_ms=1.5 fsr_ms=2.5 cost_ms=1.4 "
                     f"scratch_reuses={i} retired=1 provider_calls=1 model_recorded=1 "
                     f"alpha_restored=1 model_initialized=1 cost_valid=1 cost_frame={i}")
    lines.append("ALPHA_SEQUENCE_PASS mode=on frames=24 fixture_only=1 runtime_approved=0")
    return "\n".join(lines)


def runs():
    a, f = parse_log(log(), PROFILES["800p"])
    return [{"block": i, "variant": v, "adapter": a.copy(), "frames": copy.deepcopy(f),
             "output_hashes": ["a" * 64] * FRAMES} for i, order in enumerate(ORDER) for v in order]


class WarmFixtureTests(unittest.TestCase):
    def test_summary_nearest_rank(self):
        self.assertEqual(summary(list(range(1,21)))["p95_ms"], 19)
        self.assertEqual(summary(list(range(1,21)))["median_ms"], 10.5)
    def test_invalid_sample_count_and_values(self):
        for x in ([1.] * 19, [1.] * 19 + [math.nan], [1.] * 19 + [0.]):
            with self.assertRaises(ValueError):
                summary(x)
    def test_valid_sequence(self):
        a, f = parse_log(log(), PROFILES["800p"])
        self.assertEqual(len(f), 24)
        self.assertEqual(f[0]["model_plus_fsr_ms"], 4.)
        self.assertFalse(a["physical_amd_requested"])
    def test_explicit_amd_not_warp(self):
        parse_log(log(4098,1), PROFILES["800p"], True)
        with self.assertRaises(ValueError):
            parse_log(log(), PROFILES["800p"], True)
    def test_reject_stale_timing(self):
        with self.assertRaises(ValueError):
            parse_log(log().replace("cost_frame=12", "cost_frame=11"), PROFILES["800p"])
    def test_reject_nonfinite(self):
        with self.assertRaises(ValueError):
            parse_log(log().replace("cost_ms=1.4", "cost_ms=nan", 1), PROFILES["800p"])
    def test_reject_inactive(self):
        with self.assertRaises(ValueError):
            parse_log(log().replace("model_recorded=1", "model_recorded=0", 1), PROFILES["800p"])
    def test_reject_wrong_profile(self):
        with self.assertRaises(ValueError):
            parse_log(log(), PROFILES["900p"])
    def test_reject_incomplete(self):
        with self.assertRaises(ValueError):
            parse_log(log().replace("frames=24", "frames=3"), PROFILES["800p"])
    def test_counterbalanced_summary_excludes_warmup(self):
        data = runs()
        for r in data:
            for x in r["frames"][:WARMUP]:
                x["model_ms"] = 1000.
        s = aggregate(data)
        self.assertEqual(s["reference"]["pooled"]["model_ms"]["count"], 40)
        self.assertEqual(s["reference"]["pooled"]["model_ms"]["p95_ms"], 1.5)
        self.assertEqual(s["candidate"]["first_frame_per_process"][0]["model_ms"], 1000.)
    def test_reject_parity_and_adapter_and_order(self):
        for mutate in (lambda r: r[1]["output_hashes"].__setitem__(7,"b"*64),
                       lambda r: r[1]["adapter"].__setitem__("device",0),
                       lambda r: r.reverse()):
            r = runs()
            mutate(r)
            with self.assertRaises(ValueError):
                aggregate(r)


if __name__ == "__main__":
    unittest.main()
