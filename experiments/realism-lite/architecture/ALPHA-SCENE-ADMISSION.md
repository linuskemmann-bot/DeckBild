# Alpha scene descriptor and history admission

Pinned SDK FfxApiCreateContextUpscaleFlags / FfxApiDispatchFsrUpscaleFlags distinguish linear input, nonlinear perceptual (sRGB/PQ), and debug output. Our existing compose pipeline is linear-only. Reject unsupported and unknown flags instead of passing them into a linear model. Explicit owner encoding and motion evidence remains mandatory. This does not resolve game color primaries or jitter sign.

Validate typed physical resource dimensions, samples, mip count, flags and required SDK usage before private history allocation; output must be a known RGBA float UAV. Additional SDK usage hints are permitted. Snapshot keeps actual dispatch flags, output dimensions and camera jitter metadata. A change of color/depth/motion/exposure context convention or output extent invalidates reuse; explicit model-local recovery may restart, but never changes the game's FSR reset bit. Preserve exact original descriptor for denied operations.

Tests: actual WARP alpha seam, negative PQ/sRGB/debug/descriptor mismatch checks, prior HDR context change on contiguous non-reset frames, full 24-frame original comparison. All changes remain research only, no game admission, no new production package.
