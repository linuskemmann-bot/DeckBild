# FSR camera descriptor normalization

References (exact pinned source):
- AMD FSR SDK commit 7539ae8b6568ad29ed78a753404351daf3b5cca7, Kits/FidelityFX/upscalers/fsr3/internal/ffx_fsr3upscaler.cpp: setupDeviceDepthToViewSpaceDepthParams sorts near/far, then uses inverted/infinite flags; dispatch uses 1.0 when viewSpaceToMetersFactor is not positive.
- OptiScaler commit 90d9568d576d93ebb2d6c1c207596d21e9900651, OptiScaler/upscalers/fsr31/FSR31Feature_Dx12.cpp: reversed-depth fallback assigns cameraFar=near, cameraNear=far; missing viewSpaceToMetersFactor falls back to 0.

Normalize positive finite distinct planes independently of order; accept finite zero factor as SDK unit default, reject negative or nonfinite factors and degenerate/overflowing geometry. Infinite mode still requires two distinct positive finite supplied planes, then uses existing idealized infinite Frustum (not claiming bit-identical SDK epsilon constants). No change to owner evidence, projection proof, original provider descriptor fields, or fallback. This does not establish that the game's physical units equal meters. Actual game admission remains false.

CI tests pure normalization and reruns the exact WARP alpha dispatch fixture with alternating near/far ordering and zero factor. Baseline parity, fallback and owner binding replay must still pass. No device activation/release.
