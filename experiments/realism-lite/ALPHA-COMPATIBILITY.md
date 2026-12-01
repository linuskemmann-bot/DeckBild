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
- **One primary host: extended OptiScaler.** Keep the renderer-neutral core
  independent; ship it inside the same OptiScaler-based host for DeckBild.
  The existing FFX bridge is one optional input route, not a prerequisite.
  Reuse common NGX/FFX/XeSS boundaries where their actual resource contracts
  permit. Native without any upscaler API requires a separate host entry point.
  Do not require ReShade or a second injected graphics modification.
  Do not equate SDK presence with support for every renderer or game.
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
| Native (no upscaler) | Independent D3D12 test path passed; actual OptiScaler-native entry point open |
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

## Host decision — 2026-11-30
User direction: prefer one OptiScaler-based host over separate ReShade and
OptiScaler installations. No separate ReShade preview is required for this alpha.
Pinned upstream: optiscaler/OptiScaler@90d9568d576d93ebb2d6c1c207596d21e9900651.
- Existing `OptiScaler/inputs/NVNGX_DLSS_Dx12.cpp` wraps Evaluate and restores
  tracked root state; it is not called when the engine never invokes that API.
- Existing `OptiScaler/wrapped/wrapped_swapchain.cpp` has Present and Present1
  delegating to LocalPresent for the current swapchain. This is a candidate
  host entry point independent of upscaler selection, NOT proof of a pre-UI,
  native-frame, readable color/geometry stage. Presentation-only mode must
  remain distinct, opt-in and disabled until state, encoding, HUD and FG
  ordering are validated; never infer a binary geometry mask from backbuffer.
- Full native model requires a verified engine scene boundary, not blindly
  modifying the swapchain. Do not force 1:1 FSR to masquerade as game-standard.
- First shared-host implementation target: explicit scene/presentation
  capabilities, verified ownership/queue lifetime and default-off Realism.
  Avoid additional hooks or DLL installation unless necessary and approved.
- Native-only WARP and FFX test builds matched all 56 readback images
  (GitHub Actions run 46523348453). This does not prove game integration.

## Shared-host entry points
The source patch now inserts a common scene observation after successful
OptiScaler-managed DX12 evaluation (irrespective of output backend), and a
presentation observation inside existing LocalPresent for current DX11/DX12
swapchains. Both are opt-in, read-only, throttled and use the same host.
No missing scene call proves native rendering; no FG state proves that all
presented images are native. The full model remains disabled until verified
scene color, geometry, UI protection and GPU lifetime are available.

## Native presentation output controller
- D3D12 WARP native DXGI test run 46596457610: six presentation states passed;
  output OFF / zero strength was byte exact, ON changed 29125 RGB channels
  with max 9/255, repeat ON identical, D3D12 debug layer enabled without errors.
- The new reusable PresentationQueue owns a direct-list allocator, private fence,
  one bounded recorder and in-flight source reference. It rejects missing
  permission, non-SDR, unverified queue/frame ordering and HUD policy, and
  skips a busy slot without a CPU wait. Native test uses the same class that
  is included in the OptiScaler build. Runtime game-output activation remains
  disabled pending real host queue, lifecycle and frame-order validation.
- The preview is color-only, not the pre-UI full model. No performance or game
  quality claim. HDR and FG remain separate open output cases.

## First experimental host output
Previous shared presentation-controller tests and complete host build passed
(runs 46602908892, 46602908799). New source enables a separately opted-in SDR
color-only preview at the ordinary current DX12 swapchain Present boundary.
It requires an observed successful SDR SetColorSpace1, exact RGBA8 format,
flip-discard, no host FG, explicit test profile confirming no external FG
and accepting possible HUD color changes. It stops on busy, failure, resize,
fullscreen transition or incompatible output. Shadow mode is mutually exclusive.
This deliberately restricted experiment is not the full scene model, not HDR,
not universal compatibility, not a released package. No device performance
or quality claim. Default off; stable DeckBild remains unchanged.

## Candidate packaging
The pinned host workflow now produces a CI-only candidate containing the exact
compiled DLL, SHA-256 manifest, license, modified upstream source and recursive
submodule sources, original shader/model inputs and build scripts. It does not
publish a release or install any files. Separate experimental library identity
and pure selection/rollback-environment policy are tested; real DeckBild
LibraryStore/Patcher and UI integration are still required. Initial swapchain
resize/color negotiation no longer permanently disables a not-yet-started
preview. An already started incompatible session remains stopped.

## Current DeckBild UI candidate
Run 46610265909 passed both the old and v0.3.62 actual Patcher roundtrip and
backend source overlay check. The new isolated CI package uses that exact
host artifact, unchanged v0.3.62 identity and version for review, plus four
source overlays and dedicated Realism modules/payload. It never replaces the
stable release. Ordinary Apply uses the stable library and removes managed
Realism launch flags via the existing original-options transaction. UI offers
an explicit SDR test and normal-apply off action. Native stock with no upscaler
is still not connected to the DeckBild profile transaction, and FG/HDR and
full scene/UI protection are not supported by this preview. Package validation
and real game test remain required.

