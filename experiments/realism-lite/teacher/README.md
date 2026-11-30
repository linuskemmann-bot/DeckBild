# Phase 0.5.0 — paired 3D teacher
Original synthetic scene generator (Node.js, no dependencies). No NVIDIA model weights or images.
```sh
node render-pairs.mjs --self-test
node render-pairs.mjs --generate ./dataset
```
The generator creates 12 training scenes (seeds 10–21) and 4 validation scenes (22–25), at 96×60. The two images share exact camera, surfaces, geometry, and base material. Output data is JSON, row-major, RGB normalized sRGB. Depth is distance along the camera ray, not conventional clip-space depth. Normals are world-space unit vectors. Invalid background is explicitly masked.

Input: simple diffuse lighting and a hard-shadow visibility term.
Target: nine fixed area-light samples, material-dependent diffuse/specular response, eight short-range occlusion rays, and directional ambient fill. Not full path tracing, physically calibrated materials, realistic skin, or human geometry. Sphere material IDs are illustrative proxies only. The target is a controlled shading teacher, not a reconstruction of DLSS 5 output.

Self-test (16 scenes at 64×40) passed: 40,960 pixels, 36,992 valid geometry pixels, all 36,992 with teacher differences, 1,651 geometry pixels with partial area-light visibility. Checks array sizes, color bounds, valid depth and normals, background passthrough, nontrivial changes and determinism. No student training yet, no gameplay data, no GPU performance.

Next: train small convolutional student with RGB residual output; evaluate held-out scenes versus identity, include depth/normal model only as privileged-input upper bound (real game availability not assumed); render previews and test edge bleed. Scene generator must expand beyond spheres (faces, cloth, terrain, complex geometry) before visual quality conclusions. The 12/4 split is only a smoke-test dataset, not sufficient for generalization.

## Phase 0.5.1 — first trained spatial RGB student
Files: train-student.mjs and student-v051.json. Original CPU JavaScript training (Adam, 2,200 batches of 48 samples, fixed RNG seed 90317). 12 training scenes (10–21), 4 validation scenes (22–25), 8 independent test scenes (101–108), each 96×60. Fixed 3×3 RGB neighborhood centered at 0.5, 8 ReLU features and 1×1 RGB residual output. 251 trainable scalars, 240 MACs/pixel. Inference clamps residual to +/-0.35 and RGB to [0,1]. No depth or normals required for this first RGB-only model. 
Results normalized sRGB channel MAE (identity / per-channel affine fit on training set / student):
- validation: 0.02226358 / 0.02413900 / 0.01176475
- independent test: 0.02199618 / 0.02383795 / 0.01131432
- test geometry only: 0.02394142 / 0.02497227 / 0.01167057
- test background: 0 / 0.01101133 / 0.00728599
Student improves mean error on all 8 test seeds compared with identity. Background error is a failure: teacher sky is exactly unchanged. Models are trained on the same limited sphere/plane scene family; no human geometry, real games, physical relighting, or cross-family generalization demonstrated.
Compute estimates for network only: 15.36M MACs at 320×200; 61.44M at 640×400; 245.76M at 1280×800. Excludes downsample/upsample, edge-aware reconstruction, GPU data movement, dispatch overhead and other passes. No compiled shader, measured latency or compatibility claim.
Reproduce with node train-student.mjs new-output.json (refuses overwrite). Frozen weights saved in student-v051.json. Next gate: protect unchanged regions and edges using independently evaluated confidence/geometry gating, diversify scene geometry and lighting (including faces), validate low-resolution residual reconstruction on full-resolution pairs. Do not select or tune using the fixed test seeds. No runtime or main branch modifications.

## Phase 0.5.2 — resolution-reduced residual reconstruction
Files reconstruct-v052.mjs and reconstruction-v052.json. Frozen v0.5.1 weights, no retraining. Render at 192x120; area-average RGB into full/half/quarter linear-resolution grids, infer bounded RGB residuals, reconstruct via bilinear or color-guided 4-neighbor weighting, add to original full-resolution RGB. Guided weights use squared sRGB distance and a low-weight confidence gate. No geometry input required for guided path. Oracle masks known background and is diagnostic only.
Independent scene seeds 201–204 (validation) and 301–306 (test), disjoint from v0.5.1. Same limited synthetic scene family. Test mean scene MAE (off/native/half bilinear/half guided/quarter bilinear/quarter guided): 0.02539745 / 0.01478110 / 0.01355367 / 0.01339065 / 0.01726805 / 0.01687278. Edge MAE off/native/half guided/quarter guided: 0.05920136 / 0.04623843 / 0.04214892 / 0.03953780. Background error remains 0.00647275 at half guided; unchanged baseline is zero. Half guided best overall in both splits; quarter guided best edge MAE among tested non-oracle variants but higher overall error. Native inference uses smaller relative receptive field than training (96x60), so half beating native is not evidence that lower resolution is intrinsically superior. No tuning on test seeds. 
For 1280x800, half resolution 640x400 requires 61.44M model MACs vs 245.76M native; quarter 320x200 requires 15.36M. Reconstruction overhead and actual GPU timings excluded. Tests on small CPU images only; no full 800p or game quality claim. Next: diversify scene family (including face-like geometry), implement confidence/background preservation and actual GPU pipeline. No runtime, HDR, temporal, or main-branch change.
