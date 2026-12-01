# Downsample experiment after first physical Deck comparison

Physical 1280x800 benchmark: 4x downsample including reuse barriers median
1.4667 ms versus 2x 0.49063 ms; FP32 total 2.18116 vs 1.74158 ms.
The old timestamp combines reuse barriers, dispatch and sample transition.
Do not infer a proven bottleneck inside the shader from that number alone.

Fixed-offset variant retains row-major FP32 accumulation (precise), validates
all samples and preserves the invalid sentinel. No hardware linear sampling
shortcut because invalid texels must not be hidden. Compare 16 actual FP16
readback buffers (8 downsample + 8 downstream inference), including invalid
inputs, disabled, HDR not confirmed and mismatched extents. Opt-in only.
The diagnostic build adds two BOTTOM_OF_PIPE timestamps without additional
explicit barriers; these subintervals are diagnostic, not independent pure
dispatch timings. Default benchmark schema remains compatible; hardware
comparison and all production defaults remain unchanged.