## Native stock probe (post-preview release)
An isolated, diagnostic-only DXGI-proxy startup uses the original library loader
in passthrough mode and exits before normal OptiScaler hooks. Its opt-in is
separate from the released preview, scoped to Witcher app 292030 and dxgi.dll.
Factory enumeration and presentation calls forward their original arguments;
only supported desktop DX12 swapchains are wrapped for one metadata observation
of a same-device direct queue and backbuffer. No GPU dispatch or pixel changes.
Resize/fullscreen ends observation; unsupported interfaces are passed through.
This is source-level scaffolding pending full compile and device validation,
not a claim that the native graphics profile is ready. The released preview
and its stable counterpart remain unchanged. No DeckBild UI enables this mode.

## Native stock output prototype
The native DXGI-only route now has a separately authorized SDR presentation
output using the same tested PresentationQueue as the existing preview.
It requires an observed successful explicit G22/P709 SetColorSpace1, original
owner and creation queue, direct same-device RGBA8 flip-discard buffer,
and an explicit no-FG/HUD-color consent contract. Unknown encoding bypasses
rather than inferring SDR from output capabilities. Resize/queue change,
fullscreen transitions and Present1 stop the active correction; bounded private
fence retirement is used only during lifecycle changes. The WARP fixture now
compares the new native output with the established shared output on the same
image. No device performance/appearance proof and no stock profile installer
yet. Version 0.3.66 remains unchanged.

## Evidence update — 2026-12-01
- Native stock profile and reset passed actual packaged backend/LibraryStore/Patcher
  fixture (46641192796). No actual Steam Deck test.
- SDR, scRGB FP16, HDR10/PQ packed 10-bit output passed owned WARP fixtures.
  Run 46648705093: all 102 native/FFX readback images match, both native HDR
  swapchain tests ran (not skipped). Automatic encoding route passed 46649604098.
- Auto-color profile is CI-only; full packaged roundtrip for that path remains
  pending (46649942531). Prior download failure was HTTP 618, not a shader failure.
- Native HDR auto-color is not the common upscaler host's HDR route; it is not
  permission to enable HDR with FG. No release or device validation.
- FG source review at pinned OptiScaler commit: XeFG_Dx12::Dispatch tags
  frame constants and SetPresentId (892–915); resource tagging (1512–1515)
  is a separate operation. FSRFG_Dx12::Dispatch sets frameID and HUDLessColor
  (352–370, 447–451); DispatchCallback (578–618) handles generation, including
  duplicate and paused frames. Neither ID alone proves safe scene replacement.
- New FGAdmission validates a host-attested pre-interpolation native resource,
  coherent FG inputs, HUD separation, identity, encoding, synchronization and
  lifetime. Each ID is consumed once per retired context epoch. Unknown or
  externally generated frames remain unsupported. Synthetic test only; no
  actual adapter connected and no FG profile unlocked.

## Evidence update — dual-model presentation (2026-12-01)
- Published manual SDR-only alpha v0.3.67-realism.3: independent synthetic
  material error reduction 8.65%, exact rollback, default off. No device
  validation. Stable release was not replaced.
- HDR direct linear-gain candidate (375 stored coefficients; axial samples;
  bounded 12% gain after FP16 storage and reconstruction), exact weight SHA
  fd70aa9af297b8ed9016585f40f2b74d02aa4698350327a9a21a74740f41782f.
  Selected on development data; independent scRGB quality 12.27% mean
  material-error reduction, 56 shift tests passed (46669519128).
  Quantized 10-bit PQ quality 12.19%, separate reference (46670360834).
  No actual game or display claim.
- Actual WARP shader output on 8 rendered scRGB and 8 packed PQ exposures
  verified against CPU reference (46670359671). Shared HDR tile optimization
  compared 48 exact readbacks, all byte-identical (46670631919); WARP
  correction timings are not RDNA2 hardware or game FPS measurements.
- Explicit dual-model host and original single menu control passed actual
  LibraryStore/Patcher managed and stock rollback (46669841365). This build
  predates the shared HDR tile. New combined build requires the exact pinned
  scRGB/PQ quality reports and optimized GPU run. No new release.
- FFX SDK at 7539ae8b6568ad29ed78a753404351daf3b5cca7 exposes the actual
  ffxCallbackDescFrameGenerationPresent with isGeneratedFrame and frameID.
  The SDK default compositor has UI and premultiplied-alpha semantics;
  do not replace a null/default compositor. The SDK signals its private
  composition fence after executing the callback list. A production adapter
  requires access to that completion fence, verified callback coverage and
  exact original composition. The new isolated bridge calls an explicitly
  supplied original compositor before recording copyback in the same list,
  accepts only attested rendered/generated coverage and retains resources
  until post-execution retirement. WARP fixture pending, not connected to
  actual FSRFG or XeFG. External FG and full scene reconstruction remain open.


