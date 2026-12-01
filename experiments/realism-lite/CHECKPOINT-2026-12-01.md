# Realism development checkpoint — 2026-12-01

## Decision and architecture

The project owner approved a three-layer architecture and reuse-first research strategy. Preserve existing source and validated models; do not restart from zero or merge an unreviewed external runtime into the production plugin.

1. Neural Core: interchangeable model weights and inference, spatial/temporal reconstruction, lighting/material residuals. The 375-parameter SDR model and separate HDR model remain baseline references, not DLSS 5 equivalents.
2. Runtime: frame contract and verified encoding/ownership, scheduling, GPU synchronization, memory budget, timestamps, startup warmup, irreversible safety stop, lifecycle and rollback. Own these independently from model choice.
3. Integration: DeckBild profile/menu, game/API and hardware adapters, existing OptiScaler path, super resolution, frame generation, HDR and HUD. One primary host, no second graphics hook by default. Keep true game-standard route distinct. Preferred neural processing before UI and in verified relation to upscaling/FG; final-frame preview is only a restricted color-only fallback.

Future user-facing Realism Lite profile may bundle an appropriate super-resolution backend and neural rendering; retain separate modules internally, do not claim a new native upscaler until actual reconstruction exists. Performance/quality choices must be grounded in measurements, including 1280x800 Steam Deck OLED (RDNA2), external outputs and other handhelds later. Project name remains DeckBild Realism Lite, not NVIDIA DLSS 5.

Reuse-first: investigate legally usable code and model licensing in OptiScaler-RDNA2NR (shakhbazian), DLSS-NR-on-AMD (danielblnc), dlss5-nr-amd-custom (RedDukeDev), DLSSNR-AMD (Overclockers), OpenDLSS-NR and the previously pinned DLSS5-Feeder. These are leads, not approved dependencies or verified SteamOS performance. Review exact commits, licenses (code versus weights), build/runtime prerequisites, hardware matrix support and benchmarks independently before incorporation. No extracted proprietary weights, leaked binaries or unverified download added. Full model is a potential reference only with appropriate rights; Lite model/low-resolution residual route must be measured, not presumed equivalent or real time.

## Frozen source and public packages

- Source baseline: [04cc51a45ad8790f12d992e94db6b76f8b9fab08](https://github.com/linuskemmann-bot/DeckBild/commit/04cc51a45ad8790f12d992e94db6b76f8b9fab08).
- Published opt-in alpha: [v0.3.67](https://github.com/linuskemmann-bot/DeckBild/releases/tag/v0.3.67), ZIP SHA256 `634c0dbc3a6c959103f4e0ad6c351e86589c2240cc2cb2899921c442d4da930f`. It is the numeric update of .4, not the latest hardened development DLL. Release includes corresponding source and quality reports. Earlier stable reference v0.3.66.
- Lab [v0.4.13](https://github.com/linuskemmann-bot/DeckBild-Lab/releases/tag/v0.4.13), ZIP SHA256 `96645dd9263676b6f73ffe826dad53e45add56d5f7115ede6814defbf4059b8f`. Stale link cleanup guarded by real game process check. The new combined Lab producer is NOT yet in a released/allowlisted Realism DLL.

## Verified evidence (not hardware approval)

| Evidence | Actions run | Result |
|---|---|---|
| Independent SDR quality | 46664765580 | Frozen synthetic holdout mean material error reduction ~8.65% |
| Combined SDR/HDR host + rollback | 46674229866 | Passed isolated compilation and package roundtrip |
| Exact dual-model release | 46678456214; 46679912941 | Published .4 and numeric 0.3.67 |
| AMD compositor fixture / provider session / full TU compile | 46675594984; 46676860117; 46679500714 | Passed; no full provider DLL or live FG integration |
| Lab producer combined with Realism | 46687142827 | Compiled and schema tests passed; not runtime approved |
| Native proxy start ladder | 46688362867 | Actual DLL loaded in four Windows WARP processes; factory, swapchain, present, resize, release |
| Updated D3D12 compute, ring, native output | 46689940456; 46689940171; 46689940378 | Passed |
| Updated actual proxy effect | 46690122890 | Five cases passed including actual effect submission; 120-present guard and irreversible budget stop tested; GPU safety guard triggered in WARP |
| OptiScaler input compatibility | 46690122953 | Passed |
| Lab 0.4.13 release | Lab run 46686477549 | Passed |

Exact updated candidate Actions artifact 15509703937, SHA256 `f05c0e771b21569c16410d733088696a19c0b92dd0529a2b9fc271a9dc0ee90a`, expiry 2026-12-08 16:26:50 UTC. This is a temporary CI artifact, not a durable release or installable plugin. Source, pinned dependencies, existing release assets and this evidence checkpoint remain in GitHub; later rebuild must account for expiring training/evidence artifacts. Do not silently substitute different weights or claim byte reproducibility after artifact expiry.

## Release gate and next work

A real game launch regression was reported with published opt-in 0.3.67. Reset restored normal operation; exact cause unconfirmed. Keep Realism disabled on working profiles pending verified replacement. New experimental native path separates proxy-only, observe, effect; exact game executable gate, own queue reference, warmup of 120 successful presents, timing support required and stop after three measured correction samples >4 ms. This provisional budget is not the final performance target; WARP is not Proton/Steam Deck. Actual model submission is tested on WARP only. Managed path and native path need separate runtime validation; no claim that FG, HDR/game startup, or hardware compatibility is complete. Native stock cannot emit FFX dispatch metadata. No broadening of Lab checksum allowlist until actual producer and runtime are verified.

Next: (1) persist verified source/quality inputs and reproducible evidence; (2) compare external code/license/hardware prerequisites and benchmark candidates without changing live plugin; (3) define model ABI/frame contract, runtime/backend interface and integration adapter boundaries; (4) validate startup and rollback, then test on actual Deck; (5) improve model quality with appropriately licensed components, with HUD, motion, HDR, and FPS gates. No new public installable release or production merge in this checkpoint.
