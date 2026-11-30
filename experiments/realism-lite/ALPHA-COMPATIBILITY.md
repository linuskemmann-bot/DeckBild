# Realism Alpha — upscaler-independent acceptance contract

This supersedes FSR-first integration priorities, not historical test results.
Realism is an original experimental enhancement, not NVIDIA DLSS 5.
The existing SDR/HDR D3D12 core and Vulkan tests remain reusable.

## Architecture
- A renderer-independent model and frame contract. No dependency on an upscaler
  name, selected DeckBild profile, OptiScaler, or frame generation.
- Preferred: native scene-color stage before UI and before upscaling or native
  AA, where a verified host can expose readable color and correctly aligned
  geometry. Native rendering is a first-class route.
- Existing FFX bridge is one optional adapter, not the core or a prerequisite.
  Other candidates: native engine integration, OptiScaler common DX12 boundary,
  and independently verified DX11/Vulkan hosts. Do not equate SDK presence
  with support for every renderer or game.
- Optional independent presentation-stage fallback for color-only enhancement
  must be separately labeled and validated. It cannot promise material,
  geometry, UI protection or native-frame temporal correctness without evidence.
  It is not yet a working fallback for the full model.
- Frame generation is optional; only process native frames where frame identity
  and ordering are known. With unknown order bypass the full model.
- Unknown resource state, color encoding, ownership, synchronization, mask
  semantics, or native-frame identity means bypass. No assumption from HDR flag
  or upscaler name. Do not overwrite game-owned resources.

## Common acceptance matrix
For every shared change, run the common shader and routing regressions.
For every supported adapter, also run its real integration regression.
Mark unsupported/untested paths explicitly rather than calling them complete.

| Mode | Current integration evidence |
|---|---|
| Native (no upscaler) | Open: independent host required |
| FSR 2.x/3.x/4.x | FFX adapter compiled; SDK descriptor handoff tested; actual processing open |
| XeSS | Open: common boundary or API adapter |
| DLSS | Open: compatible hardware and host adapter; native DLSS not available on Steam Deck AMD |
| Other upscalers / in-game TAAU | Open: verified host required |
| FG off / XeFG / FSR FG / LSFG | Ordering and real game tests open |

First alpha packaging must not require choosing FSR 4. Each advertised path
must have its own evidence; an experimental release can state exactly which
paths work, without implying unsupported ones are ready.
The acceptance tracker remains 5/8; milestone 6 now explicitly includes
independent native operation and the common adapter contract. Milestones 7/8:
reversible packaging and real game quality/performance comparison.
No actual game installation, gameplay claim, or change to stable DeckBild/Lab.
