# Realism presets and player-owned performance controls — 2026-12-03

This contract extends [ALPHA-COMPATIBILITY.md](ALPHA-COMPATIBILITY.md) and [the fixed measurement protocol](../../architecture/FIXED-MEASUREMENT-PROTOCOL.md). It specifies development and test criteria; it does not enable active rendering or change the current profile.

## Independent choices

The player controls the game's FPS cap, native or third-party upscaling, frame generation, resolution and graphics settings. Realism is a separate, default-off selection. Applying Realism must not silently change any of those choices or substitute FSR for native rendering. For each combination, the actual host must prove the correct scene stage, frame identity, temporal ordering, resource ownership and synchronization; otherwise bypass with a specific reason. Render Realism once per verified native frame; generated frames must not be interpreted as additional native frames. A presentation-only color fallback must be identified separately from the full model.

An FPS cap may create time between game frames on a GPU-limited scene, but utilization percentages alone cannot establish usable GPU headroom or safe scheduling. A GPU-limited game can still lose native FPS with Realism enabled. Frame generation may increase displayed FPS but does not restore lost input responsiveness or native simulation rate. Upscaling may reduce game-render cost but may also change the Realism input resolution and quality.

## Preset contract

| Requested preset | Intended tradeoff | What stays mandatory |
| --- | --- | --- |
| Off | Bit-identical bypass where the host permits a verified comparison | Unmodified player profile |
| Lite | Smallest qualified model and processing resolution | Proven temporal and resource safety; visibly documented limits |
| Balanced | Middle measured cost and visual target | Same safety and honest effect identity |
| Quality | Largest qualified model/processing target within device limits | Same safety; explicit possible FPS reduction |

These are targets for **separate model/configuration artifacts**, not merely different strength sliders. Do not label a tier as shipped until model hash, supported render/output resolutions, measured GPU-time distribution, memory cost, temporal tests and side-by-side image evidence exist. Presets need not look identical: preserve the effect's intended character, but describe each tier's actual detail and artifact tradeoffs. If no tier is viable for a game or device, bypass rather than claim comparable quality.

A later optional adaptive mode may select among **qualified** tiers using live GPU timestamps, memory and frametime tails, hysteresis and an explicit player target. It must not change the player's cap, FG, upscaler or graphics settings. No hidden reduction in image quality, oscillation, repeated expensive probes over a running game or unqualified runtime activation. Stop after timing loss, queue changes, device loss, memory pressure or repeated budget overruns; never treat an isolated FSR benchmark as gameplay GPU headroom.

## Evidence needed before an active alpha

1. Lab records 30-second gameplay windows with presentation mean/p95, >33/>50 ms counts, utilization and clocks. Mark missing observations explicitly. Compare the same scene under player-selected cap settings, and retain native-versus-generated FPS provenance where possible.
2. Isolated hardware and FSR runs measure each model tier separately at 1280×800, 1120×1080 and 1600×900. Report model-on GPU p95 and allocation alongside model-off parity; these are synthetic costs, not game FPS forecasts.
3. For each claimed host and preset, obtain verified in-game native-frame identity, renderer input, GPU timestamp/Fence, memory and a repeatable A/B/A scene capture with temporal and HUD checks. Show native FPS and frametime tails with Realism off/on under the same player settings. Do not call a missing observer a successful image test.
4. An official DLSS 5 comparison is an independent, supported-hardware reference experiment with lawful access to the actual implementation. Do not call an FSR test or an unauthenticated DLL an official DLSS 5 port, and do not imply that official NVIDIA neural rendering runs on the Steam Deck's AMD GPU.
