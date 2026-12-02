# Architecture acceleration decision — 2026-12-02

Pinned upstream sources, read-only review:
- [OptiScaler-RDNA2NR](https://github.com/shakhbazian/OptiScaler-RDNA2NR/tree/6f12bd873f684c97d3a799c79148de16e40326f2): GPL-3.0 code; Windows HIP gfx1030, tested on RX 6900 XT; HIP Vulkan path unavailable. Requires an original vendor DLL, not covered by the code license. Reuse concept: pre-SR placement and low working resolution.
- [RedDukeDev](https://github.com/RedDukeDev/dlss5-nr-amd-custom/tree/ef16b95e35f5b3e0209cd942155663768a7d3c99): mixed MIT/GPL/Apache/zlib components; Windows/Linux runtime, HIP/ROCm/ZLUDA and per-architecture cache, unverified Deck support. Async residual reprojection trades refresh frequency and disocclusion artifacts for throughput; still shares GPU. Do not fetch bundled proprietary DLL/cache.
- [BGFX NR](https://github.com/andrewmd5/bgfx-dlss5-nr/tree/f6f074a52d666e600252e16dfcb2850b5c051fbb): no repository license metadata, requires compatible matrix operations. Not a verified RDNA2 Deck path.
- mochizuki0323/DLSSNR-AMD returned 404 via authenticated repository API; earlier Overclockers fork review retained separately in NR-REUSE-2026-12-01.md.

No upstream code or vendor assets copied. This is a decision to reuse existing own Vulkan harness, existing OptiScaler integration, frame contract, lifetime guards and frozen data. Architecture search is independent original RGB research, not a DLSS 5 port. Pre-UI scene execution needs verified input-stage evidence, not inference from RGB. Use existing runtime in observe mode until hardware, state/lifetime and input evidence are proven.

Physical synthetic benchmark (Lab Data commit [5e2411b](https://github.com/linuskemmann-bot/DeckBild-Lab-Data/commit/5e2411b14c1726c034972f2bc04a284c904bd3a1)): old 800p quarter baseline median 2.18112ms total, 1.4662ms downsample including barriers, 0.084ms inference, 6.77464ms total p95. This is a standalone AMD GPU report, not game performance. Parameter growth is not automatically the bottleneck; compare total measured cost. Existing DOWNSAMPLE-STUDY records two-factor comparison.

Frozen 388 control plus three larger dense candidates and re-trained 388 control. Fixed validation, two new blind clean layouts, protected region and shift gates; no selection on test. Report quality/MAC Pareto frontier; MAC is not GPU time. Next use one generic bounded Vulkan shader for weights with declared width/depth/scale, actual FP16 readback, 800p standalone package. No automatic release if independent quality gate or physical in-game budget is missing.
