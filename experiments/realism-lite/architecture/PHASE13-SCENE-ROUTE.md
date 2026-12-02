# Phase 13 scene route — isolated evidence, not runtime approval

## Confirmed on software D3D12
The frozen blend-0.125 model is unchanged (SHA256 02037681689532012d4ccd9a0f5d1679b1bf4630834335c6243a236cffdc289e). [WARP receipt](PHASE13-TEXTURE-RECEIPT.json) establishes that the existing bounded scene-linear composition can directly write a distinct RGBA32F UAV texture, transition it to non-pixel shader read, and feed a stand-in compute consumer on the same owned command list. Two fixtures (32x24 and 31x23, fractional motion/reset) verify exact texture-versus-buffer output, off and invalid-exposure paths, unchanged original texture and alpha, 1052 guard pixels and 427 changed eligible linear pixels. The fixture keeps both outputs for comparison and is not a production memory measurement. The direct texture is intended to replace, not duplicate, the old linear buffer in a future implementation.

The SDK resource descriptor is constructed from the actual typed texture with the SDK helper. A local candidate descriptor changes color only; the original descriptor is unchanged. **No actual FFX dispatch, game-list injection, replacement or submission is performed.** The stand-in reads the corrected resource on the fixture's separate owned list, not the original game's list. The consumer must see a real compute-read resource at the correct point; a descriptor alone proves neither its state nor lifetime.

## Pre-evaluation observation
Pinned OptiScaler source 90d9568d576d93ebb2d6c1c207596d21e9900651 has an FFX input path before NVSDK_NGX_D3D12_EvaluateFeature. New metadata-only observation at this exact anchor is restricted by the existing Witcher 3/inspect opt-in, throttled to five seconds, does not alter inputs or perform GPU work. It records declared read states, exact input formats, dimensions, raw pointer distinctness (not canonical identity), motion scale validity, reset and extension chain status. `shape_candidate=1` is only a provisional descriptor match, never a permission to execute. The record explicitly states actual state, ownership, history and pre-UI verification remain false.

## Remaining integration gates
- Inspect actual game input descriptors and FG status; allow no active route if unsupported. Real games may use FP16 or different depth/motion formats: no silent reinterpretation.
- Prove producer/consumer ordering on the host's actual queue and allocate/retain dedicated list, allocator, texture, history and PSOs through the actual fence. Preserve the original descriptor and bypass on missing evidence or lifecycle change. No arbitrary game-list insertion or unverified state restoration.
- Prove current and previous frame identity, native frame vs generated frame, exposure, signed motion/jitter conventions, depth mapping and HUD-free scene input. The FFX descriptor and raw pointers do not prove these.
- Verify typed output acceptance by actual selected upstream backend and exact downstream result; start with FG off. Do not equate the old spatial presentation preview with this model.
- Require physical AMD/SteamOS benchmark and full route P95/memory budget. Isolated software parity is not sufficient. No runtime release or production update.

