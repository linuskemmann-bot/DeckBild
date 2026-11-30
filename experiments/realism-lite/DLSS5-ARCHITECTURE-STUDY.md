# DLSS 5 architecture study — 2026-11-30
Purpose: derive practical directions for original Steam Deck OLED neural rendering. Research only; no NVIDIA runtime, extracted weights, or third-party code incorporated.

## Verified public sources
- NVIDIA, 2026-09-01: https://research.nvidia.com/labs/adlr/DLSS5/ — one-step pixel-space diffusion, learned real-world appearance, current render + engine motion vectors + temporal state + artist controls.
- NVIDIA developer blog: https://developer.nvidia.com/blog/whats-new-for-game-developers-dlss-5-with-3d-guided-neural-rendering-nvidia-ace-updates-and-new-rtx-kit-capabilities
- Public reconstruction: https://github.com/frieddeli/opendlss-nr (MIT code; model rights separate). Read README, docs/network.md, docs/frame.md, docs/execution.md, and actual source files:
  - src/nr_graph.cpp blob 5c8a2e1f93b266036391f6b17a3ee8d0845b7dee
  - demo/shaders/nr_preprocess.comp blob 7fb0141a14433934c4627dd80096239bebb67347
  - demo/shaders/nr_composite.comp blob aafc1f1653621e82aef18f6e717301d4ef4efadd
- https://github.com/andrewmd5/bgfx-dlss5-nr — README reviewed; small 310.9.16 vs large original, independent tone/structure controls, adjustable inference resolution, matrix capability check.
- https://github.com/RedDukeDev/dlss5-nr-amd-custom — README and docs/DESIGN.md reviewed: asynchronous inference, newest-frame capture, motion-tracked residual, depth/appearance rejection; AMD RDNA2 theoretical, severe performance impact; ghosting reported. Not a Steam Deck confirmation.
- https://github.com/Overclockers/DLSSNR-AMD — README and docs/ARCHITECTURE.md reviewed: Proton Vulkan interop, OptiScaler access to native motion/depth, pre-upscale route, RDNA4 FP8 matrix path not applicable to Deck.
- https://github.com/danielblnc/DLSS-NR-on-AMD — README search result describes experimental RDNA2 Windows support; not verified on SteamOS.
- https://www.steamdeck.com/en/tech/oled/ — 8 RDNA2 CUs, 1.6 TFLOPS FP32 peak.

## Findings
OpenDLSS-NR describes build 310.8.0 as 71-block hierarchical shifted-window transformer with six pooling levels, global transformer at bottleneck, 141 MiB weights, FP8 activations and FP16 accumulation. The reported byte parity is the maintainer's claim, not our independently reproduced result. Its public code does not ship weights. The code confirms input preprocessing, RGB residual composition and motion-compensated temporal history, separate HDR mapping, fused GPU stages and architecture-specific scheduling. The exact model is not a suitable default for a low-power RDNA2 APU. The maintainer reports minimum full-network times on RTX 4070 SUPER (2.8 ms 768x768; 7.8 ms 1080p; 29.3 ms 4K), and WebGPU without tensor acceleration 72 ms at 512x512. These are not in-game FPS, nor Deck estimates.

## Original design changes
1. Keep input render and predict bounded RGB residuals, not an entire generated frame. Current 49-parameter luminance model is only baseline.
2. Train a compact multi-scale convolutional student with independently created matched low/high-fidelity render pairs; use face/material/geometry supervision during training, test RGB-only vs real depth/motion inputs. Avoid full transformer at native resolution. RGB only cannot guarantee material or face recognition.
3. Investigate low-resolution illumination residual (320x200 = 6.25% of 1280x800 pixels; 640x400 = 25%) with edge-aware full-resolution reconstruction. These are pixel-count ratios, not latency or quality predictions. Keep fine textures at native/upscaled resolution.
4. Evaluate pre-upscale integration via existing OptiScaler-compatible inputs, before frame generation and HUD where possible. No injection changes until API and conflicts validated. Fall back to safe stateless mode if motion/depth unavailable.
5. Optional temporal residual reuse with depth and motion validation, expiry, scene-cut reset, confidence weighting and fallback. Never assume async eliminates compute: same APU, bandwidth and thermal contention; artifacts from disocclusion, missing vegetation motion and stale detail. Measure independently from synchronous model.
6. Fuse operations, minimize full-resolution intermediates, test FP16 where supported, investigate quantization only with measured RDNA2 kernel support and retraining/calibration. Do not copy PTX/CUDA spin-counter chaining or assume FP8 cooperative matrix availability. Use Vulkan timestamps, avoid CPU readback/stalls.
7. Separate structure, lighting, and character/material controls; identity and HUD preservation remain hard acceptance gates.

## Next implementation gate
Build original paired synthetic 3D render generator and baseline compact residual network at 320x200/640x400; report held-out scene quality, parameter count, MACs, activation memory, and actual GPU timings separately. Establish a reproducible temporal motion/disocclusion test before introducing async. Existing experimental shaders and main branch unchanged; no hardware validation, no official DLSS 5 port, no stable release.