## Combined output and lifecycle evidence — 2026-12-01, later development
- Optimized frozen SDR/HDR common host and actual packaged managed/native
  roundtrip: run [46671834217](https://github.com/linuskemmann-bot/DeckBild/actions/runs/46671834217)
  succeeded; exact compiled manifest SHA256
  d9a30e204394dfd4a583c4083ba8010a56b338b2f85669cf6beecce6f49dfe80.
  This was the pre-ring, pre-resize-rearm build, not a release.
- Actual owned DXGI swapchains with both embedded models: run 46672657997,
  all three SDR/scRGB/PQ routes matched explicit-model readback byte-for-byte,
  exact bypass, safe retirement and DXGI resize, D3D12 debug layer enabled.
  The subsequent bounded ring version also passed 46672991863.
- SDK presentation fixture (not the shipped AMD FG runtime): run 46672297617,
  preallocated paired GPU resources, exact callback ticket/list/fence,
  two genuinely outstanding lists gated by a real queue wait, both retired,
  two async output images byte-identical to synchronous reference.
  The original compositor in this fixture is a test-only copy callback.
  Neither this nor source inspection establishes actual game FG compatibility.
- Bounded presentation ring: run 46673192096, two outstanding distinct buffers,
  duplicate source rejected, third submission busy, denied permit bypassed,
  both outputs and reuse byte-exact. Additional slot restricted to <=1920x1080
  with a conservative estimated 48 MiB extra-budget bound, not a measured
  allocation or a Deck performance claim. Stable profiles stay single-slot.
- Latest implementation 5edd93436ffcee1e03de8b758be7c735f0e20578 permits the
  dual route to rearm on successful ordinary resize only after retiring all
  work and observing a new successful explicit color-space negotiation.
  Prior fault, failed resize, unknown encoding, unrelated chain and present
  queue changes do not authorize a new correction. Source changes are
  implemented; runs 46673968540 / 46673969266 / 46673968263 are the new
  validation, not yet reported as passed here.
- Source audit of FidelityFX SDK commit
  7539ae8b6568ad29ed78a753404351daf3b5cca7:
  FrameInterpolationSwapchainDX12.cpp::compositeSwapChainFrame calls the
  existing compositor, executes its actual command list, then signals the
  provider-owned compositionFenceGPU at frameInfo.presentIndex. This is a
  possible integration boundary **inside a compatible rebuilt provider**.
  The public presentation callback descriptor exposes a list and frame kind,
  not that post-submit fence or proof of coverage. The native/private-data
  frame-marker helper is not called in the inspected paced presentToSwapChain
  path, so private data must not be used as proof of all generated frames.
  OptiScaler's pinned FSRFG route uses a provider DLL and may leave present
  callback null; registering a replacement callback could replace its
  original UI composition. Do not do that without exact provider ownership
  and compatible ABI evidence. XeFG and external FG still lack verified
  runtime output coverage/order/lifetime. FG stays disabled in the user
  profile. No actual game, display or Steam Deck test has been performed.
- Next combined CI build must pass the pinned ring/resize tests and independent
  SDR/HDR quality evidence. No public intermediate release; latest stable
  and the existing SDR alpha are unchanged.


## Provider-level pre-UI route — 2026-12-01
- The shared SDR/HDR host, ring, and resize gates passed run
  46674229866. Still CI-only; no new public release.
- Actual unmodified AMD SDK UI composition source compiled and ran on WARP:
  46675594984. Separate corrected scene and original UI layer; opaque UI and
  original input byte exact. Both straight and premultiplied alpha, rendered
  and generated-kind test inputs. Not actual interpolated game footage.
- SDK source audit established interpolated output is declared UAV, real
  replacement scene PRESENT. RecordSceneCopy now transitions from and
  restores exactly the verified source state, not an assumed swapchain state.
  Run 46676150163 passed all four cases with that distinction.
- Provider scene session with actual SDK compositor: run 46676860117
  succeeded. Two distinct scenes (rendered PRESENT, generated UAV), two
  simultaneously recorded/submitted command lists per pair, exact
  composition-fence values, two pairs, opaque HUD exact, repeatable output,
  invalid plan/unknown encoding/closed session exact bypass. No actual
  interpolation algorithm or game was executed.
- SDK2 source overlay inserts the session into the explicitly extensible
  FrameinterpolationPresentInfoExt, not the SDK1 ABI types. Uses scheduled
  real/generated doPresent mask, real presentIndex, exact default compositor,
  original post-execution compositionFenceGPU signal. The separate scene/UI
  path refuses unknown color, missing HUD layer, custom compositor, unsupported
  texture, partial pair, stale ticket, and fence reset. A full-size scene
  scratch texture is needed per slot; the 128 MiB pair-budget is an estimated
  conservative cap, not measured VRAM. It does not rearm on provider resize.
- Full SDK source TU compile initially failed in upstream ffx_provider.h
  (missing ffxProviderExternal definition and C++20 std::span).
  The isolated object-only check now uses C++20 and the original declaration
  of GetResourceSizeFromDescription instead of that unused provider machinery;
  no fake definition, linking or runtime DLL. Both frozen models are embedded
  for the compilation check. Its result is still pending. Source experiment
  requires a compatible complete provider build and deployment/rollback
  validation, not just this object. Real OptiScaler provider DLL, XeFG,
  external FG, and Deck hardware performance remain unverified.
