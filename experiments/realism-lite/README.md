# DeckBild Realism Lite 0.1.0 — experimental
Separate research branch based on DeckBild 0.3.54 RC6. Not an installable Decky release.

**Current architecture and acceptance criteria:** [ALPHA-COMPATIBILITY.md](ALPHA-COMPATIBILITY.md). Native rendering and multiple upscalers are first-class targets; historical FSR-first notes below are not current architecture requirements.

## Implementation
- Original ReShade FX shader: single full-screen pass, five color samples per pixel when active; no depth, history, AI model or extra effect-owned render targets.
- Bounded luminance-local detail and gentle shadow/midtone lift; RGB ratios and alpha preserved for SDR input. Strong edges receive less local detail to reduce halos. Not real relighting, material reconstruction or NVIDIA DLSS 5.
- Strength defaults to 0.35. 0 bypasses the effect. Known HDR color spaces bypass when the host exposes BUFFER_COLOR_SPACE. An absent/unknown macro does NOT guarantee HDR safety: manually disable HDR and do not enable this experiment in HDR games.
- No changes to launch options, game files, OptiScaler, Frame Generation or existing DeckBild profile management. Not intended for multiplayer/anti-cheat testing.

## ReShade test host
DeckBildRealismLite.fx is source, not a compiled binary. Copy only into an independently working ReShade FX host's shader search path, then select the technique in SDR. The example preset is for ReShade, not a validated vkBasalt config. ReShade compilation, Vulkan compatibility, SteamOS/Gamescope, and Decky integration have not been verified. No auto-installer.

## Tests
Run `node reference-test.mjs`: deterministic CPU reference, 10,000 random input pixels, 60,007 assertions (passed in JavaScript execution). Checks bypass, normalized gamut, alpha, RGB ratios, bounded luminance shift and extreme colors. Does not compile FX, test visual quality or measure GPU performance.

## Hardware gate
Witcher 3 DX12 (Steam Deck OLED): SDR, same save/scene, same graphics, resolution and power settings. Test 800p and 900p separately. First disable frame generation and compare identical FSR settings. Warm up 60 seconds, record 60 seconds each, alternate baseline/active/baseline for at least 3 pairs. Use GPU timing if available and report median and 1% lows, frametime, artifact checks. Check forest foliage, night shadows, faces, HUD, motion and cutscenes. Start at strength 0.35. Target <=1 ms added GPU frametime at 800p and <=5% median native FPS loss; no claim that this is reached. Then test FSR4 + XeFG separately, avoiding the known Witcher monster-nest slowdown as benchmark. HDR stays disabled for the experiment.

## Next gate
Compile on a real FX host and measure first. Only then consider a separate DeckBild profile field (default off), reversible per-game launch integration, host capability checks and rollback. Do not merge or publish a stable release before hardware validation.

## Phase 0.1.1 — Vulkan test preparation (vkBasalt)
Reference: https://github.com/DadSchoorse/vkBasalt#usage (custom FX, DXVK/VKD3D, configuration and debugging).
The new Python 3 script generates isolated per-game, per-preset configs and shader copies. It does not install vkBasalt or change Steam options. Requires a working vkBasalt layer visible to the game's actual Steam/Proton runtime. No root privileges or SteamOS read-only changes are needed for profile generation.

1. Copy the experiment folder onto the Deck. In Desktop Mode disable HDR both globally and in the test game. Use offline single-player games only.
2. Run `python3 prepare-vkbasalt.py 292030 --preset lite --sdr` for Witcher 3. Other strengths are balanced (0.65) and strong (1.0); these are intensity changes, not separate computational models.
3. Save existing Steam launch options verbatim before testing. The script prints a standalone launch string with one %command%. Do not replace managed DeckBild options or combine wrappers blindly. Start with a clean game profile for the test. The debug log should confirm that vkBasalt loaded and compiled the effect. A game starting successfully is not evidence that the effect is active.
4. Restore the exact previous launch options to disable the test. HOME toggling may not work in Wayland/Gamescope, so use separate game runs for A/B tests. Do not benchmark with debug logging enabled; switch to warn only after establishing activation.
5. The generator requires manual SDR confirmation, not actual HDR detection. It intentionally refuses differing existing configs. New profile directories are under ~/.local/share/deckbild-realism-test by default.

Eight Python unittest cases passed locally: presets/idempotence, SDR confirmation, app ID validation, conflict refusal, template validation, app-directory symlink refusal, per-game isolation, and log symlink refusal. Run `python3 test_prepare.py -v` to repeat. The shader still has not been compiled or run on Vulkan here. No Vulkan loader/driver/compiler is available in the test environment. No installable Decky release or main-branch change.

## Phase 0.2.0 — optional Local Light
The new DeckBildLocalLight.fx is an SDR-only nine-sample, one-pass experiment. It estimates local luminance at two spatial scales (2 and 8 pixels), weights broad neighbors by luminance similarity, adds bounded relief and shadow fill, and slightly compresses highlights. It is not physical lighting, AO, depth recovery, material recognition or AI. Classic remains the default and uses five samples.
Generate a separate profile with `python3 prepare-vkbasalt.py 292030 --model local-light --preset lite --sdr`. Existing classic profiles stay unchanged; local-light uses a distinct root subfolder. Run `node local-light-test.mjs` to reproduce 60,006 passing CPU assertions, including 10,000 random pixels and explicit shadow, highlight, broad-surround and edge rejection cases. The new CLI path and GPU execution remain unverified. No performance claim: nine samples vs five is a sample-count difference, not a measured cost ratio. Hardware gate remains mandatory before integration. No HDR support.

## Phase 0.3.0 — experimental Depth Realism (ReShade only)
New source: DeckBildDepthRealism.fx. Uses the host's standard ReShade.fxh (API checked against https://raw.githubusercontent.com/crosire/reshade-shaders/slim/Shaders/ReShade.fxh). This is not a vkBasalt preset and must not be passed to the existing profile generator.
- DeckBildDepthProbe visualizes linearized depth; magenta indicates invalid/near-zero/far samples. Enable only temporarily in SDR, offline single-player.
- DeckBildDepthRealism estimates contact shadows from four nearby depth samples (plus center depth and one color sample). Rejects invalid depth, large depth discontinuities and locally linear slopes. Max darkening 12% at strength 1; default 0.35 implies max 4.2%. Actual strength is normally smaller. This is a geometric heuristic, not physically correct AO, relighting, or a neural model.
- Both techniques are off unless explicitly enabled in the host. DepthConfirmed defaults false, so the effect passes color through until manually confirmed. A saved confirmation is not proof of correct depth after a restart or graphics change: reset it and repeat validation every run and after resolution, FSR or FG changes. The probe does not automatically validate depth. The depth test is separate from the existing Vulkan profile generator.
- Before enabling: check depth buffer selection, reversed-depth/linearization configuration, near/far geometry and alignment of moving silhouettes. Disable FG initially. Probe should show consistent near/far ordering and match the rendered scene, not a flat or stale image. Disable probe before enabling the effect. Compare flat ground, contact edges, foliage, cutscenes and HUD; depth-unaware UI may be darkened, so reject if distracting. Missing/wrong depth, HDR, multiplayer, or unexpected artifacts: turn off both techniques.
- 80,002 deterministic CPU assertions passed (node depth-test.mjs), including 10,000 random cases, no effect without confirmation, zero strength, known HDR bypass, invalid depth bypass, flat/linear slope, bounded darkening, contact response and silhouette suppression. No FX compile, actual depth capture, GPU timing or visual test yet. ReShade runtime setup is deliberately not automated; injecting alongside OptiScaler may conflict. No Decky integration or stable release.

## Phase 0.4.0 — Neural Realism (synthetic teacher/student)
Original model trained with NumPy/PyTorch: 4 input features, 8 ReLU hidden units, 1 output, 49 parameters, 40 weighted input terms. A five-sample shader computes center luminance, near mean difference, maximum edge difference, and near range. Training teacher uses a 17x17 synthetic luminance patch with spatial and luminance weights. This is a learned approximation of an artificial tone/detail operator, not true relighting, material recognition, a pretrained game model, or a DLSS port.
Training ran on CPU with 24,000 generated patches (seed 11), 6,000 held-out synthetic patches (seed 12), 65 epochs. Held-out raw luminance-delta MAE 0.0047194; gated MAE 0.0045211; no-effect baseline 0.0081787; classic-like heuristic at matched 3-pixel sampling 0.0063383. These are delta prediction errors, before final RGB gamut/gain limits, not perceptual scores or game benchmarks. Raw p95 absolute error 0.0131971; maximum 0.0326826. No photographic or gameplay training/validation. Source and weights are in neural/. Retraining writes a separate file; exact reproducibility can vary with PyTorch/NumPy versions.
The shader embeds the trained weights (rounded to nine decimals), bounds deltas to +/-0.03 and preserves RGB ratios with gain and gamut limits. It uses no tensor-specific instruction; actual performance and FX compilation are unverified. Generate an opt-in SDR test profile with `python3 prepare-vkbasalt.py 292030 --model neural --preset lite --sdr`. Classic remains default. New CLI path not hardware validated. Do not enable with HDR. Next gate: compiler, actual Steam Deck activation, image A/B and GPU timings before adding complexity. No stable release.

## Phase 0.4.1 — independent evaluation and measurement tooling
Ran neural/evaluate.py on 18,000 new synthetic patches (6,000 per seed 101, 202, 303), using the existing frozen weights and grayscale gain limits, at full strength. Mean absolute luminance-delta errors (off / classic-like matched-radius / neural):
- 101: 0.00819282 / 0.00631113 / 0.00437732
- 202: 0.00817474 / 0.00635824 / 0.00451579
- 303: 0.00816595 / 0.00636216 / 0.00446679
Neural wins on 51.15%, 51.98%, 52.42% of individual patches, respectively. Worst error on seed 303 is 0.03729165 vs 0.03111106 for classic-like. Flat grayscale sweep 0..1: neural delta range -0.00106168..0.00833634, classic-like 0..0.00814813. These are synthetic teacher-prediction comparisons, not perceptual or performance measurements. Classic-like uses matched 3-pixel features rather than the original 2-pixel shader. No weight update or training on these holdouts.

New benchmark.mjs analyzes native individual frame-duration samples in ms (not averaged FPS telemetry). Requires at least 3 before/active/after triplets, 120 valid frames per run minimum; actual protocol remains 60 seconds warmup + 60 seconds capture per run, same settings/scene, uncapped FPS, SDR and FG off. Input JSON fields: unit="ms", sampleType="individual-native-frame", frameGeneration=false, fpsCap=false, hdr=false, model="classic"|"local-light"|"neural", strength in (0,1], scene, resolution, settings (nonempty strings), pairs array of objects {before:[...],active:[...],after:[...]}. Run node benchmark.mjs run.json. Self-test: node benchmark.mjs --self-test. Eight synthetic analyzer checks passed. Reports mean native FPS, median and p99 frametimes, median paired FPS loss, and rejects inference when baseline mean drift exceeds 3%. FPS gate alone is not release acceptance; activation log and visual comparison remain mandatory. No capture tool, no GPU timestamp measurements; 1ms GPU gate remains unmeasured.

Environment inspection found libvulkan loader but no Vulkan ICD, glslangValidator, glslc or FX compiler. No FX compile or GPU execution claimed. No installable Decky release; main unchanged. Next: verify host and compile original FX files, then benchmark on Steam Deck OLED before expanding models.
